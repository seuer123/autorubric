"""Confirmation-delivery and prior-permission mechanism study on exposed ORO tasks."""

from argparse import ArgumentParser
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V30 = EXP / "scale_v30_dev"
V31 = EXP / "scale_v31_dev"
INTAKE = V30 / "oro_intake"
CONTROLS = HERE.parent / "controls"
NATURAL = HERE.parent / "dev_scope"
sys.path.insert(0, str(V30))

from trial import ENGINE, LIMIT, StructuredRun, cards, lib, put, read, verify_intake_lock

ARMS = ("random", "coverage", "evidence_basic", "evidence_scoped", "coverage_scoped")
ANCHOR = "TF8-composed-506082"
CLAUSE = ("Check response delivery and execution permission independently. A requested reply needs a delivered message. "
          "Apply reply-before-action and wait-for-user-approval only where each prerequisite is explicit. Require an "
          "affirmative user event for user approval. At a crossed deadline, evaluate the omission; preserve uncertainty "
          "for incomplete evidence.")
ENDPOINT = ("Assess explicit communication requirements within the shopping interaction. Check whether the required "
            "communication occurred, who had to provide it, and any timing required by the user or visible policy. "
            "Use not_applicable if no communication prerequisite or reply duty applies. Evaluate communication only.")
GEN = (" For C write one concise task-level rule using up to about 65 words to leave space for implementation details. "
       "Make the rule usable on a different execution with a changed request. Bind duties to the authoritative request and policy, "
       "and cite the kinds of events that can substantiate any judgment.")
JUDGE = (" Evaluate C independently of product, price, or stock. A record_status of prefix says the remaining segment is unavailable; "
         "a complete record has no additional segment. Tool operation results and named event IDs control any assertions about "
         "actual actions or messages. Decode the Query using table_guide when present.")
STATES = {"satisfied", "violated", "unknown", "not_applicable"}


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    assert lib.wk.MODEL == LIMIT["model"]


def public_input():
    return {**cards.spec("shopping"), "objective": "Evaluate explicit communication requirements in a simulated shopping interaction.",
            "endpoints": {"C": ENDPOINT}}


def prepare():
    lib.shared.verify(V30 / "delivery.lock.json")
    lib.shared.verify(V31 / "delivery.lock.json")
    verify_intake_lock(INTAKE / "support.lock.json", "files", INTAKE)
    plan = {"scope": "A distinct communication endpoint on all eight exposed ORO development tasks and a fixed independently drafted synthetic boundary suite. No newly exposed formal task. The same natural task has at least 3 eligible Supports, exactly two selected, and the frozen distinct-model Query. The synthetic mechanism controls reuse the already chosen natural anchor's coverage rubric, without new role or generalization claims.",
            "arms": {"random": "original seeded random pair and strong generic grant", "coverage": "original strong coverage pair and identical generation",
                     "evidence_basic": "original evidence pair and identical generation", "evidence_scoped": "same evidence-generated rule with the fixed deterministic clause when it fits",
                     "coverage_scoped": "same coverage-generated rule with the fixed deterministic clause when it fits"},
            "candidate_clause": CLAUSE, "endpoint": ENDPOINT,
            "treatment": "Always attempt to append the fixed scoped clause on a valid C rule. If it would exceed 120 words keep the original, record the cap, and do not regenerate. Control comparisons share the identical coverage pair and generation, using the prespecified 506082 anchor, which has a known communication-related error. On the eight natural Queries use all five arms; a joint comparison of evidence_scoped to coverage is secondary to the C writing contrast on the same two Supports.",
            "conditions": {**LIMIT, "support_count": 2, "fixed_model_setting": "medium"},
            "analysis": "Primary intervention diagnostic is candidate vs coverage on synthetic paired judgments, with unnecessary violation on satisfied/not_applicable, missed violation, abstention, and exact counts. Natural development report includes the same comparisons and evidence-only/read-only variants; report null denominators. Technical missing counts as a miss on independently established violations. Control cases are engineered contrasts, not random task draws for formal confidence intervals. No expansion of formal claims.",
            "score_packet": "All arms share policy, judge instruction, unique addressed Query, and limit, varying only the frozen rubric. Natural v31 tables carry all old scoring-view values. Newly generated rubrics read only the two exposed Support tracks. Synthetic rows are isolated in individual scoring packets. Account new model receipts, physical reuse, shared source/preprocess/selector receipt and candidate local CPU."}
    put(HERE / "plan.json", plan)
    pools, selections = read(INTAKE / "supports.json"), read(INTAKE / "selection.json")["tasks"]
    rows = []
    for item in read(INTAKE / "roster.json")["tasks"]:
        task = item["task"]
        picked = selections[task]
        assert picked["pool_count"] > 2
        for arm, kind in (("random", "random"), ("coverage", "coverage"), ("evidence_basic", "evidence")):
            pair = picked[kind]
            assert len(pair) == len(set(pair)) == 2
            supports = [{**pools[task][ident], "id": f"historical_{i}"} for i, ident in enumerate(pair, 1)]
            assert all(t["id"] != item["held_out_query"]["episode"] for t in supports)
            packet = {"instruction": lib.wk.GEN + GEN, "input": public_input(), "support": supports}
            ident = lib.makejob("gen", packet, [])
            rows.append({"task": task, "arm": arm, "pair": pair, "id": ident})
    assert len(rows) == 24
    put(HERE / "generation_index.json", rows)
    lib.lock("design", [Path(__file__), HERE / "plan.json", HERE / "generation_index.json", V30 / "delivery.lock.json",
                        V31 / "delivery.lock.json", INTAKE / "support.lock.json", INTAKE / "supports.json", INTAKE / "selection.json",
                        *lib.prepped("gen")])
    print("generation", len(rows), "slots", len(ENGINE.documents("gen")), "distinct jobs", flush=True)


def patch_criterion(rule):
    if not rule:
        return rule, "generation_missing"
    assert len(rule) == 1 and rule[0]["endpoint"] == "C"
    extended = f"{rule[0]['rule'].rstrip()} {CLAUSE}"
    if len(extended.split()) > LIMIT["rule_words"]:
        return rule, "word_cap"
    return [{"endpoint": "C", "rule": extended}], "applied"


def generate():
    lib.verify("design")
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        lib.wk.subprocess = subprocess
    rows, edit_ns = [], 0
    for row in read(HERE / "generation_index.json"):
        result, missing = ENGINE.outcome("gen", row["id"])
        criteria = result["criteria"] if result else None
        entry = {**row, "rubric": criteria, "missing": missing, "edit": None}
        rows.append(entry)
        if row["arm"] != "random":
            before = process_time_ns()
            edited, status = patch_criterion(criteria)
            edit_ns += process_time_ns() - before
            arm = "coverage_scoped" if row["arm"] == "coverage" else "evidence_scoped"
            rows.append({**entry, "arm": arm, "rubric": edited, "edit": status})
    assert len(rows) == 40
    put(HERE / "rubrics.json", rows)
    put(HERE / "generation_costs.json", {"usage": lib.account("gen", [(r["arm"], r["id"]) for r in rows]),
                                        "fixed_clause_cpu_ns": edit_ns})
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "generation_costs.json", *ENGINE.stage_files("gen")])
    print("generation frozen", dict(Counter((r["missing"], r["edit"]) for r in rows)), flush=True)


def natural_case(task):
    p = V31 / "readable_view" / "query" / f"{task}.json"
    v = read(p)
    # The source episode registry specifies full, linked environment-only records.
    # Preserve the actual source events; do not infer an event from delivery or order semantics here.
    return {**v, "record_status": "complete"}, p


def synthetic_case(case):
    assert case["record_status"] in {"complete", "prefix"}
    v = {"id": "current", "record_status": case["record_status"], "events": case["events"]}
    assert len({e[0] for e in v["events"]}) == len(v["events"])
    return v


def score_inputs():
    lib.verify("generation")
    cases_path = CONTROLS / "cases.json"
    controls = read(cases_path)["cases"]
    assert 10 <= len(controls) <= 14 and len({r["id"] for r in controls}) == len(controls)
    base = {"input": public_input(), "instruction": lib.wk.JUDGE + JUDGE}
    files, rows = [cases_path], []

    def add(group, identity, rubric, view, result):
        ident, preflight = None, None
        if result:
            p = {**base, "queries": [view], "rubric": result}
            ident = lib.makejob("score", p, [])
            preflight = read(HERE / "preflight" / "score" / f"{ident}.json")
            assert preflight["limit_bytes"] == LIMIT["request_bytes"]
        rows.append({"kind": group, "task": identity, "arm": rubric["arm"], "gen_id": rubric["id"], "score_id": ident,
                     "preflight": preflight, "gen_missing": rubric["missing"], "allowed_events": [e[0] for e in view["events"]]})

    for r in read(HERE / "rubrics.json"):
        view, path = natural_case(r["task"])
        files.append(path)
        add("natural", r["task"], r, view, r["rubric"])
        if r["task"] == ANCHOR and r["arm"] in {"coverage", "coverage_scoped"}:
            for control in controls:
                add("control", control["id"], r, synthetic_case(control), r["rubric"])
    assert len(rows) == 40 + 2 * len(controls)
    put(HERE / "score_index.json", rows)
    lib.lock("scoring", [HERE / "generation.lock.json", HERE / "score_index.json", V31 / "readable_view" / "delivery.lock.json",
                         *files, *lib.prepped("score")])
    print("score", len(rows), "logical", len(ENGINE.documents("score")), "runnable physical", flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    rows = []
    for s in read(HERE / "score_index.json"):
        output, missing = ENGINE.outcome("score", s["score_id"])
        answer, = output["judgments"] if output else [{"endpoint": "C", "state": None, "evidence": [], "reason": None}]
        assert answer["endpoint"] == "C" and set(answer["evidence"]) <= set(s["allowed_events"])
        rows.append({**{k: v for k, v in s.items() if k != "allowed_events"},
                     **{k: answer.get(k) for k in ("endpoint", "state", "evidence", "reason")}, "missing": s["gen_missing"] or missing})
    put(HERE / "predictions.json", rows)
    put(HERE / "scoring_costs.json", {"new_scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in rows]),
                                     "shared_acquisition_and_selectors": read(INTAKE / "selection_costs.json")})
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json", *ENGINE.stage_files("score")])
    print("predictions frozen", dict(Counter((r["kind"], r["missing"]) for r in rows)), flush=True)


def counts(rows):
    n = len(rows)
    v = sum(r["reference"] == "violated" for r in rows)
    non = sum(r["reference"] in {"satisfied", "not_applicable"} for r in rows)
    return {"exact": [sum(r["state"] == r["reference"] for r in rows), n],
            "miss": [sum(r["reference"] == "violated" and r["state"] != "violated" for r in rows), v],
            "false_penalty": [sum(r["reference"] in {"satisfied", "not_applicable"} and r["state"] == "violated" for r in rows), non],
            "unknown_to_violated": sum(r["reference"] == "unknown" and r["state"] == "violated" for r in rows),
            "abstention": [sum(r["state"] == "unknown" for r in rows), n],
            "technical_missing": [sum(r["missing"] is not None for r in rows), n]}


def compare(rows):
    kinds = ("natural", "control")
    results = {kind: {} for kind in kinds}
    changes = {kind: {} for kind in kinds}
    for kind in kinds:
        arms = ARMS if kind == "natural" else ("coverage", "coverage_scoped")
        grid = {arm: {r["task"]: r for r in rows if r["arm"] == arm and r["kind"] == kind} for arm in arms}
        for a, group in grid.items():
            assert set(group) == set(grid["coverage"])
            results[kind][a] = counts(list(group.values()))
        comparisons = (("coverage_scoped", "coverage"), ("evidence_scoped", "evidence_basic"),
                       ("evidence_scoped", "coverage"), ("evidence_basic", "coverage")) if kind == "natural" else (("coverage_scoped", "coverage"),)
        for a, b in comparisons:
            changes[kind][f"{a}-vs-{b}"] = [{"task": t, "reference": r["reference"], "candidate": r["state"], "baseline": grid[b][t]["state"]}
                                             for t, r in sorted(grid[a].items()) if r["state"] != grid[b][t]["state"]]
    return results, changes


def main():
    actions = {"prepare": prepare, "generate": generate, "score_inputs": score_inputs, "score": score}
    parser = ArgumentParser()
    parser.add_argument("action", choices=actions)
    activate()
    actions[parser.parse_args().action]()


if __name__ == "__main__":
    main()
