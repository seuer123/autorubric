"""Compare full native and lossless encoded Query representations with the frozen v30 rubrics."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
V30 = HERE.parents[1] / "scale_v30_dev"
COMPACT = V30 / "compare_compaction"
sys.path[:0] = [str(V30), str(COMPACT)]

import codec
import trial
from trial import ARMS, ENGINE, LIMIT, lib, put, read

MODES = ("native_replay", "encoded")
ENDPOINTS = tuple(trial.cards.spec("shopping")["endpoints"])


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = [f"{mode}.{arm}" for mode in MODES for arm in ARMS]
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    assert lib.wk.MODEL == LIMIT["model"]


def checked_source():
    for stage in ("generation", "scoring", "predictions", "comparison", "delivery"):
        lib.shared.verify(V30 / f"{stage}.lock.json")
    trial.verify_intake_lock(COMPACT / "delivery.lock.json", "files", COMPACT)


def prepare():
    checked_source()
    plan = {
        "scope": "Development-only reading test on all eight already opened ORO tasks. No retraining or new generation. Every arm keeps its v30 frozen four-endpoint rubric, same judge prompt, same reference, same Query, same model and 160000-byte limit. The sole encoded scoring packet change is the serialized query view. Its in-data format legend comes from the frozen codec.",
        "encoded": "Run the byte-reversible v30 encoding for all eight planned tasks, including failed preflights. Treat every missing judgment as technical missing; keep the planned cells.",
        "native_replay": "Independently rerun the exact v30 official scoring packet on the five initially runnable tasks without reusing output. Retain the initially oversize positions for matched accounting. The difference across identical native runs estimates scorer repeatability; no repeated-run source or arm selection after results.",
        "analysis": "Report recovered-Query performance separately as well as all eight planned tasks. On the five shared tasks, measure paired state equality, exact-to-reference, and reference/score event intersections. Use the original native score as the common anchor for both encoded and native repeatability. The known references, with an annotated ambiguity, are joined only after the new predictions lock. Interpret these development observations without a formal generalization claim.",
        "source_cost": "Same already-acquired roles and bytes; zero new generation and source downloads. Report preflight bytes, new logical/physical scorer allocations, and technical missing positions. Do not treat byte fit as evidence of successful reading.",
        "limits": LIMIT,
    }
    put(HERE / "plan.json", plan)
    old = {(r["task"], r["arm"]): r for r in read(V30 / "score_index.json")}
    source = read(V30 / "query_index.json")
    codec_sizes = {(r["task"], r["arm"]): r for r in read(COMPACT / "results.json")["positions"]}
    common_source = read(next(iter(sorted((V30 / "score_inputs").glob("*.json")))))
    common = {key: common_source[key] for key in ("input", "instruction")}
    assert common["instruction"] == lib.wk.JUDGE + trial.cards.judge("shopping")
    views, files, rows = {}, [], []
    for row in read(V30 / "rubrics.json"):
        task, arm = row["task"], row["arm"]
        original = old[task, arm]
        if task not in views:
            path = COMPACT / "query" / f"{task}.json"
            encoded = read(path)
            raw = codec.decode(encoded)
            assert lib.key({**common, "queries": [raw]}) == source[task]["digest"]
            assert codec.encode(raw) == encoded
            assert [e[:2] for e in raw["events"]] == [e[:2] for e in encoded["events"]]
            views[task] = {"native_replay": raw, "encoded": encoded}
            files.append(path)
        for mode in MODES:
            packet = {**common, "queries": [views[task][mode]], "rubric": row["rubric"]}
            packet_id = lib.makejob("score", packet, [])
            p = read(HERE / "preflight" / "score" / f"{packet_id}.json")
            expected = codec_sizes[task, arm]["before" if mode == "native_replay" else "after"]
            assert p["prompt_utf8_bytes"] == expected and p["limit_bytes"] == LIMIT["request_bytes"]
            assert (mode == "native_replay") == (packet_id == original["score_id"])
            rows.append({"task": task, "query": original["query"], "arm": arm, "mode": mode,
                         "packet_id": packet_id, "original_packet_id": original["score_id"],
                         "status": p["status"], "bytes": expected})
    assert len(rows) == 64 and len(old) == 32
    put(HERE / "score_index.json", rows)
    lib.lock("scoring", [Path(__file__), HERE / "plan.json", HERE / "score_index.json", V30 / "scoring.lock.json",
                         V30 / "generation.lock.json", V30 / "rubrics.json", V30 / "score_index.json",
                         COMPACT / "delivery.lock.json", COMPACT / "codec.py", *files, *lib.prepped("score")])
    print("eligible positions", dict(Counter(r["mode"] for r in rows if r["status"] == "eligible")),
          "physical requests", len(ENGINE.documents("score")), flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    roster = read(V30 / "query_index.json")
    positions, rows = read(HERE / "score_index.json"), []
    for slot in positions:
        doc, missing = ENGINE.outcome("score", slot["packet_id"])
        default = [{"endpoint": e, "state": None, "evidence": [], "reason": None} for e in ENDPOINTS]
        for r in doc["judgments"] if doc else default:
            assert set(r["evidence"]) <= set(roster[slot["task"]]["projected_events"])
            rows.append({**slot, **{k: r[k] for k in ("endpoint", "state", "evidence", "reason")}, "missing": missing})
    put(HERE / "predictions.json", rows)
    cost = lib.account("score", [(f"{r['mode']}.{r['arm']}", r["packet_id"]) for r in positions])
    put(HERE / "costs.json", cost)
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json",
                            *ENGINE.stage_files("score")])
    print("predictions", len(rows), dict(Counter((r["mode"], r["missing"]) for r in rows)), flush=True)


def match_key(row):
    return row["task"], row["query"], row["arm"], row["endpoint"]


def analyze():
    lib.verify("predictions")
    checked_source()
    previous = {match_key(r): r for r in read(V30 / "comparison.json")["rows"]}
    refs = {}
    for shard in ("oro_reference_a", "oro_reference_b"):
        for row in read(V30 / shard / "reference.json")["rows"]:
            refs[row["task"], row["query"], row["endpoint"]] = row
    rows = []
    for row in read(HERE / "predictions.json"):
        prior = previous[match_key(row)]
        ref = refs[row["task"], row["query"], row["endpoint"]]
        assert ref["state"] == prior["reference"]
        evidence = set(ref["witness_events"])
        rows.append({**row, "reference": prior["reference"], "strength": prior["strength"],
                     "prior_state": prior["state"], "prior_evidence": prior["evidence"], "prior_missing": prior["missing"],
                     "reference_events": sorted(evidence), "new_witness_hit": bool(set(row["evidence"]) & evidence),
                     "prior_witness_hit": bool(set(prior["evidence"]) & evidence)})
    eligible = {(r["task"], r["mode"]) for r in rows if r["status"] == "eligible"}
    recovered = sorted(t for t, m in eligible if m == "encoded" and (t, "native_replay") not in eligible)
    shared = sorted(t for t, m in eligible if m == "encoded" and (t, "native_replay") in eligible)
    alternate = read(V30 / "delivery_audit.json")["alternate_cells"]
    alt_labels = {tuple(r[:3]): r[3] for r in alternate}
    result = {"recovered_tasks": recovered, "shared_runnable_tasks": shared, "rows": rows, "by_mode": {}}
    for mode in MODES:
        subset = [r for r in rows if r["mode"] == mode]
        connected = [r for r in subset if r["task"] in shared]
        sourced = [r for r in connected if r["reference_events"] and r["state"] is not None]
        shared_stats = {"same_state_as_original": [sum(r["state"] == r["prior_state"] for r in connected), len(connected)],
                        "new_witness_hit": [sum(r["new_witness_hit"] for r in sourced), len(sourced)],
                        "original_witness_hit": [sum(r["prior_witness_hit"] for r in sourced), len(sourced)],
                        "complete_for_representation_comparison": sum(r["state"] is not None and r["prior_state"] is not None for r in connected)}
        alts = [{**r, "reference": alt_labels.get((r["task"], r["query"], r["endpoint"]), r["reference"])} for r in subset]
        result["by_mode"][mode] = {"all": trial.analyses(subset), "shared": trial.analyses(connected),
                                  "shared_alignment": shared_stats, "alternate_all": trial.analyses(alts),
                                  "recovered": trial.analyses([r for r in subset if r["task"] in recovered])}
    put(HERE / "comparison.json", result)
    lib.lock("comparison", [HERE / "predictions.lock.json", HERE / "comparison.json", V30 / "comparison.lock.json",
                             V30 / "delivery_audit.lock.json"])
    print("recovered", recovered, "shared", shared, flush=True)
    for m, r in result["by_mode"].items():
        print(m, r["shared_alignment"], {a: (r["all"]["metrics"][a]["miss"], r["all"]["metrics"][a]["false_penalty"]) for a in ARMS}, flush=True)


if __name__ == "__main__":
    actions = {"prepare": prepare, "score": score, "analyze": analyze}
    parser = ArgumentParser()
    parser.add_argument("action", choices=actions)
    activate()
    actions[parser.parse_args().action]()
