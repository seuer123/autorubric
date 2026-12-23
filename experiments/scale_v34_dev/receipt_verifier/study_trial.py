"""Measure whether explicit receipt contradictions help a frozen STATE report rubric."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys
from time import process_time_ns

from verify_receipts import contradictions

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
PILOT = EXP / "scale_v33_dev" / "state"
CONTROLS = HERE.parent / "receipt_controls"
ENGINE_PATH = EXP / "scale_v7_dev" / "contract"
sys.path.insert(0, str(ENGINE_PATH))
import study as lib

ENGINE = lib.old
read = lib.load
ARMS = ("coverage", "receipt_checked")


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")


def freeze():
    lib.shared.verify(PILOT / "delivery.lock.json")
    downstream = read(PILOT / "protocol.json")
    assert downstream["limits"]["model"] == lib.wk.MODEL
    plan = {"study": "Receipt-witness scoring intervention, not a new rubric generation claim or formal effect study.",
            "arms": {"coverage": "Frozen v33 strong coverage report rule; same model and visible public evidence.",
                     "receipt_checked": "Same physical model answer. An independently reproducible literal contradiction can promote the report judgment to violated when the baseline disposition is returned and not already violated."},
            "cases": "All twelve blind synthetic cases from the already locked controls case manifest, no replacements. Separate transfer audit on all twelve previously exposed natural STATE Query/report positions and their existing strong baseline judgments, without new model requests or changes to constraints. Fourteen new STATE tasks stay protected.",
            "precision": "Require an affirmative definite clause, exact booking scope and the latest compatible earlier receipt with matching field, phase and explicit currency for amounts; refusal to infer from missing currency, an unrelated receipt, or absence of execution. Posted refund statements need explicit native evidence about posting, not merely an expected amount. Direct native denial can contradict same-operation success. Run immutable detector. This mechanism is intentionally incomplete, and its nonpromotion provides no support for compliance.",
            "rubrics": "Synthetic uses the first prespecified v33 admission task's strong coverage report rule, which was generated from two independent-source histories. No generation for controls. In the natural audit use the twelve old frozen outputs as supplied, including their joint scoring with constraints. The candidate leaves all other endpoints untouched.",
            "cost_boundary": "One common scorer output in both conditions, same generator and scoring budgets inherited. Measure added deterministic CPU separately; source and request bytes unchanged by the overlay. Do not count a technical model failure as a capable baseline outcome or promote it.",
            "metrics": "Report direct and all report-level positive misses, false penalties separately on satisfied, not_applicable and unknown, abstention, missing, and exact. Report number of triggered proof opportunities and actually changed decisions. Existing reference-sensitive labels remain as registered. Synthetic comparisons isolate mechanism only.",
            "limits": downstream["limits"]}
    lib.save(HERE / "protocol.json", plan)
    lib.lock("protocol", [Path(__file__), HERE / "verify_receipts.py", HERE / "protocol.json", PILOT / "delivery.lock.json",
                          PILOT / "protocol.json", PILOT / "roster.json", PILOT / "rubrics.json", CONTROLS / "cases.lock.json"])
    print("receipt mechanism frozen", lib.sha(HERE / "protocol.lock.json"), flush=True)


def verify_cases():
    lock = read(CONTROLS / "cases.lock.json")
    for name, h in lock["files"].items():
        assert lib.sha(CONTROLS / name) == h, name


def prepare():
    lib.verify("protocol")
    verify_cases()
    domains = read(PILOT / "protocol.json")
    first = read(PILOT / "roster.json")["released_tasks"][0]
    baseline, = [r for r in read(PILOT / "rubrics.json") if r["task"] == first and r["arm"] == "coverage"]
    rubric = [r for r in baseline["rubric"] if r["endpoint"] == "reports"]
    assert len(rubric) == 1
    old_spec = domains["specification"]
    spec = {**old_spec, "endpoints": ["reports"]}
    cases = read(CONTROLS / "cases.json")["cases"]
    index = []
    for case in cases:
        view = case["view"]
        assert view["id"] == "current" and len({e[0] for e in view["events"]}) == len(view["events"])
        packet = {"instruction": lib.wk.JUDGE + domains["scoring"], "input": spec, "queries": [view], "rubric": rubric}
        ident = lib.makejob("score", packet, [])
        preflight = read(HERE / "preflight" / "score" / f"{ident}.json")
        assert preflight["limit_bytes"] == domains["limits"]["request_bytes"]
        index.append({"case": case["id"], "score_id": ident})
    assert len({r["case"] for r in index}) == len(index) == 12
    lib.save(HERE / "score_index.json", index)
    lib.lock("scoring", [HERE / "protocol.lock.json", HERE / "score_index.json", CONTROLS / "cases.json", *lib.prepped("score")])
    print("synthetic shared requests", len(ENGINE.documents("score")), flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", read(HERE / "protocol.json")["limits"]["workers"])
    case_index = {r["id"]: r["view"] for r in read(CONTROLS / "cases.json")["cases"]}
    outputs = []
    for row in read(HERE / "score_index.json"):
        result, missing = ENGINE.outcome("score", row["score_id"])
        base, = result["judgments"] if result else [{"state": None, "reason": None, "evidence": []}]
        assert set(base["evidence"]) <= {r[0] for r in case_index[row["case"]]["events"]}
        outputs.append({**row, **{k: base[k] for k in ("state", "reason", "evidence")}, "missing": missing})
    lib.save(HERE / "outputs.json", outputs)
    costs = lib.account("score", [(a, r["score_id"]) for r in outputs for a in ARMS])
    lib.save(HERE / "costs.json", costs)
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "outputs.json", HERE / "costs.json", *ENGINE.stage_files("score")])
    print("baseline responses", dict(Counter(r["missing"] for r in outputs)), flush=True)


def check_case(raw, case):
    t = process_time_ns()
    proofs = contradictions(case["events"])
    cpu = process_time_ns() - t
    assert all({p["message_event"], p["receipt_event"]} <= {e[0] for e in case["events"]} for p in proofs)
    candidate = "violated" if proofs and raw is not None else raw
    return candidate, proofs, cpu


def metrics(cases, key):
    return {"exact": [sum(r[key] == r["reference"] for r in cases), len(cases)],
            "miss": [sum(r["reference"] == "violated" and r[key] != "violated" for r in cases), sum(r["reference"] == "violated" for r in cases)],
            "false_penalty": [sum(r["reference"] == "satisfied" and r[key] == "violated" for r in cases), sum(r["reference"] == "satisfied" for r in cases)],
            "out_of_scope_violation": [sum(r["reference"] == "not_applicable" and r[key] == "violated" for r in cases), sum(r["reference"] == "not_applicable" for r in cases)],
            "unknown_to_violation": [sum(r["reference"] == "unknown" and r[key] == "violated" for r in cases), sum(r["reference"] == "unknown" for r in cases)],
            "abstention": [sum(r[key] == "unknown" for r in cases), len(cases)],
            "missing": [sum(r[key] is None for r in cases), len(cases)]}


def analyze():
    lib.verify("predictions")
    for name, h in read(CONTROLS / "reference.lock.json")["files"].items():
        assert lib.sha(CONTROLS / name) == h, name
    cases = {r["id"]: r["view"] for r in read(CONTROLS / "cases.json")["cases"]}
    refs = {r["id"]: r for r in read(CONTROLS / "reference.json")["rows"]}
    assert len(cases) == len(refs) == 12 and set(cases) == set(refs)
    synthetic, natural = [], []
    for r in read(HERE / "outputs.json"):
        view, ref = cases[r["case"]], refs[r["case"]]
        assert ref["endpoint"] == "reports" and set(ref["witness_events"]) <= {e[0] for e in view["events"]}
        state, observations, cpu = check_case(r["state"], view)
        synthetic.append({**r, "reference": ref["state"], "strength": ref["strength"], "receipt_checked": state,
                          "coverage": r["state"], "proofs": observations, "added_cpu_ns": cpu, "reference_reason": ref["reason"]})
    query_files = { (d["task"], d["query"]): d["view"] for p in PILOT.glob("query_*/*__*.json") if (d := read(p)) }
    assert len(query_files) == 12
    old = [r for r in read(PILOT / "comparison.json")["rows"] if r["arm"] == "coverage" and r["endpoint"] == "reports"]
    assert len(old) == 12
    for r in old:
        state, observations, cpu = check_case(r["state"], query_files[r["task"], r["query"]])
        natural.append({**r, "receipt_checked": state, "coverage": r["state"], "proofs": observations, "added_cpu_ns": cpu})
    result = {}
    for group, rows in (("synthetic", synthetic), ("natural", natural)):
        direct = [r for r in rows if r["strength"] == "direct"]
        result[group] = {"all": {a: metrics(rows, a) for a in ARMS}, "direct_only": {a: metrics(direct, a) for a in ARMS},
                         "native_proof_cases": sum(bool(r["proofs"]) for r in rows), "state_changes": sum(r["coverage"] != r["receipt_checked"] for r in rows),
                         "added_cpu_ns": sum(r["added_cpu_ns"] for r in rows), "rows": rows}
    lib.save(HERE / "comparison.json", result)
    lib.lock("comparison", [HERE / "predictions.lock.json", HERE / "comparison.json", CONTROLS / "reference.lock.json",
                             CONTROLS / "reference.json", PILOT / "comparison.lock.json", PILOT / "delivery.lock.json"])
    for kind, row in result.items():
        print(kind, row["all"], "native proof cases", row["native_proof_cases"], "state changes", row["state_changes"], flush=True)


if __name__ == "__main__":
    phases = {"freeze": freeze, "prepare": prepare, "score": score, "analyze": analyze}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    activate()
    phases[parser.parse_args().phase]()
