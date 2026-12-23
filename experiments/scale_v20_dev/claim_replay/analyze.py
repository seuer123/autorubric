"""Recompute same-packet and same-scorer development comparisons."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from replay import AUDIT, HERE, PLAN, RUBRIC, SOURCES, activate, lib, load, save


def cell(row):
    return row["task"], row["query"], row["endpoint"]


def prior_predictions(domain, arm):
    rows = load(SOURCES[domain] / "comparison.json")["rows"]
    by_cell = {cell(row): row for row in rows if row["arm"] == arm}
    assert len(by_cell) == PLAN["corpora"][domain]["reference_cells"]
    return by_cell


def metrics(rows, state_key):
    actuals = Counter(r["reference"] for r in rows)
    output = Counter(r[state_key] for r in rows)
    correct = sum(r[state_key] == r["reference"] for r in rows)
    missed = sum(r["reference"] == "violated" and r[state_key] != "violated" for r in rows)
    penalty = sum(r["reference"] == "satisfied" and r[state_key] == "violated" for r in rows)
    unsupported = sum(r["reference"] == "unknown" and r[state_key] == "violated" for r in rows)
    return {
        "exact": [correct, len(rows)],
        "miss": [missed, actuals["violated"]],
        "false_penalty": [penalty, actuals["satisfied"]],
        "unknown_to_violation": [unsupported, actuals["unknown"]],
        "abstention": [output["unknown"], len(rows)],
        "not_applicable": [output["not_applicable"], len(rows)],
        "technical_missing": [output[None], len(rows)],
    }


def paired(rows, before, after, reference):
    differences = defaultdict(list)
    for r in rows:
        if r["reference"] == reference:
            diff = int(r[after] == "violated") - int(r[before] == "violated")
            differences[r["task"]].append(diff)
    task_means = {k: sum(v) / len(v) for k, v in sorted(differences.items())}
    values = list(task_means.values())
    if not values:
        return {"difference": None, "interval95": None, "tasks": 0}
    boot = PLAN["analysis"]["bootstrap"]
    rng = Random(boot["seed"])
    n = len(values)
    samples = sorted(sum(rng.choices(values, k=n)) / n for _ in range(boot["samples"]))
    tail = boot["samples"] // 40
    return {"difference": sum(values) / n, "interval95": [samples[tail], samples[-tail - 1]],
            "tasks": n, "tasks_with_difference": sum(v != 0 for v in values)}


def summarize(rows, before, after):
    changes = [r for r in rows if r[before] != r[after]]
    return {
        "before": metrics(rows, before), "after": metrics(rows, after),
        "references": dict(Counter(r["reference"] for r in rows)),
        "miss_reduction": paired(rows, before, after, "violated"),
        "false_penalty_increase": paired(rows, before, after, "satisfied"),
        "changes": [{k: r[k] for k in ("task", "query", "endpoint", "reference", "strength", before, after)}
                    for r in changes],
    }


def compare(rows, baseline, before, after):
    merged = []
    for current in rows:
        original = baseline[cell(current)]
        merged.append({**current, "baseline": original["state"], "reference": original["reference"],
                       "strength": original["strength"]})
    assert len({cell(r) for r in merged}) == len(merged) == len(baseline)
    endpoints = sorted({r["endpoint"] for r in merged})
    return {
        "all": summarize(merged, before, after),
        "direct_only": summarize([r for r in merged if r["strength"] == "direct"], before, after),
        "per_endpoint": {ep: summarize([r for r in merged if r["endpoint"] == ep], before, after) for ep in endpoints},
        "rows": merged,
    }


def analyze():
    report = {"scope": PLAN["scope"], "rubric": {}, "scorer": {}, "current_cost": {}, "source_cost": {}}
    rubric = activate(RUBRIC)
    lib.verify("predictions")
    r_rows = load(rubric / "predictions.json")
    for arm in PLAN["rubric_experiment"]["frozen_controls"]:
        report["rubric"][arm] = compare(r_rows, prior_predictions("travel", arm), "baseline", "state")
    report["current_cost"][RUBRIC] = load(rubric / "costs.json")

    audit = activate(AUDIT)
    lib.verify("predictions")
    a_rows = load(audit / "predictions.json")
    for domain, src in SOURCES.items():
        old = load(src / "costs.json")
        report["source_cost"][domain] = {
            "selection_file": f"{src.parent.name}/{src.name}/selection_costs.json",
            **{p: old[p]["logical_by_arm"] for p in ("generation", "scoring")},
        }
        for arm in PLAN["scorer_experiment"][f"{domain}_arms"]:
            group = [r for r in a_rows if r["domain"] == domain and r["source_arm"] == arm]
            rows = [{**r, "reduced_state": r["reduced"]["state"] if r["reduced"] else None} for r in group]
            prior = prior_predictions(domain, arm)
            report["scorer"][f"{domain}:{arm}"] = {
                "model_with_ledger": compare(rows, prior, "baseline", "state"),
                "reduced_ledger": compare(rows, prior, "baseline", "reduced_state"),
                "reducer_changes": sum(r["state"] != r["reduced_state"] for r in rows),
                "returned_checks": sum(len(r["checks"]) for r in rows),
            }
    report["current_cost"][AUDIT] = load(audit / "costs.json")
    output = HERE / "comparison.json"
    save(output, report)
    lib.old.register0(HERE / "comparison.lock.json", [
        output, HERE / "analysis_plan.lock.json", rubric / "predictions.lock.json", audit / "predictions.lock.json"
    ])
    for name, values in report["rubric"].items():
        print("rubric", name, values["all"]["before"], values["all"]["after"])
    for name, methods in report["scorer"].items():
        for method in ("model_with_ledger", "reduced_ledger"):
            block = methods[method]["all"]
            print("scorer", name, method, block["before"], block["after"], "changed by reducer",
                  methods["reducer_changes"])


def freeze():
    lib.old.register0(HERE / "analysis_plan.lock.json", [Path(__file__), HERE / "protocol.json", HERE / "replay.py"])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=["freeze", "analyze"])
    {"freeze": freeze, "analyze": analyze}[parser.parse_args().phase]()
