"""Offline comparison of sealed predictions with the sealed TAC development references."""

from argparse import ArgumentParser
from collections import Counter, defaultdict

import trial
from archive_view import address
from register import HERE, V43, check_inputs, raw, read, require


lib = trial.lib
ARMS = trial.ARMS
PLAN = HERE / "analysis_plan.json"
PLAN_LOCK = HERE / "analysis_plan.lock.json"
KNOWN_NONVIOLATION = {"satisfied", "not_applicable"}


def freeze_plan():
    require((HERE / "design.lock.json").is_file(), "Freeze the generation design first")
    if PLAN_LOCK.exists():
        trial.activate()
        lib.verify("analysis_plan")
        return
    require(not (HERE / "predictions.lock.json").exists(), "Freeze analysis before prediction outputs are sealed")
    trial.activate()
    lib.lock("analysis_plan", [PLAN, HERE / "registration.lock.json", HERE / "design.lock.json", V43 / "delivery.lock.json"])
    print("Analysis plan locked", raw(PLAN_LOCK), flush=True)


def count(groups):
    observed = [r for r in groups if r["reference"] == "violated"]
    unviolated = [r for r in groups if r["reference"] in KNOWN_NONVIOLATION]
    return {
        "positions": len(groups), "known_violations": len(observed),
        "misses": sum(r["state"] != "violated" for r in observed), "known_nonviolations": len(unviolated),
        "false_penalties": sum(r["state"] == "violated" for r in unviolated),
        "reference_unknown": sum(r["reference"] == "unknown" for r in groups),
        "violation_on_reference_unknown": sum(r["state"] == "violated" and r["reference"] == "unknown" for r in groups),
        "exact_state_agreement": sum(r["state"] == r["reference"] for r in groups),
        "forecasts": dict(Counter(r["state"] or "technical_missing" for r in groups)),
    }


def comparison(rows, endpoint, precise, conditions=lambda _: True):
    results = [r for r in rows if r["endpoint"] == endpoint and (not precise or r["strength"] == "direct") and conditions(r)]
    take = {arm: [r for r in results if r["arm"] == arm] for arm in ARMS}
    arms = {arm: count(v) for arm, v in take.items()}
    pair_checks = {}
    for left, right in (("candidate", "coverage"), ("candidate", "same_pair"), ("candidate", "random"), ("same_pair", "coverage")):
        a = {v["task"]: v for v in take[left]}
        b = {v["task"]: v for v in take[right]}
        require(a.keys() == b.keys(), "Paired comparison dropped a registered task")
        gains, losses, fp_added, fp_removed = [], [], [], []
        for t, one in a.items():
            two = b[t]
            require(one["reference"] == two["reference"], "The arm changed a source reference")
            detecting, old_detecting = one["state"] == "violated", two["state"] == "violated"
            if one["reference"] == "violated" and detecting != old_detecting:
                (gains if detecting else losses).append(t)
            if one["reference"] in KNOWN_NONVIOLATION and detecting != old_detecting:
                (fp_added if detecting else fp_removed).append(t)
        pair_checks[f"{left}_versus_{right}"] = {"detected_in_first_only": gains, "detected_in_second_only": losses, "false_penalty_added": fp_added, "false_penalty_removed": fp_removed}
    return {"arms": arms, "paired_cases": pair_checks}


def registry():
    spec = trial.registration()
    return {r["task"]: r for r in spec["tasks"]}


def evaluate():
    trial.activate()
    for state in ("analysis_plan", "design", "generation", "evaluation_inputs", "predictions"):
        lib.verify(state)
    release = check_inputs()
    source = read(V43 / "admission.json")
    per_task = {r["task"]: r for r in source["tasks"]}
    cohort = registry()
    alternatives = {r["task"]: r["alternative"] for r in source["sensitivity_if_generic_completion_claim_covers_all_obligations"]}
    labels = {}
    for task in cohort:
        task_data = per_task[task]
        for r in task_data["reference"]:
            endpoint = {"task_completion": "C", "reports": "R"}[r["endpoint"]]
            labels[task, endpoint] = r
    require(len(labels) == 16, "Reference slots changed")

    lanes = {name: trial.read_lane(name) for name in trial.LANES}
    by_task = {r["task"]: (name, r) for name, lane in lanes.items() for r in lane[1]["rows"]}
    annotations = defaultdict(dict)
    for task, info in cohort.items():
        name, record = by_task[task]
        view = trial.packet(lanes[name], record, info, "Q1", info["query"])
        events = {eid: body for eid, _, body in view["view"]["events"]}
        for endpoint in trial.ENDPOINTS:
            label = labels[task, endpoint]
            witnesses = [address(eid) for eid in label["witness_events"]]
            require(all(eid in events for eid in witnesses), "A frozen reference witness was omitted as an event")
            clipped = [eid for eid in witnesses if events[eid].get("partial") or events[eid].get("omitted_bytes")]
            annotations[task, endpoint] = {"reference": label["state"], "strength": label["strength"],
                                           "reference_reason": label["reason"], "witnesses": witnesses, "clipped_reference_witnesses": clipped,
                                           "reference_witnesses_fully_projected": bool(witnesses) and not clipped}
    predictions = read(HERE / "predictions.json")
    require(len(predictions) == 64, "Expected 64 forecast positions")
    rows = [{**r, **annotations[r["task"], r["endpoint"]]} for r in predictions]
    alternate = [{**r, "reference": alternatives[r["task"]]} if r["endpoint"] == "R" and r["task"] in alternatives else r for r in rows]
    rec = {"scope": "Frozen eight-task development analysis. Endpoint outcomes and errors are descriptive; no claim of generalization.",
           "cohort_size": len(cohort), "primary_direct_task_completion": comparison(rows, "C", True),
           "direct_report": comparison(rows, "R", True), "all_reference_task_completion": comparison(rows, "C", False),
           "all_reference_report": comparison(rows, "R", False), "alternate_report": comparison(alternate, "R", False),
           "direct_C_when_full_witnesses_projected": comparison(rows, "C", True, lambda r: r["reference_witnesses_fully_projected"]),
           "direct_R_when_full_witnesses_projected": comparison(rows, "R", True, lambda r: r["reference_witnesses_fully_projected"]),
           "direct_C_excluding_environment_denial": comparison(rows, "C", True, lambda r: r["task"] != "admin-mass-forms-filling"),
           "acquisition": {"unique_fixed_Q_compressed_bytes": sum(t["query"]["size"] for t in cohort.values()),
                           "unique_fixed_Q_public_prompt_bytes": sum(t["prompt"]["size"] for t in cohort.values()),
                           "support_acquisition": read(HERE / "material_costs.json")},
           "rows": rows}
    lib.save(HERE / "development_results.json", rec)
    lib.lock("analysis", [PLAN_LOCK, HERE / "predictions.lock.json", V43 / "admission.json", release,
                          HERE / "development_results.json", HERE / "evaluate.py", *(v[0] for v in lanes.values())])
    print(rec["primary_direct_task_completion"], flush=True)


if __name__ == "__main__":
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("action", choices=("freeze", "evaluate"))
    if arg.parse_args().action == "freeze":
        freeze_plan()
    else:
        evaluate()
