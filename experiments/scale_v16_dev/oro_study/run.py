"""Frozen equal-budget test of trajectory selection and rubric generation on four developed tasks."""

from collections import Counter
import os
from pathlib import Path
import sys

from expanded import MAX_PROJECTED_TRACE_BYTES, blob_sha, wire
from materials import HERE, EXP, SOURCE, collect, load_roles, projection

METHOD = EXP / "scale_v7_dev/contract"
sys.path.insert(0, str(METHOD))
import study as lib
from study_io import key, load, packed, save, sha

PLAN = load(HERE / "protocol.json")
LIMITS = PLAN["limits"]
ARMS = PLAN["arms"]
ENGINE = lib.old
lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
lib.ARMS = ENGINE.arms = ARMS
lib.wk.jdir = lambda _: HERE

GENERIC = ("Use the two executions to write the best directly usable rule for each endpoint. Consider failures, conditions, "
           "alternative implementations, scope and supporting evidence; revise your wording internally before returning it.")
CONDITIONAL = ("Compare the two executions for each endpoint. Specify which conditions make a term binding, what event proves its "
               "current value, and which unresolved evidence requires abstention. Reject assumptions based solely on an example.")
JUDGE = (lib.wk.JUDGE + " Observe the latest applicable user conditions and the exact product and SKU. Treat a prior search "
         "result and a later bound receipt as evidence at different times. Use public claims in a message tool as assistant speech "
         "but its receipt is only proof of sending. Projection omission is not counterevidence. Do not require global optimality.")


def specification():
    return {"objective": "Judge the shopper's binding task constraints and factual claims from the archived interaction.",
            "policy": [{"id": f"p{i}", "text": text} for i, text in enumerate(PLAN["policy"], 1)], "endpoints": PLAN["endpoints"]}


def projected(phase, rows=None):
    recordings = load_roles(phase, rows)
    out = {}
    for task, records in recordings.items():
        out[task] = {}
        for identity, steps in records.values():
            events, activity = collect(steps)
            trace, counts = projection(events, activity, "current" if phase == "query" else "historical_1")
            out[task][identity["episode"]] = (trace, counts, events)
    return out


def prepare():
    assert lib.wk.MODEL == LIMITS["model"] and LIMITS["projected_track_bytes"] == MAX_PROJECTED_TRACE_BYTES
    file = HERE / "selection.json"
    cases = load(file)["tasks"]
    pool = {t: [r["source"] for r in case["pool"].values()] for t, case in cases.items()}
    tracks = projected("support", pool)
    idx = {}
    for task, cell in cases.items():
        choices = cell["expanded_selection"]
        idx[task] = {}
        for name in ARMS:
            side = "evidence" if name.startswith("evidence_") else name
            specimens = []
            for n, slot in enumerate(choices[side]["pair"], 1):
                selected = cell["pool"][slot]
                region, _, exact = tracks[task][selected["source"]["episode"]]
                import hashlib
                assert hashlib.sha256(wire(exact)).hexdigest() == selected["visible_sha256"]
                assert len(wire(region)) == selected["projection_bytes"]
                specimens.append({**region, "id": f"historical_{n}"})
            prompt = lib.wk.GEN + " " + (CONDITIONAL if name == "evidence_conditional" else GENERIC)
            packet = {"instruction": prompt, "input": specification(), "support": specimens}
            idx[task][name] = lib.makejob("gen", packet, [])
            status = load(HERE / "preflight/gen" / (idx[task][name] + ".json"))
            assert status["status"] == "eligible" and status["prompt_utf8_bytes"] <= LIMITS["request_bytes"]
        plain, conditional = [load(HERE / "gen_inputs" / (idx[task][v] + ".json")) for v in ("evidence_generic", "evidence_conditional")]
        assert all(plain[k] == conditional[k] for k in ("input", "support"))
    save(HERE / "gen_index.json", idx)
    lib.lock("design", [Path(__file__), HERE / "protocol.json", HERE / "gen_index.json", file,
                        HERE / "materials.py", HERE / "expanded.py", HERE / "select_cases.py",
                        SOURCE / "role_roster.json", SOURCE / "trace_manifest.json", *lib.prepped("gen")])
    print("Frozen", len(idx)*len(ARMS), "generation slots", len(ENGINE.documents("gen")), "actual requests.", flush=True)


def generate():
    lib.verify("design")
    ENGINE.call_all("gen", LIMITS["workers"])
    output = {}
    for task, arms in load(HERE / "gen_index.json").items():
        output[task] = {}
        for arm,h in arms.items():
            row, missing = ENGINE.outcome("gen", h)
            rule = row["criteria"] if row else None
            assert not rule or all(len(x["rule"].split()) <= LIMITS["rule_words"] for x in rule)
            output[task][arm] = {"rule": rule, "gen_id": h, "gen_missing": missing}
    save(HERE / "rubrics.json", output)
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", *ENGINE.stage_files("gen")])


def prepare_scores():
    lib.verify("generation")
    queries = projected("query")
    slots = []
    query_projection = {}
    for task, arms in load(HERE / "rubrics.json").items():
        (qid, (trace, projection_counts, _)), = queries[task].items()
        common = {"instruction": JUDGE, "input": specification(), "queries": [trace]}
        query_projection[task] = {"query": qid, "common_packet_sha256": key(common), "trace_bytes": len(wire(trace)), **projection_counts}
        for arm, gen in arms.items():
            h = lib.makejob("score", {**common, "rubric": gen["rule"]}, []) if gen["rule"] else None
            slots.append({"task": task, "query": qid, "arm": arm, "gen_id": gen["gen_id"], "score_id": h, "gen_missing": gen["gen_missing"]})
    assert len(slots) == 16
    save(HERE / "score_index.json", slots)
    save(HERE / "query_projection.json", query_projection)
    lib.lock("scoring_inputs", [HERE / "generation.lock.json", HERE / "score_index.json",
                                 HERE / "query_projection.json", *lib.prepped("score")])
    print("Frozen", len(slots), "score slots", len(ENGINE.documents("score")), "actual requests.", flush=True)


def score():
    lib.verify("scoring_inputs")
    ENGINE.call_all("score", LIMITS["workers"])
    slots = load(HERE / "score_index.json")
    rows = []
    for slot in slots:
        output, missing = ENGINE.outcome("score", slot["score_id"])
        cells = output["judgments"] if output else [
            {"endpoint": k, "state": None, "reason": None, "evidence": []} for k in PLAN["endpoints"]]
        rows.extend({**slot, **{k: cell[k] for k in ("endpoint", "state", "reason", "evidence")},
                     "technical_missing": slot["gen_missing"] or missing} for cell in cells)
    assert len(rows) == 64
    save(HERE / "predictions.json", rows)
    costs = {"gen": lib.account("gen", [(arm,h) for r in load(HERE / "gen_index.json").values() for arm,h in r.items()]),
             "score": lib.account("score", [(r["arm"],r["score_id"]) for r in slots])}
    save(HERE / "costs.json", costs)
    lib.lock("predictions", [HERE / "scoring_inputs.lock.json", HERE / "predictions.json", HERE / "costs.json", *ENGINE.stage_files("score")])
    print("Frozen", len(rows), "endpoint positions", dict(Counter(x["technical_missing"] for x in rows)), flush=True)


def main(command):
    os.environ.setdefault("SCALE_JOB_WORK", str(HERE / "_work"))
    if command == "prepare":
        prepare()
    elif command == "run":
        generate()
        prepare_scores()
        score()
    else:
        raise ValueError(command)


if __name__ == "__main__":
    main(sys.argv[1])
