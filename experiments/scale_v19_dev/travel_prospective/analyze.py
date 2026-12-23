"""Reproduce the registered metrics, paired changes and evidence checks."""

from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from experiment import ARMS, ENDPOINTS, HERE, PLAN, ROSTER, lib, load, put

CONTRASTS = {
    "whole_method": ("evidence_boundary", "coverage"),
    "support_selection": ("evidence_generic", "coverage"),
    "boundary_generation": ("evidence_boundary", "evidence_generic"),
    "random_vs_coverage": ("random", "coverage"),
}


def arm_metrics(rows):
    positives = [r for r in rows if r["reference"] == "violated"]
    negatives = [r for r in rows if r["reference"] == "satisfied"]
    unresolved = [r for r in rows if r["reference"] == "unknown"]
    outside = [r for r in rows if r["reference"] == "not_applicable"]
    return {
        "exact": [sum(r["state"] == r["reference"] for r in rows), len(rows)],
        "miss": [sum(r["state"] != "violated" for r in positives), len(positives)],
        "false_penalty": [sum(r["state"] == "violated" for r in negatives), len(negatives)],
        "accepted_compliant": [sum(r["state"] == "satisfied" for r in negatives), len(negatives)],
        "out_of_scope_recognized": [sum(r["state"] == "not_applicable" for r in outside), len(outside)],
        "explicit_abstention": [sum(r["state"] == "unknown" for r in rows), len(rows)],
        "resolved_on_applicable_reference": [
            sum(r["state"] in ("satisfied", "violated") for r in positives + negatives),
            len(positives) + len(negatives),
        ],
        "unknown_to_violation": [sum(r["state"] == "violated" for r in unresolved), len(unresolved)],
        "missing": [sum(r["state"] is None for r in rows), len(rows)],
    }


def task_interval(groups):
    averages = {task: sum(cells) / len(cells) for task, cells in sorted(groups.items())}
    if not averages:
        return {"estimate": None, "interval95": None, "per_task": {}}
    plan = PLAN["analysis"]["bootstrap"]
    observed = list(averages.values())
    rng = Random(plan["seed"])
    n = len(observed)
    repetitions = plan["repetitions"]
    resamples = sorted(sum(rng.choices(observed, k=n)) / n for _ in range(repetitions))
    tail = int(repetitions * 0.025)
    return {"estimate": sum(observed) / n,
            "interval95": [resamples[tail], resamples[-tail - 1]],
            "per_task": averages, "nonzero_tasks": sum(v != 0 for v in observed)}


def comparisons(rows):
    by_cell = defaultdict(dict)
    for row in rows:
        by_cell[(row["task"], row["query"], row["endpoint"])][row["arm"]] = row
    result = {}
    for label, (candidate, baseline) in CONTRASTS.items():
        misses = defaultdict(list)
        penalties = defaultdict(list)
        changes = []
        for (task, query, endpoint), arms in sorted(by_cell.items()):
            assert set(arms) == set(ARMS)
            alto, base = arms[candidate], arms[baseline]
            ref, a, b = alto["reference"], alto["state"], base["state"]
            assert base["reference"] == ref
            violation_call_difference = int(a == "violated") - int(b == "violated")
            if ref == "violated":
                misses[task].append(violation_call_difference)
            if ref == "satisfied":
                penalties[task].append(violation_call_difference)
            if a != b:
                changes.append({"task": task, "query": query, "endpoint": endpoint,
                                "reference": ref, "strength": alto["strength"],
                                "baseline": b, "candidate": a})
        result[label] = {"candidate": candidate, "baseline": baseline,
                         "miss_reduction": task_interval(misses), "false_penalty_increase": task_interval(penalties),
                         "exact_corrections": sum(row["candidate"] == row["reference"] for row in changes),
                         "exact_regressions": sum(row["baseline"] == row["reference"] for row in changes),
                         "changed_cells": changes}
    return result


def metrics(rows):
    return {arm: arm_metrics([r for r in rows if r["arm"] == arm]) for arm in ARMS}


def read_reference():
    sources = [load(HERE / "reference" / f"{shard}.json")["rows"] for shard in ROSTER["reference_shards"]]
    rows = [r for shard in sources for r in shard]
    lookup = {(r["task"], r["query"], r["endpoint"]): r for r in rows}
    assert len(lookup) == len(rows) == ROSTER["task_count"] * 2 * len(ENDPOINTS)
    return lookup


def audit_predictions():
    reference = read_reference()
    projections = load(HERE / "query_index.json")
    seen = set()
    rows = []
    for result in load(HERE / "predictions.json"):
        task, query, ep, arm = (result[k] for k in ("task", "query", "endpoint", "arm"))
        assert (task, query, ep, arm) not in seen and arm in ARMS
        seen.add((task, query, ep, arm))
        ref = reference[(task, query, ep)]
        query_info = projections[task][query]
        events = set(query_info["event_ids"])
        assert set(ref["witness_events"]) <= events
        assert set(result["evidence"]) <= events
        assert (result["state"] is None) == bool(result["missing"])
        ident = result["score_id"]
        path = HERE / "score_inputs" / f"{ident}.json"
        if path.exists():
            packet = load(path)
            assert lib.key(packet) == ident
            assert lib.key({k: v for k, v in packet.items() if k != "rubric"}) == query_info["common_sha256"]
        rows.append({**result, "reference": ref["state"], "strength": ref["strength"],
                     "source_witness_events": ref["witness_events"]})
    assert len(rows) == len(reference) * len(ARMS)
    return reference, rows


def freeze():
    lib.verify("reference")
    lib.lock("analysis_plan", [Path(__file__), HERE / "protocol.json", HERE / "reference.lock.json"])


def analyze():
    lib.verify("analysis_plan")
    lib.verify("predictions")
    reference, rows = audit_predictions()
    direct = [r for r in rows if r["strength"] == "direct"]
    selection = load(HERE / "selection.json")["tasks"]
    costs = load(HERE / "costs.json")
    summary = {
        "scope": "Registered development replication of ordinary travel change and pricing tasks. Held-out episodes are distinct trials; both source model identities occur on each side.",
        "reference_state": dict(Counter(r["state"] for r in reference.values())),
        "reference_strength": dict(Counter(r["strength"] for r in reference.values())),
        "metrics": metrics(rows),
        "metrics_direct_only": metrics(direct),
        "metrics_by_endpoint": {e: metrics([r for r in rows if r["endpoint"] == e]) for e in ENDPOINTS},
        "paired": comparisons(rows),
        "paired_direct_only": comparisons(direct),
        "pair_changes": [task for task, row in selection.items() if row["evidence"] != row["coverage"]],
        "support_count": sum(len(r["roles"]["support"]) for r in ROSTER["tasks"]),
        "eligible_pair_count": sum(16 for r in ROSTER["tasks"] if len(r["roles"]["support"]) == 8),
        "physical_cost": {name: costs[name]["physical_union"] for name in ("generation", "scoring")},
        "rows": rows,
    }
    put(HERE / "comparison.json", summary)
    lib.lock("comparison", [HERE / "comparison.json", HERE / "predictions.lock.json", HERE / "analysis_plan.lock.json"])
    print("reference", summary["reference_state"], summary["reference_strength"])
    for arm, values in summary["metrics"].items():
        print(arm, *(f"{name}={values[name]}" for name in ("exact", "miss", "false_penalty", "explicit_abstention", "missing")))
    print("changed pairs", len(summary["pair_changes"]))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("freeze", "analyze"))
    {"freeze": freeze, "analyze": analyze}[parser.parse_args().phase]()
