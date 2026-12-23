"""Reproduce the predeclared v27 BFCL comparisons without re-running models."""

from collections import Counter, defaultdict
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from trial import ARMS, DIAGNOSTIC_ARMS, ENDPOINTS, HERE, REFERENCE, V25, read, sha, worker, write

source = spec_from_file_location("bfcl_v25_frozen_metrics", V25 / "analyze.py")
if source is None or source.loader is None:
    raise RuntimeError("Missing previously frozen analysis helpers")
metrics = module_from_spec(source)
source.loader.exec_module(metrics)

CONTRASTS = {
    "selection_generic": ("marginal_generic", "coverage"),
    "writing_on_marginal_pair": ("marginal_semantic", "marginal_generic"),
    "writing_on_coverage_pair": ("coverage_semantic", "coverage"),
    "selection_semantic": ("marginal_semantic", "coverage_semantic"),
    "combined_vs_coverage": ("marginal_semantic", "coverage"),
    "public_only_vs_coverage": ("public_only", "coverage"),
    "random_vs_coverage": ("random", "coverage"),
}


def report(rows, arms):
    grid = defaultdict(dict)
    for row in rows:
        key = (row["task"], row["endpoint"])
        if row["arm"] in grid[key]:
            raise ValueError(f"Duplicate method for {key}")
        grid[key][row["arm"]] = row
    if any(set(bits) != set(arms) for bits in grid.values()):
        raise ValueError("A comparison position is missing")
    contrasts = {}
    for name, (treatment, control) in CONTRASTS.items():
        if treatment not in arms or control not in arms:
            continue
        miss, penalty, changes = defaultdict(list), defaultdict(list), []
        for (task, endpoint), pair in sorted(grid.items()):
            a, b = pair[treatment], pair[control]
            ref = a["reference"]
            delta = int(a["state"] == "violated") - int(b["state"] == "violated")
            if ref == "violated":
                miss[task].append(delta)
            elif ref == "satisfied":
                penalty[task].append(delta)
            if a["state"] != b["state"]:
                changes.append({"task": task, "endpoint": endpoint, "reference": ref,
                                "candidate": a["state"], "baseline": b["state"]})
        contrasts[name] = {"miss_reduction": metrics.interval(miss),
                           "false_penalty_increase": metrics.interval(penalty), "changed_predictions": changes}
    return {"arms": {arm: metrics.measures([r for r in rows if r["arm"] == arm]) for arm in arms},
            "reference_states_once": dict(Counter(next(iter(bits.values()))["reference"] for bits in grid.values())),
            "contrasts": contrasts}


def compare():
    for stage in ("method", "design", "generation", "scoring", "predictions"):
        worker.verify(stage)
    expected = {(r["task"], r["endpoint"]): r for r in read(REFERENCE)["rows"]}
    inventory = read(HERE / "source_inventory.json")
    roster = read(HERE / "roster.json")
    rows, observed = [], set()
    all_rows = read(HERE / "predictions.json")
    for row in all_rows:
        task, end, arm, stratum = (row[k] for k in ("task", "endpoint", "arm", "stratum"))
        witness = expected[task, end]
        key = task, end, arm, stratum
        if key in observed:
            raise ValueError(f"Multiple prediction rows: {key}")
        observed.add(key)
        file = HERE / "score_inputs" / f"{row['score_id']}.json"
        if file.exists():
            data = read(file)
            shared = {k: v for k, v in data.items() if k != "rubric"}
            available = {event[0] for event in shared["queries"][0]["events"]}
            if (worker.key(data) != row["score_id"] or worker.key(shared) != row["common_query_digest"]
                    or not set(witness["witness_events"]) <= available
                    or not set(row["evidence"]) <= available):
                raise ValueError(f"Query or witness mismatch for {key}")
        rows.append({**row, "reference": witness["state"], "strength": witness["strength"],
                     "reference_events": witness["witness_events"], "reference_reason": witness["reason"]})
    expected_keys = {(task, end, arm, split) for split, tasks in roster.items() for task in tasks
                     for end in ENDPOINTS for arm in (ARMS if split == "primary" else DIAGNOSTIC_ARMS)}
    if observed != expected_keys:
        raise ValueError("The run does not match the frozen roster and arm positions")

    commits = defaultdict(set)
    for row in rows:
        commits[row["task"]].add(row["common_query_digest"])
    if any(len(value) != 1 for value in commits.values()):
        raise ValueError("Scorer input differs between methods for the same task")
    result = {"roster": roster, "reference_sha256": sha(REFERENCE), "rows": rows,
              "generation_costs": read(HERE / "generation_costs.json"),
              "scoring_costs": read(HERE / "scoring_costs.json")}
    for split, tasks in roster.items():
        bits = [row for row in rows if row["stratum"] == split]
        arms = ARMS if split == "primary" else DIAGNOSTIC_ARMS
        result[split] = report(bits, arms)
        result[split]["direct"] = report([r for r in bits if r["strength"] == "direct"], arms)
        result[split]["pair_changes"] = [task for task in tasks
                                           if inventory[task]["pairs"]["coverage"] != inventory[task]["pairs"]["evidence"]]

    path = HERE / "comparison.json"
    write(path, result)
    worker.lock("comparison", [Path(__file__), HERE / "predictions.lock.json", path])
    for split in roster:
        group = result[split]
        print(split, group["reference_states_once"], "pair changes", group["pair_changes"])
        for arm, data in group["arms"].items():
            print(arm, {k: data[k] for k in ("exact", "miss", "false_penalty", "abstention", "technical_missing")})


if __name__ == "__main__":
    compare()
