"""Separate viable scoring differences from failure to generate a rubric."""

from collections import defaultdict
from pathlib import Path

from analyze import compare, key, show
from experiment import ARMS, HERE, lib
from register import put, read


def misses(row):
    if row["state"] is None:
        return 0, 1
    value = int(row["state"] != "violated")
    return value, value


def compute():
    lib.verify("comparison")
    rows = read(HERE / "comparison.json")["rows"]
    grid = defaultdict(dict)
    for row in rows:
        grid[key(row)][row["arm"]] = row
    common, positive_discordances = [], []
    bounds = defaultdict(list)
    for cell, arms in sorted(grid.items()):
        assert set(arms) == set(ARMS)
        if all(r["state"] is not None for r in arms.values()):
            common.extend(arms.values())
        base, cand = (arms[a] for a in ("coverage", "evidence_boundary"))
        if cand["reference"] != "violated":
            continue
        bl, bh = misses(base)
        cl, ch = misses(cand)
        bounds[cell[0]].append((bl - ch, bh - cl))
        if (base["state"] == "violated") != (cand["state"] == "violated"):
            positive_discordances.append({"task": cell[0], "query": cell[1], "endpoint": cell[2],
                                          "strength": cand["strength"], "baseline": base["state"],
                                          "candidate": cand["state"], "baseline_missing": base["missing"],
                                          "candidate_missing": cand["missing"]})
    task_bounds = {t: [sum(v[i] for v in cells) / len(cells) for i in range(2)] for t, cells in bounds.items()}
    aggregate = [sum(v[i] for v in task_bounds.values()) / len(task_bounds) for i in range(2)] if task_bounds else None
    result = {"method": "Complete four-arm scored cells only, plus logical bounds for every missing positive in the prespecified end-to-end comparison.",
              "common_cells": len(common) // len(ARMS), "common_metrics": show(common),
              "common_paired": compare(common), "paired_task_reduction_imputation_bounds": aggregate,
              "task_reduction_bounds": task_bounds, "positive_discordances": positive_discordances}
    output = HERE / "availability.json"
    put(output, result)
    lib.lock("availability", [Path(__file__), output, HERE / "comparison.lock.json"])
    print("common cells", result["common_cells"], "bounds", aggregate, "positive changes", len(positive_discordances))


if __name__ == "__main__":
    compute()
