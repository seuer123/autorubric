"""Evaluate fixed prospective comparisons with complete task-paired denominators."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from experiment import ARMS, HERE, PLAN, ROSTER, TASKS, lib
from register import put, read

COMPARISONS = {
    "whole_method": ("evidence_boundary", "coverage"),
    "support_selection": ("evidence_generic", "coverage"),
    "boundary_generation": ("evidence_boundary", "evidence_generic"),
    "random_over_coverage": ("random", "coverage"),
}


def key(row):
    return row["task"], row["query"], row["endpoint"]


def metrics(rows):
    reference = Counter(r["reference"] for r in rows)
    outputs = Counter(r["state"] for r in rows)
    return {
        "exact": [sum(r["state"] == r["reference"] for r in rows), len(rows)],
        "miss": [sum(r["reference"] == "violated" and r["state"] != "violated" for r in rows), reference["violated"]],
        "false_penalty": [sum(r["reference"] == "satisfied" and r["state"] == "violated" for r in rows), reference["satisfied"]],
        "unknown_to_violation": [
            sum(r["reference"] == "unknown" and r["state"] == "violated" for r in rows), reference["unknown"]
        ],
        "abstention": [outputs["unknown"], len(rows)],
        "not_applicable": [outputs["not_applicable"], len(rows)],
        "resolved_applicable": [
            sum(r["reference"] in ("violated", "satisfied") and r["state"] in ("violated", "satisfied") for r in rows),
            reference["violated"] + reference["satisfied"],
        ],
        "technical_missing": [outputs[None], len(rows)],
    }


def interval(task_cells):
    means = {t: sum(v) / len(v) for t, v in sorted(task_cells.items())}
    values = list(means.values())
    n = len(values)
    if not n:
        return {"estimate": None, "interval95": None, "by_task": {}}
    rng = Random(211204)
    samples = sorted(sum(rng.choices(values, k=n)) / n for _ in range(10000))
    return {"estimate": sum(values) / n, "interval95": [samples[250], samples[9749]],
            "by_task": means, "tasks_with_difference": sum(v != 0 for v in values)}


def compare(rows):
    per_cell = defaultdict(dict)
    for row in rows:
        per_cell[key(row)][row["arm"]] = row
    result = {}
    for name, (candidate, baseline) in COMPARISONS.items():
        miss, penalties = defaultdict(list), defaultdict(list)
        changed = []
        for cell, methods in sorted(per_cell.items()):
            assert set(methods) == set(ARMS)
            a, b = methods[candidate], methods[baseline]
            assert a["reference"] == b["reference"]
            diff = int(a["state"] == "violated") - int(b["state"] == "violated")
            if a["reference"] == "violated":
                miss[cell[0]].append(diff)
            if a["reference"] == "satisfied":
                penalties[cell[0]].append(diff)
            if a["state"] != b["state"]:
                changed.append({"task": cell[0], "query": cell[1], "endpoint": cell[2],
                                "reference": a["reference"], "strength": a["strength"],
                                "candidate": a["state"], "baseline": b["state"]})
        result[name] = {"candidate": candidate, "baseline": baseline, "task_balanced_miss_reduction": interval(miss),
                        "task_balanced_false_penalty_increase": interval(penalties),
                        "changed_cells": changed}
    return result


def merge():
    reference = {}
    for shard in ROSTER["reference_shards"]:
        for row in read(HERE / "reference" / f"{shard}.json")["rows"]:
            assert key(row) not in reference
            reference[key(row)] = row
    queries = read(HERE / "query_index.json")
    result, seen = [], set()
    for row in read(HERE / "predictions.json"):
        k = key(row)
        assert (*k, row["arm"]) not in seen and row["arm"] in ARMS
        seen.add((*k, row["arm"]))
        ref, query = reference[k], queries[row["task"]]
        assert query["episode"] == row["query"]
        ids = set(query["event_ids"])
        assert set(row["evidence"]) <= ids and set(ref["witness_events"]) <= ids
        ident = row["score_id"]
        p = HERE / "score_inputs" / f"{ident}.json"
        if p.exists():
            input_packet = read(p)
            assert lib.key(input_packet) == ident
            assert lib.key({k: v for k, v in input_packet.items() if k != "rubric"}) == query["digest"]
        result.append({**row, "reference": ref["state"], "strength": ref["strength"],
                       "reference_event_ids": ref["witness_events"]})
    assert len(result) == len(reference) * len(ARMS)
    return result, reference


def show(rows):
    return {a: metrics([r for r in rows if r["arm"] == a]) for a in ARMS}


def freeze():
    lib.lock("analysis_plan", [Path(__file__), HERE / "protocol.json", HERE / "registration.lock.json"])


def analyze():
    lib.verify("analysis_plan")
    lib.verify("predictions")
    rows, reference = merge()
    direct = [r for r in rows if r["strength"] == "direct"]
    selection = read(HERE / "selection.json")["tasks"]
    changed_tasks = [t for t, r in selection.items() if r["evidence"] != r["coverage"]]
    changed_positive_tasks = sorted({r["task"] for r in reference.values()
                                     if r["state"] == "violated" and r["task"] in changed_tasks})
    alternate = [r for r in reference.values() if isinstance(r.get("alternate"), dict)
                 and r["alternate"].get("state") in ("satisfied", "violated", "unknown", "not_applicable")]
    alternate_states = {key(r): r["alternate"]["state"] for r in alternate}
    alternate_rows = [{**r, "reference": alternate_states.get(key(r), r["reference"])} for r in rows]
    costs = read(HERE / "costs.json")
    out = {"scope": PLAN["scope"], "task_count": len(TASKS),
           "counts_by_shifts": dict(Counter(r["required_shifts"] for r in TASKS.values())),
           "reference_state": dict(Counter(r["state"] for r in reference.values())),
           "reference_strength": dict(Counter(r["strength"] for r in reference.values())),
           "reference_violations_after_changed_pair": changed_positive_tasks,
           "pair_changes": changed_tasks,
           "metrics": show(rows), "direct_only": show(direct),
           "per_endpoint": {ep: show([r for r in rows if r["endpoint"] == ep]) for ep in PLAN["endpoints"]},
           "paired": compare(rows), "paired_direct_only": compare(direct),
           "alternate_scope": {"typed_alternate_cells": [list(k) for k in alternate_states],
                               "metrics": show(alternate_rows), "paired": compare(alternate_rows)},
           "physical_cost": {p: costs[p]["physical_union"] for p in ("generation", "scoring")},
           "rows": rows}
    put(HERE / "comparison.json", out)
    lib.lock("comparison", [HERE / "comparison.json", HERE / "analysis_plan.lock.json", HERE / "predictions.lock.json"])
    print("reference", out["reference_state"], out["reference_strength"])
    print("pair changed", changed_tasks, "with positives", changed_positive_tasks)
    for arm, results in out["metrics"].items():
        print(arm, {k: results[k] for k in ("exact", "miss", "false_penalty", "abstention", "technical_missing")})


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("freeze", "analyze"))
    {"freeze": freeze, "analyze": analyze}[parser.parse_args().phase]()
