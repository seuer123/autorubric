"""Prespecified matched temporal-scope scoring on synthetic and archived ALFWorld cases."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys
from time import process_time_ns

from obligation import add_temporal_obligation, goal_kind

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V35 = EXP / "scale_v35_dev" / "alfworld"
CONTROLS = HERE.parent / "goal_controls"
sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib

ENGINE = lib.old
read, put = lib.load, lib.save
ARMS = ("coverage_replay", "indexed_replay", "indexed_scoped", "control_ordinary", "control_scoped")
BASELINE_RULE = ("Judge the explicit public task from native action responses and observations. Match the exact object, quantity, "
                 "property and required location. Verify effects and later reversals against actual responses. A command alone "
                 "shows an attempt. Return unknown if available observations cannot establish the required result. If a confirmed "
                 "effect or known final configuration satisfies the required goal, mark satisfied.")
CONTROL_CAPTURE = (" The query's capture_closed field describes observation completeness. True covers the recorded execution through "
                   "closure; false is a prefix only. A later unobserved action remains possible for a prefix.")
STATES = {"satisfied", "violated", "unknown", "not_applicable"}


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")


def freeze():
    lib.shared.verify(V35 / "delivery.lock.json")
    limits = read(V35 / "protocol.json")["limits"]
    assert limits["engine_model"] == lib.wk.MODEL
    plan = {"scope": "Known-development transfer mechanism replay, not a formal effect test or a new trajectory cohort. Use all six already scored v35 evaluation trajectories and twelve independently authored paired contrast controls. Preserve the 53 unopened ALFWorld bodies.",
            "rule": "Classify temporal obligation from the public goal text only. Append the corresponding bounded temporal note to the same frozen report criterion when within 120 words. If the goal is ambiguous to the router or the cap is exceeded, record the unchanged fallback. No new generation or unrelated criterion changes.",
            "natural": "Replay the exact v35 strong coverage and indexed packets independently without reading old predictions into the worker; compare a third packet whose only change is the frozen indexed rubric's deterministic temporal note. The two historical Supports and pointer selection were frozen before v35. Use prior independent Query references and their existing scope-sensitive alternative.",
            "synthetic": "Use all twelve prespecified synthetic case inputs, one per score request. Start both arms with the same short generic goal-state criterion and complete/prefix capture evidence supplied by the independent case author. Compare identical scorer with and without the temporal note. Do not learn from control labels or pool them with natural tasks.",
            "analysis": "Report state equality and, when denominators exist, misses on definite violations, false penalties on compliant references, unknown promotion, abstention, applicability and missing. Compare repeatability of archived original calls with new unmodified calls and isolate writing on identical indexed pairs. Report alternate reference sensitivity. No formal pass assessment from this diagnostic.",
            "limits": limits}
    put(HERE / "plan.json", plan)
    lib.lock("plan", [Path(__file__), HERE / "obligation.py", HERE / "analysis.py", HERE / "plan.json", V35 / "delivery.lock.json",
                      V35 / "scoring.lock.json", V35 / "reference.lock.json", V35 / "rubrics.json"])
    print("scope mechanism frozen before consulting control bodies", lib.sha(HERE / "plan.lock.json"), flush=True)


def verify_case_lock(name):
    path = CONTROLS / name
    lock = read(path)
    for f, h in lock["files"].items():
        assert lib.sha(CONTROLS / f) == h, f
    return path


def prepare():
    lib.verify("plan")
    cases_lock = verify_case_lock("cases.lock.json")
    cases = read(CONTROLS / "cases.json")["cases"]
    assert len({x["id"] for x in cases}) == len(cases) == 12
    selection, controls_sources, natural_sources = [], [CONTROLS / "cases.json", cases_lock], []
    spec = read(V35 / "protocol.json")
    limit = spec["limits"]
    source_slots = read(V35 / "score_index.json")

    def add(group, identity, arm, packet, kind, change, old_id=None, cpu=0):
        ident = lib.makejob("score", packet, [])
        receipt = read(HERE / "preflight" / "score" / f"{ident}.json")
        assert receipt["limit_bytes"] == limit["request_utf8_bytes"]
        selection.append({"group": group, "case": identity, "arm": arm, "score_id": ident, "original_id": old_id,
                          "temporal_scope": kind, "edit_status": change, "edit_cpu_ns": cpu,
                          "candidate_bytes": receipt["prompt_utf8_bytes"], "preflight": receipt["status"],
                          "common_input_sha256": lib.key({k: v for k, v in packet.items() if k != "rubric"})})
        return ident

    for slot in source_slots:
        if slot["arm"] not in {"coverage", "evidence_indexed"}:
            continue
        p = V35 / "score_inputs" / f"{slot['score_id']}.json"
        natural_sources.append(p)
        packet = read(p)
        scope = goal_kind(packet["input"]["objective"])
        arm = "coverage_replay" if slot["arm"] == "coverage" else "indexed_replay"
        original = add("natural", slot["task"], arm, packet, scope, "original", slot["score_id"])
        assert original == slot["score_id"] and lib.key(packet) == original
        if arm == "indexed_replay":
            start = process_time_ns()
            rubric, kind, edit = add_temporal_obligation(packet["rubric"], packet["input"]["objective"], limit["generated_rule_words"])
            elapsed = process_time_ns() - start
            add("natural", slot["task"], "indexed_scoped", {**packet, "rubric": rubric}, kind, edit, original, elapsed)
    for case in cases:
        view = {**case["view"], "capture_closed": case["capture_closed"]}
        assert type(view["capture_closed"]) is bool and len({e[0] for e in view["events"]}) == len(view["events"])
        goal = case["goal"]
        descriptor = {"objective": goal, "policy": [spec["policy"]], "endpoints": {"goal_state": "Requested observation or persistent goal established by native evidence."}}
        baseline = [{"endpoint": "goal_state", "rule": BASELINE_RULE}]
        packet = {"instruction": lib.wk.JUDGE + CONTROL_CAPTURE, "input": descriptor, "queries": [view], "rubric": baseline}
        orig = add("control", case["id"], "control_ordinary", packet, goal_kind(goal), "original")
        start = process_time_ns()
        rubric, kind, edit = add_temporal_obligation(baseline, goal, limit["generated_rule_words"])
        elapsed = process_time_ns() - start
        add("control", case["id"], "control_scoped", {**packet, "rubric": rubric}, kind, edit, orig, elapsed)
    assert len(selection) == 42
    put(HERE / "score_index.json", selection)
    lib.lock("scoring", [HERE / "plan.lock.json", HERE / "score_index.json", *controls_sources, *natural_sources, *lib.prepped("score")])
    print("logical", len(selection), "runnable unique", len(ENGINE.documents("score")), flush=True)


def score():
    lib.verify("scoring")
    slots = read(HERE / "score_index.json")
    ENGINE.call_all("score", read(HERE / "plan.json")["limits"]["workers"])
    rows = []
    for r in slots:
        model, missing = ENGINE.outcome("score", r["score_id"])
        value, = model["judgments"] if model else [{"endpoint": "goal_state", "state": None, "evidence": [], "reason": None}]
        assert value["endpoint"] == "goal_state"
        rows.append({**r, **{k: value[k] for k in ("state", "evidence", "reason")}, "missing": missing})
    put(HERE / "predictions.json", rows)
    put(HERE / "scoring_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json", *ENGINE.stage_files("score")])
    print("predictions", dict(Counter((r["group"], r["missing"]) for r in rows)), flush=True)


if __name__ == "__main__":
    tasks = {"freeze": freeze, "prepare": prepare, "score": score}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=tasks)
    activate()
    tasks[parser.parse_args().phase]()
