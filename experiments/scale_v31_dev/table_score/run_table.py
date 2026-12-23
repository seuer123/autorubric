"""Evaluate every previously enrolled Query using the same lossless table representation."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
TABLES = HERE.parent / "readable_view"
V30 = HERE.parents[1] / "scale_v30_dev"
COMPACT = V30 / "compare_compaction"
sys.path[:0] = [str(V30), str(TABLES)]

from tables import restore
from trial import ARMS, ENGINE, LIMIT, analyses, cards, lib, put, read


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    lib.wk.jdir = lambda _: HERE
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    assert lib.wk.MODEL == LIMIT["model"]


def prepare():
    for stage in ("generation", "scoring", "delivery"):
        lib.shared.verify(V30 / f"{stage}.lock.json")
    native = read(V30 / "query_index.json")
    old = {(r["task"], r["arm"]): r for r in read(V30 / "score_index.json")}
    sample = read(next(iter(sorted((V30 / "score_inputs").glob("*.json")))))
    common = {k: sample[k] for k in ("input", "instruction")}
    assert common["instruction"] == lib.wk.JUDGE + cards.judge("shopping")
    plan = {"scope": "All eight fixed, already exposed shopping development tasks and the unchanged four v30 arms. The table input applies uniformly to every slot. Independent labels are joined after predictions lock.",
            "treatment": "Replace only query representation with event-indexed lossless tables, verified against the old full native view digest. Same native field values and event IDs, shared instructions/scorer, rubric and budget, no new generation. The format guide and all lookup tables are included inside the view.",
            "outcomes": "Report original oversize three and initially runnable five separately, with complete-cohort arm results and direct-only and annotated scope sensitivities. Retain all slots on failure. Cite exact event grid and record actual requests and budgets. This is a development comparison on previously opened tasks.",
            "limits": LIMIT}
    put(HERE / "plan.json", plan)
    views, files, rows = {}, [], []
    for r in read(V30 / "rubrics.json"):
        t, arm = r["task"], r["arm"]
        if t not in views:
            path = TABLES / "query" / f"{t}.json"
            view = read(path)
            restored = restore(view)
            assert lib.key({**common, "queries": [restored]}) == native[t]["digest"]
            assert [x[0] for x in view["events"]] == native[t]["projected_events"]
            views[t] = view
            files.append(path)
        slot = old[t, arm]
        packet = {**common, "queries": [views[t]], "rubric": r["rubric"]}
        ident = lib.makejob("score", packet, [])
        before = read(V30 / "preflight" / "score" / f"{slot['score_id']}.json")
        after = read(HERE / "preflight" / "score" / f"{ident}.json")
        assert before["limit_bytes"] == after["limit_bytes"] == LIMIT["request_bytes"]
        rows.append({"task": t, "query": slot["query"], "arm": arm, "old_id": slot["score_id"], "id": ident,
                     "before_bytes": before["prompt_utf8_bytes"], "after_bytes": after["prompt_utf8_bytes"],
                     "status": after["status"], "old_status": before["status"]})
    assert len(rows) == len(old) == 32
    put(HERE / "index.json", rows)
    lib.lock("scoring", [Path(__file__), HERE / "plan.json", HERE / "index.json", TABLES / "tables.py",
                         V30 / "scoring.lock.json", V30 / "generation.lock.json", V30 / "rubrics.json", *files,
                         *lib.prepped("score")])
    print("table preflight", dict(Counter(r["status"] for r in rows)), "physical jobs", len(ENGINE.documents("score")), flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    slots = read(HERE / "index.json")
    query = read(V30 / "query_index.json")
    rows = []
    for r in slots:
        result, missing = ENGINE.outcome("score", r["id"])
        defaults = [{"endpoint": e, "state": None, "evidence": [], "reason": None} for e in cards.spec("shopping")["endpoints"]]
        for value in result["judgments"] if result else defaults:
            assert set(value["evidence"]) <= set(query[r["task"]]["projected_events"])
            rows.append({**r, **{k: value[k] for k in ("endpoint", "state", "evidence", "reason")}, "missing": missing})
    put(HERE / "predictions.json", rows)
    put(HERE / "costs.json", lib.account("score", [(r["arm"], r["id"]) for r in slots]))
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json",
                            *ENGINE.stage_files("score")])
    print("table predictions", dict(Counter(r["missing"] for r in rows)), flush=True)


def key(r):
    return r["task"], r["query"], r["arm"], r["endpoint"]


def analyze():
    lib.verify("predictions")
    lib.shared.verify(V30 / "comparison.lock.json")
    lib.shared.verify(V30 / "delivery_audit.lock.json")
    old = {key(r): r for r in read(V30 / "comparison.json")["rows"]}
    alts = {tuple(r[:3]): r[3] for r in read(V30 / "delivery_audit.json")["alternate_cells"]}
    refs = {}
    for shard in ("oro_reference_a", "oro_reference_b"):
        for r in read(V30 / shard / "reference.json")["rows"]:
            refs[r["task"], r["query"], r["endpoint"]] = set(r["witness_events"])
    rows = []
    for r in read(HERE / "predictions.json"):
        prior = old[key(r)]
        events = refs[r["task"], r["query"], r["endpoint"]]
        rows.append({**r, **{k: prior[k] for k in ("reference", "strength")},
                     "prior_state": prior["state"], "prior_missing": prior["missing"],
                     "reference_events": sorted(events), "witness_hit": bool(set(r["evidence"]) & events)})
    assert len(rows) == len(old)
    subsets = {"complete_cohort": rows,
               "old_oversize": [r for r in rows if r["old_status"] == "oversize"],
               "old_eligible": [r for r in rows if r["old_status"] == "eligible"],
               "direct_only": [r for r in rows if r["strength"] == "direct"],
               "alternate": [{**r, "reference": alts.get((r["task"], r["query"], r["endpoint"]), r["reference"])} for r in rows]}
    result = {name: analyses(group) for name, group in subsets.items()}
    changed = [r for r in subsets["old_eligible"] if r["prior_state"] != r["state"]]
    result.update(rows=rows, old_fit_state_changes=changed,
                  shared_same_as_v30=[len(subsets["old_eligible"]) - len(changed), len(subsets["old_eligible"])])
    put(HERE / "comparison.json", result)
    lib.lock("comparison", [HERE / "predictions.lock.json", HERE / "comparison.json", V30 / "comparison.lock.json",
                             V30 / "delivery_audit.lock.json"])
    for name in ("complete_cohort", "old_oversize"):
        print(name, {a: {k: m[k] for k in ("exact", "miss", "false_penalty", "technical_missing")} for a,m in result[name]["metrics"].items()}, flush=True)


if __name__ == "__main__":
    commands = {"prepare": prepare, "score": score, "analyze": analyze}
    p = ArgumentParser()
    p.add_argument("stage", choices=commands)
    activate()
    commands[p.parse_args().stage]()
