"""Compare the precommitted expanded-pool arms and separate original-pool diagnostics."""

from collections import Counter, defaultdict
from expanded import ARMS, ENDPOINTS, HERE, MAIN, NEW, REFERENCE, read, sha, worker, write
from analyze import grouped, interval, measures, paired


def by_task_position(rows):
    grid = defaultdict(dict)
    for row in rows:
        key = row["task"], row["endpoint"]
        if row["arm"] in grid[key]:
            raise ValueError(f"Duplicated comparison position {key}")
        grid[key][row["arm"]] = row
    return grid


def pool_diagnostics(rows):
    pairs = {
        "coverage_expanded_vs_original": ("coverage", "original_coverage"),
        "evidence_expanded_vs_original": ("evidence_generic", "original_evidence_generic"),
    }
    grid = by_task_position(rows)
    changes = {}
    for name, (a, b) in pairs.items():
        miss, penalty = defaultdict(list), defaultdict(list)
        for (task, _), positions in grid.items():
            ref = positions[a]["reference"]
            delta = int(positions[a]["state"] == "violated") - int(positions[b]["state"] == "violated")
            if ref == "violated":
                miss[task].append(delta)
            elif ref == "satisfied":
                penalty[task].append(delta)
        changes[name] = {"miss_reduction": interval(miss), "false_penalty_increase": interval(penalty)}
    interaction = {"miss_reduction": defaultdict(list), "false_penalty_increase": defaultdict(list)}
    for (task, _), positions in grid.items():
        ref = positions["coverage"]["reference"]
        indicator = {arm: int(r["state"] == "violated") for arm, r in positions.items()}
        contrast = ((indicator["evidence_generic"] - indicator["coverage"])
                    - (indicator["original_evidence_generic"] - indicator["original_coverage"]))
        if ref == "violated":
            interaction["miss_reduction"][task].append(contrast)
        elif ref == "satisfied":
            interaction["false_penalty_increase"][task].append(contrast)
    return {"metrics": {arm: measures([r for r in rows if r["arm"] == arm]) for arm in ARMS},
            "paired_deltas": changes, "interaction": {key: interval(value) for key, value in interaction.items()}}


def compare():
    for phase in ("method", "design", "generation", "scoring", "predictions"):
        worker.verify(phase)
    roster = read(HERE / "roster.json")
    refs = {(r["task"], r["endpoint"]): r for r in read(REFERENCE)["rows"]}
    selected = read(HERE / "selection.json")
    rows = []
    for row in read(HERE / "predictions.json"):
        task, endpoint = row["task"], row["endpoint"]
        original = refs[task, endpoint]
        file = HERE / "score_inputs" / f"{row['score_id']}.json"
        if file.is_file():
            packet = read(file)
            common = {k: v for k, v in packet.items() if k != "rubric"}
            available = {e[0] for e in common["queries"][0]["events"]}
            if (worker.key(packet) != row["score_id"] or worker.key(common) != row["common_query_digest"]
                    or not set(original["witness_events"]) <= available):
                raise ValueError(f"Nonmatching Query packet or missing reference evidence at {task}/{endpoint}")
        rows.append({**row, "reference": original["state"], "strength": original["strength"],
                     "reference_events": original["witness_events"], "reference_reason": original["reason"]})
    grid = by_task_position(rows)
    if set(grid) != {(task, endpoint) for task in roster["primary"] for endpoint in ENDPOINTS}:
        raise ValueError("Different task/endpoint allocation")
    for (task, endpoint), methods in grid.items():
        armset = set(ARMS if task in roster["pool_diagnostic"] else MAIN)
        if set(methods) != armset or len({r["common_query_digest"] for r in methods.values()}) != 1:
            raise ValueError(f"Inconsistent packet or arm set at {task}/{endpoint}")
    primary = [r for r in rows if r["arm"] in MAIN]
    direct = [r for r in primary if r["strength"] == "direct"]
    diagnostic = [r for r in rows if r["task"] in roster["pool_diagnostic"]]
    result = {
        "roster": roster,
        "reference_sha256": sha(REFERENCE),
        "source_inventory_sha256": sha(NEW / "admission.json"),
        "reference_states": dict(Counter(refs[t, ep]["state"] for t, ep in grid)),
        "support_pool_sizes": dict(Counter(len(entry["roles"]) for entry in selected.values())),
        "pair_changes": {
            "expanded_evidence_vs_expanded_coverage": sorted(t for t, p in selected.items()
                                                              if p["expanded"]["evidence"] != p["expanded"]["coverage"]),
            "expanded_evidence_vs_original_evidence": sorted(t for t, p in selected.items()
                                                              if p["expanded"]["evidence"] != p["original"]["evidence"]),
            "expanded_coverage_vs_original_coverage": sorted(t for t, p in selected.items()
                                                              if p["expanded"]["coverage"] != p["original"]["coverage"]),
        },
        "metrics": grouped(primary), "paired": paired(primary),
        "direct_metrics": grouped(direct), "direct_paired": paired(direct),
        "per_endpoint": {ep: grouped([r for r in primary if r["endpoint"] == ep]) for ep in ENDPOINTS},
        "original_pool_diagnostics": pool_diagnostics(diagnostic),
        "generation_costs": read(HERE / "generation_costs.json"),
        "scoring_costs": read(HERE / "scoring_costs.json"),
        "rows": rows,
    }
    path = HERE / "comparison.json"
    write(path, result)
    worker.lock("comparison", [Path(__file__), HERE / "predictions.lock.json", path])
    print("Tasks", len(roster["primary"]), "refs", result["reference_states"], "pool", result["support_pool_sizes"])
    for arm, metrics in result["metrics"].items():
        print(arm, {k: metrics[k] for k in ("exact", "miss", "false_penalty", "abstention", "technical_missing")})
    print("Pair changes", {k: len(v) for k, v in result["pair_changes"].items()}, flush=True)


if __name__ == "__main__":
    compare()
