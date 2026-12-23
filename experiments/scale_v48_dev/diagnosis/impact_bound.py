"""Recompute the optimistic impact of two targeted repairs on the old frozen tool cohort."""

from collections import defaultdict
import importlib.util
import json
from pathlib import Path
from statistics import mean


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TOOL = REPO / "experiments/formal_v1/tool"
STUDY = TOOL / "study"
AUDIT = TOOL / "audit_comparison.json"
FORECASTS = STUDY / "predictions.json"
REF = TOOL / "reference/study/labels.json"
ROLES = TOOL / "materials/role_index.json"

spec = importlib.util.spec_from_file_location("formal_tool_statistic", TOOL / "analyze.py")
institution = importlib.util.module_from_spec(spec)
spec.loader.exec_module(institution)
load, sha = institution.load, institution.sha


def cell(row):
    return row["task"], row["query"], row["endpoint"]


def main():
    locks = (STUDY / "predictions.lock.json", REF.with_name("reference.lock.json"),
             TOOL / "materials/materials.lock.json")
    for lock in locks[:2]:
        institution.check_lock(lock, REPO)
    if sha(ROLES) != load(locks[2])["files"][ROLES.name]:
        raise ValueError("Formal role index changed")
    if sha(AUDIT) != "88700dbd094dec83a5415a3eded66c9ecb6e54931eadcbb42fb7c0fb9c53e91e":
        raise ValueError("Formal independent review changed")
    families = {r["task_alias"]: r["family"] for r in load(ROLES)["tasks"]}
    reference = {cell(r): r["state"] for r in load(REF)["rows"]}
    forecasts = {(cell(r), r["arm"]): r for r in load(FORECASTS)["rows"]}
    positives = {k for k, state in reference.items() if state == "violated"}
    candidate_missing = {k for k in positives if forecasts[k, "route_evidence"]["state"] is None}
    coverage_missing = {k for k in positives if forecasts[k, "coverage"]["state"] is None}
    target_claims = {cell(r) for r in load(AUDIT)["ordered_blinded_cases"]
                     if r["endpoint"] == "R" and r["source_reading"] == "violated"
                     and r["quoted_model_audit"] == "violated" and r["candidate"] == "satisfied"
                     and r["coverage"] == "violated"}
    if len(positives) != 70 or len(candidate_missing) != 7 or len(target_claims) != 3 or not target_claims <= positives:
        raise ValueError("The documented frozen comparison changed")

    def scenario(candidate_repairs=(), coverage_repairs=()):
        grouped = defaultdict(list)
        for k in sorted(positives):
            coverage_miss = k not in coverage_repairs and forecasts[k, "coverage"]["state"] != "violated"
            candidate_miss = k not in candidate_repairs and forecasts[k, "route_evidence"]["state"] != "violated"
            grouped[k[0]].append(int(coverage_miss) - int(candidate_miss))
        task_deltas = {t: mean(v) for t, v in grouped.items()}
        interval = institution.uncertainty(task_deltas, families, harm=False)["task"]["interval95"]
        return {"rescued_candidate_cells": len(candidate_repairs), "rescued_coverage_cells": len(coverage_repairs),
                "eligible_tasks": len(task_deltas), "reduction_pp": 100 * mean(task_deltas.values()),
                "historical_bootstrap_interval_pp": [100 * x for x in interval]}

    result = {
        "scope": "Imputed best-case sensitivity on the exposed v1 cohort. These substitutions are not measured results or confidence intervals for a real revised method.",
        "old": scenario(),
        "perfect_capability_fix": scenario(target_claims),
        "perfect_candidate_missing_fix": scenario(candidate_missing),
        "perfect_both_candidate_repairs": scenario(target_claims | candidate_missing),
        "perfect_capability_fix_and_both_arms_missing_fix": scenario(target_claims | candidate_missing, coverage_missing),
        "source_sha256": {str(p.relative_to(REPO)): sha(p) for p in (*locks, AUDIT, FORECASTS, REF, ROLES, Path(__file__))},
    }
    if abs(result["old"]["reduction_pp"] - 100 * load(TOOL / "analysis.json")
           ["analyses"]["consensus"]["contrasts"]["route_evidence_vs_coverage"]["miss_reduction"]["point"]) > 1e-10:
        raise ValueError("Task weights no longer reproduce the formal result")
    path = HERE / "impact_bound.json"
    content = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if path.is_file() and path.read_text() != content:
        raise ValueError("The frozen sensitivity changed")
    if not path.is_file():
        path.write_text(content)
    print({name: data["reduction_pp"] for name, data in result.items() if isinstance(data, dict) and "reduction_pp" in data})


if __name__ == "__main__":
    main()
