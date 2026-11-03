#!/usr/bin/env python3
"""Offline dev-only negative control for relation selection.

The control objective builds state/path sets, never a relation graph. The exact
cost oracle intentionally retains engine relation notes to isolate the objective
and lookahead effects. No service, model client, environment file or API is used.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import math
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab import engine

TOLERANCE = 1e-12
STATES = {"satisfied", "violated", "na", "unknown"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


class ThresholdObjective:
    """Independent feature filtering and set thresholds; no edge construction."""

    def __init__(self, task, weights=None):
        self.weights = dict(engine.WEIGHTS if weights is None else weights)
        if (set(self.weights) != {"requirement", "contrast", "alternative"}
                or any(isinstance(w, bool) or not isinstance(w, (int, float))
                       or not math.isfinite(w) or w < 0 for w in self.weights.values())):
            raise ValueError("Weights must be finite nonnegative requirement/contrast/alternative values.")
        self.requirements, self.features = {}, {}
        for req in task.get("requirements", []):
            rid = req.get("id")
            if not isinstance(rid, str) or not rid or rid in self.requirements:
                raise ValueError("Requirement ids must be nonempty and unique.")
            self.requirements[rid] = req
        seen = set()
        for trajectory in task.get("trajectories", []):
            tid = trajectory.get("id")
            if not isinstance(tid, str) or not tid or tid in seen:
                raise ValueError("Trajectory ids must be nonempty and unique.")
            seen.add(tid)
            if trajectory.get("role") not in {"support", "query"}:
                raise ValueError("Trajectory roles must be explicit.")
            if trajectory["role"] != "support":
                continue
            steps = {step.get("id"): step for step in trajectory.get("steps", [])}
            if (len(steps) != len(trajectory.get("steps", []))
                    or any(not isinstance(sid, str) or not sid for sid in steps)):
                raise ValueError("Step ids must be nonempty and unique.")
            usable = {}
            for rid, feature in trajectory.get("features", {}).items():
                if rid not in self.requirements or not isinstance(feature, dict):
                    continue
                state = feature.get("state", "unknown")
                if not isinstance(state, str) or state not in STATES:
                    raise ValueError("Invalid weak feature state.")
                evidence = feature.get("evidence", [])
                if not isinstance(evidence, list) or any(not isinstance(sid, str) for sid in evidence):
                    raise ValueError("Evidence must be a list of step ids.")
                difficulty = feature.get("difficulty")
                if difficulty is not None and (isinstance(difficulty, bool)
                        or not isinstance(difficulty, (int, float)) or not math.isfinite(difficulty)
                        or not 0 <= difficulty <= 1):
                    raise ValueError("Invalid weak difficulty.")
                known = set(evidence) & steps.keys()
                valid = bool(known) and len(known) == len(set(evidence))
                nonempty = any(any(steps[sid].get(k) not in (None, "", {}, [])
                                   for k in ("content", "arguments", "result")) for sid in known)
                req = self.requirements[rid]
                same_condition = "condition" not in feature or feature["condition"] == req.get("condition")
                applicable = "applicable" not in feature or feature["applicable"] is True
                if state not in {"satisfied", "violated"} or not (valid and nonempty and same_condition and applicable):
                    continue
                path = feature.get("path", "")
                path = path.strip() if isinstance(path, str) else ""
                if path.lower() in {"unknown", "na", "n/a", "none", "null"}:
                    path = ""
                usable[rid] = (state, path)
            self.features[tid] = usable
        self.ids = tuple(sorted(self.features))
        self.available = self.count_sets(self.ids)

    def count_sets(self, ids):
        if not set(ids) <= self.features.keys():
            raise ValueError("Only support ids may enter the threshold objective.")
        seen_states, allowed_satisfied_paths = {}, {}
        state_categories, path_categories = set(), set()
        for tid in ids:
            for rid, (state, path) in self.features[tid].items():
                req = self.requirements[rid]
                branch = canonical(req.get("condition", ""))
                seen_states.setdefault(rid, set()).add(state)
                state_categories.add((rid, branch, state))
                if path:
                    path_categories.add((rid, branch, state, path))
                declared = req.get("allowed_paths", [])
                allowed = ({p.strip() for p in declared if p.strip()}
                           if isinstance(declared, list) and all(isinstance(p, str) for p in declared) else set())
                if state == "satisfied" and path in allowed:
                    allowed_satisfied_paths.setdefault(rid, set()).add(path)
        eligible = {rid for rid, req in self.requirements.items() if req.get("condition") and req.get("source")}
        return {
            "requirement": set(seen_states),
            "contrast": {rid for rid in eligible if seen_states.get(rid) == {"satisfied", "violated"}},
            "alternative": {rid for rid in eligible if len(allowed_satisfied_paths.get(rid, set())) >= 2},
            "state": state_categories, "path": path_categories,
        }

    def coverage(self, ids):
        counts = self.count_sets(ids)
        return {key: {"covered": len(value), "total": len(self.available[key]),
                      "ratio": len(value) / len(self.available[key]) if self.available[key] else 0.0}
                for key, value in counts.items()}

    def value(self, ids, kind="threshold"):
        c = self.coverage(ids)
        if kind == "coverage":
            return 0.5 * c["state"]["ratio"] + 0.5 * c["path"]["ratio"]
        if kind != "threshold":
            raise ValueError("Unknown objective.")
        return sum(weight * c[key]["ratio"] for key, weight in self.weights.items())

    def activates_threshold(self, ids):
        counts = self.count_sets(ids)
        return bool(counts["contrast"] or counts["alternative"])


def subsets(ids):
    for size in range(len(ids) + 1):
        for chosen in itertools.combinations(ids, size):
            yield frozenset(chosen)


def greedy(control, costs, budget, *, objective="threshold", lookahead="single"):
    """Recompute singles/pairs without a stored edge list or engine optimizer."""
    if lookahead not in {"single", "threshold_pairs", "all_pairs"}:
        raise ValueError("Unknown lookahead.")
    chosen, trace = frozenset(), []
    if costs[chosen] > budget:
        raise ValueError("Task context is outside the budget.")
    while True:
        additions = {frozenset([tid]) for tid in control.ids if tid not in chosen}
        if lookahead != "single":
            # These are optimizer moves, not relation edges. The eligibility
            # test itself sees only aggregate state/path sets of each move.
            for pair in itertools.combinations(control.ids, 2):
                if lookahead == "all_pairs" or control.activates_threshold(pair):
                    addition = frozenset(pair) - chosen
                    if addition:
                        additions.add(addition)
        current = control.value(chosen, objective)
        candidates = []
        for addition in additions:
            proposed = chosen | addition
            if costs[proposed] > budget:
                continue
            gain = control.value(proposed, objective) - current
            if gain <= TOLERANCE:
                continue
            incremental = costs[proposed] - costs[chosen]
            candidates.append((gain / max(1, incremental), incremental, tuple(sorted(addition)), gain, costs[proposed]))
        if not candidates:
            break
        ratio, incremental, added, gain, cost = min(candidates, key=lambda row: (-row[0], row[1], row[2]))
        chosen |= frozenset(added)
        trace.append({"added_ids": list(added), "gain": gain, "incremental_bytes": incremental,
                      "material_bytes": cost, "utility": control.value(chosen, objective), "gain_per_byte": ratio})
    return {"selected_ids": sorted(chosen), "material_bytes": costs[chosen],
            "utility": control.value(chosen, objective), "trace": trace}


def optimum(records, budget, key):
    feasible = [r for r in records if r["material_bytes"] <= budget]
    best = max(r[key] for r in feasible)
    ties = sorted((r for r in feasible if abs(r[key] - best) <= TOLERANCE),
                  key=lambda r: (r["material_bytes"], tuple(r["selected_ids"])))
    return {"utility": best, "selected_ids": ties[0]["selected_ids"],
            "material_bytes": ties[0]["material_bytes"], "all_tied_subsets": [r["selected_ids"] for r in ties]}


def inspect_task(task, *, max_support=10):
    if task.get("split") != "dev" or task.get("provenance", {}).get("kind") != "public":
        raise ValueError("Mechanism diagnostics accept public dev tasks only.")
    # A caller may supply a full task; discard Query before any analysis.
    task = {**task, "trajectories": [tr for tr in task.get("trajectories", []) if tr.get("role") == "support"]}
    if not task.get("requirements") or not task["trajectories"] or any(not tr.get("features") for tr in task["trajectories"]):
        raise ValueError("Existing requirements and support weak annotations are required.")
    if not 1 <= len(task["trajectories"]) <= max_support or max_support > 16:
        raise ValueError("Support count exceeds the explicit exhaustive-enumeration limit.")
    settings = engine._selection_config(task, None)
    control = ThresholdObjective(task, settings["relation_weights"])
    analysis = engine._analysis(task)
    records, costs = [], {}
    for chosen in subsets(control.ids):
        costs[chosen] = engine.estimate_tokens(engine._material(task, analysis, set(chosen)))
        observed = engine._utility(analysis, set(chosen), "relations", settings)
        threshold = control.value(chosen)
        coverage = control.value(chosen, "coverage")
        records.append({"selected_ids": sorted(chosen), "material_bytes": costs[chosen],
                        "engine_relations_utility": observed, "threshold_utility": threshold,
                        "absolute_difference": abs(observed - threshold), "coverage_utility": coverage,
                        "coverage_absolute_difference": abs(coverage - engine._utility(analysis, set(chosen), "coverage", settings)),
                        "threshold_counts": control.coverage(chosen)})
    budgets = sorted({cost for cost in costs.values() if cost >= costs[frozenset()]})
    checks = []
    for budget in budgets:
        engines = {}
        for method in ("relations", "relations_single", "coverage"):
            result = engine.select_trajectories(task, method, budget)
            engines[method] = {"selected_ids": result["selected_ids"], "material_bytes": result["estimated_tokens"],
                               "utility": engine._utility(analysis, set(result["selected_ids"]), method, settings),
                               "trace": [{"added_ids": t["added_ids"], "gain": t["gain"],
                                          "incremental_bytes": t["incremental_tokens"], "material_bytes": t["estimated_tokens"],
                                          "utility": t["utility"], "gain_per_byte": t["gain_per_token"]} for t in result["trace"]]}
        controls = {
            "threshold_single": greedy(control, costs, budget),
            "threshold_same_candidates": greedy(control, costs, budget, lookahead="threshold_pairs"),
            "threshold_all_pairs": greedy(control, costs, budget, lookahead="all_pairs"),
            "coverage_single": greedy(control, costs, budget, objective="coverage"),
            "coverage_same_candidates": greedy(control, costs, budget, objective="coverage", lookahead="threshold_pairs"),
            "coverage_all_pairs": greedy(control, costs, budget, objective="coverage", lookahead="all_pairs"),
        }
        for value in list(engines.values()) + list(controls.values()):
            value["threshold_utility"] = control.value(value["selected_ids"])
            value["coverage_utility"] = control.value(value["selected_ids"], "coverage")
        checks.append({"budget_bytes": budget, "feasible_subset_count": sum(r["material_bytes"] <= budget for r in records),
                       "optima": {key: optimum(records, budget, key) for key in ("engine_relations_utility", "threshold_utility", "coverage_utility")},
                       "engine": engines, "controls": controls,
                       "relations_replayed_exactly": engines["relations"] == controls["threshold_same_candidates"],
                       "relations_single_replayed_exactly": engines["relations_single"] == controls["threshold_single"],
                       "coverage_replayed_exactly": engines["coverage"] == controls["coverage_single"],
                       "threshold_all_pairs_changes_selection": controls["threshold_all_pairs"]["selected_ids"] != controls["threshold_same_candidates"]["selected_ids"],
                       "coverage_all_pairs_changes_selection": controls["coverage_all_pairs"]["selected_ids"] != controls["coverage_single"]["selected_ids"]})
    max_difference = max(r["absolute_difference"] for r in records)
    return {"task_id": task["id"], "split": "dev", "domain": task.get("domain"),
            "support_input_sha256": fingerprint(task), "support_count": len(control.ids),
            "subset_count": len(records), "budget_threshold_count": len(budgets),
            "weights": settings["relation_weights"], "available_counts": {k: len(v) for k, v in control.available.items()},
            "max_absolute_difference": max_difference,
            "max_coverage_difference": max(r["coverage_absolute_difference"] for r in records),
            "objective_equal_on_all_subsets": max_difference <= TOLERANCE,
            "same_candidate_greedy_equal_at_all_budgets": all(c["relations_replayed_exactly"] for c in checks),
            "single_greedy_equal_at_all_budgets": all(c["relations_single_replayed_exactly"] for c in checks),
            "coverage_greedy_equal_at_all_budgets": all(c["coverage_replayed_exactly"] for c in checks),
            "subsets": records, "budget_checks": checks}


def load_dev_tasks(dataset_path, database_path, requested=None):
    """Read only dev annotations via SQLite mode=ro; never instantiate Lab."""
    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    if dataset.get("schema_version") != 1 or not isinstance(dataset.get("tasks"), list):
        raise ValueError("Expected normalized schema_version=1 dataset.")
    dev = {}
    for raw in dataset["tasks"]:
        # Non-dev payloads are not copied, hashed, analyzed or queried in SQLite.
        if raw.get("split") != "dev":
            continue
        if raw.get("provenance", dataset.get("provenance", {})).get("kind") != "public":
            continue
        if raw["id"] in dev:
            raise ValueError("Duplicate dev task id.")
        dev[raw["id"]] = raw
    ids = sorted(dev if requested is None else requested)
    if len(set(ids)) != len(ids) or any(tid not in dev for tid in ids):
        raise ValueError("Requested task ids must be unique public dev tasks.")
    tasks, skipped = [], []
    path = Path(database_path).resolve()
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) if path.exists() else None
    try:
        if connection:
            connection.execute("PRAGMA query_only=ON")
        for tid in ids:
            raw = dev[tid]
            visible = {k: copy.deepcopy(raw[k]) for k in ("id", "title", "domain", "split", "goal", "policy", "tools", "requirements", "provenance") if k in raw}
            visible.setdefault("provenance", copy.deepcopy(dataset.get("provenance", {})))
            visible["trajectories"] = [{k: copy.deepcopy(tr[k]) for k in ("id", "model", "role", "steps", "features", "provenance") if k in tr} for tr in raw.get("trajectories", [])]
            # Lab's existing source_digest covers the full visible dev task.
            # Query is used only in this version-integrity hash, never diagnostics.
            original_digest = hashlib.sha256(json.dumps(visible, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            row = connection.execute("SELECT payload FROM objects WHERE kind=? AND id=?", ("annotation", tid)).fetchone() if connection else None
            if row:
                annotation = json.loads(row[0])
                if annotation.get("source_digest") != original_digest:
                    skipped.append({"task_id": tid, "reason": "stale_annotation_source_digest"})
                    continue
                visible["requirements"] = annotation["requirements"]
                for tr in visible["trajectories"]:
                    if tr["role"] == "support":
                        tr["features"] = annotation["features"].get(tr["id"], {})
            visible["trajectories"] = [tr for tr in visible["trajectories"] if tr["role"] == "support"]
            if not visible.get("requirements") or not visible["trajectories"] or any(not tr.get("features") for tr in visible["trajectories"]):
                skipped.append({"task_id": tid, "reason": "existing_support_annotations_incomplete"})
                continue
            tasks.append(visible)
    finally:
        if connection:
            connection.close()
    return tasks, skipped


def run_check(dataset_path, database_path, *, requested=None, max_support=10):
    tasks, skipped = load_dev_tasks(dataset_path, database_path, requested)
    results = [inspect_task(task, max_support=max_support) for task in tasks]
    equal = bool(results) and all(t["objective_equal_on_all_subsets"] for t in results)
    replayed = bool(results) and all(t["same_candidate_greedy_equal_at_all_budgets"]
                                   and t["single_greedy_equal_at_all_budgets"]
                                   and t["coverage_greedy_equal_at_all_budgets"] for t in results)
    budgets = [row for task in results for row in task["budget_checks"]]
    diagnostics = {
        "budget_threshold_checks": len(budgets),
        "available_contrast_groups": sum(t["available_counts"]["contrast"] for t in results),
        "available_alternative_groups": sum(t["available_counts"]["alternative"] for t in results),
        "relations_vs_coverage_different_subsets": sum(row["engine"]["relations"]["selected_ids"] != row["engine"]["coverage"]["selected_ids"] for row in budgets),
        "threshold_restricted_vs_all_pairs_different_subsets": sum(row["threshold_all_pairs_changes_selection"] for row in budgets),
        "threshold_single_vs_restricted_pairs_different_subsets": sum(row["engine"]["relations"]["selected_ids"] != row["engine"]["relations_single"]["selected_ids"] for row in budgets),
        "coverage_single_vs_all_pairs_different_subsets": sum(row["coverage_all_pairs_changes_selection"] for row in budgets),
        "coverage_single_vs_matching_pairs_different_subsets": sum(row["engine"]["coverage"]["selected_ids"] != row["controls"]["coverage_same_candidates"]["selected_ids"] for row in budgets),
        "relations_greedy_below_exact_threshold_optimum": sum(row["engine"]["relations"]["threshold_utility"] + TOLERANCE < row["optima"]["threshold_utility"]["utility"] for row in budgets),
        "warning": "Budget grid counts are internal weak-annotation diagnostics, not independent samples or accuracy metrics.",
    }
    return {"schema_version": 1, "kind": "dev_only_mechanism_negative_control",
            "scope": {"split": "dev", "query_used_for_objective": False,
                      "query_used_only_for_existing_dev_annotation_version_hash": True,
                      "nondev_task_payloads_analyzed": False, "model_calls": 0, "new_api_cost_usd": 0,
                      "reference_labels_used": False, "annotation_status": "weak_unverified_not_reference",
                      "objective_control_builds_pair_edges": False,
                      "cost_oracle_uses_engine_relation_notes": True},
            "code_sha256": {"lab/engine.py": hashlib.sha256((ROOT / "lab/engine.py").read_bytes()).hexdigest(),
                            "scripts/check_mechanism.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
            "cost_definition": "Shared exact UTF-8 canonical material bytes including existing engine relation notes; not an edge-free end-to-end pipeline comparison.",
            "tolerance": TOLERANCE, "task_count": len(results), "subset_count": sum(t["subset_count"] for t in results),
            "max_absolute_difference": max((t["max_absolute_difference"] for t in results), default=None),
            "objective_equal_on_all_examined_subsets": equal, "matching_candidate_greedy_replayed": replayed,
            "diagnostic_counts": diagnostics,
            "conclusion": ("Current relation utility is equivalent to nonlinear state/path threshold coverage on every enumerated dev subset. Relation naming is not a new representation; candidate contributions are objective weighting/thresholds, selection strategy or downstream evidence use, requiring further independent validation."
                           if equal else "No equivalence conclusion: no annotated dev tasks or an objective mismatch was found."),
            "not_accuracy_or_effectiveness": True, "skipped_dev_tasks": skipped, "tasks": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data/public_tau.json")
    parser.add_argument("--database", type=Path, default=ROOT / "var/lab.sqlite3")
    parser.add_argument("--output", type=Path, default=ROOT / "experiments/mechanism_control_dev.json")
    parser.add_argument("--task-id", action="append")
    parser.add_argument("--max-support", type=int, default=10)
    args = parser.parse_args(argv)
    report = run_check(args.dataset, args.database, requested=args.task_id, max_support=args.max_support)
    if args.output.resolve() in {args.dataset.resolve(), args.database.resolve()}:
        raise ValueError("Output must not overwrite input data or database.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), **{key: report[key] for key in
                     ("task_count", "subset_count", "max_absolute_difference", "objective_equal_on_all_examined_subsets", "matching_candidate_greedy_replayed")}}, ensure_ascii=False))
    return 0 if report["objective_equal_on_all_examined_subsets"] and report["matching_candidate_greedy_replayed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
