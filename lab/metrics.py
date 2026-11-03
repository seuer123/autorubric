"""Offline research metrics against an explicitly independent human reference.

This module never derives reference labels from model features, generated
criteria, fixture scores, or missing annotations. It makes no statistical
independence claim for cached repetitions and calculates no confidence interval.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from typing import Any


STATES = {"satisfied", "violated", "na", "unknown"}
PRIMARY_STATES = ("satisfied", "violated")
HUMAN_KINDS = {"human", "human_reference", "human_reviewed"}


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _rate(numerator: int, denominator: int) -> dict:
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}


def _mean(values: list) -> float | None:
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def _unavailable(reason: str, *, errors: list | None = None, excluded: list | None = None) -> dict:
    return {"available": False, "reason": reason, "per_group": [],
            "errors": errors or [], "excluded": excluded or [],
            "notes": ["No fabricated or zero-valued substitute metrics were generated."]}


def _human_declaration(value: Any, expected_kind: str) -> bool:
    return (isinstance(value, dict) and value.get("kind") == expected_kind
            and value.get("independent") is True
            and isinstance(value.get("annotator_ids"), list)
            and bool(value["annotator_ids"])
            and all(isinstance(item, str) and item.strip() for item in value["annotator_ids"]))


def _validate_reference(tasks: list, rubrics: list, reference: dict, include_splits: tuple) -> tuple:
    errors, excluded = [], []
    task_index = {}
    for task in tasks:
        tid = task.get("id")
        if not isinstance(tid, str) or not tid or tid in task_index:
            errors.append("Dataset task ids must be nonempty and unique.")
        else:
            task_index[tid] = task
    if reference.get("schema_version") != 1:
        errors.append("Reference schema_version must be 1.")
    if not _human_declaration(reference.get("provenance"), "human_reference"):
        errors.append("Reference must declare independent human_reference provenance and annotator_ids.")
    if not _human_declaration(reference.get("mapping_provenance"), "human_reviewed"):
        errors.append("Criterion mappings need independent human_reviewed provenance and annotator_ids.")
    requirements = {}
    for item in reference.get("requirements", []):
        if not isinstance(item, dict):
            errors.append("Each reference requirement must be an object.")
            continue
        tid, rid = item.get("task_id"), item.get("reference_id")
        if tid not in task_index or not isinstance(rid, str) or not rid or not isinstance(item.get("text"), str) or not item["text"].strip():
            errors.append("Reference requirements need a known task_id, nonempty reference_id and independent text.")
            continue
        task = task_index[tid]
        if task.get("provenance", {}).get("kind") == "fixture":
            excluded.append({"task_id": tid, "reason": "fixture_task_excluded_from_research"})
            continue
        if task.get("split") not in include_splits:
            excluded.append({"task_id": tid, "reason": "split_outside_requested_reference_scope"})
            continue
        key = (tid, rid)
        if key in requirements:
            errors.append("Duplicate independent reference requirement: " + str(key))
        requirements[key] = item
    if not reference.get("requirements"):
        errors.append("An explicit independent reference requirements manifest is required.")
    eligible_tasks = {tid for tid, _ in requirements}
    query_index = {}
    for tid in eligible_tasks:
        seen = set()
        for trajectory in task_index[tid].get("trajectories", []):
            qid = trajectory.get("id")
            if not isinstance(qid, str) or not qid or qid in seen:
                errors.append("Trajectory ids must be nonempty and unique for " + tid)
            seen.add(qid)
            if trajectory.get("role") == "query":
                query_index[(tid, qid)] = trajectory
    scope = reference.get("query_trajectories")
    if scope is not None:
        explicit_scope = set()
        if not isinstance(scope, list) or not scope:
            errors.append("An explicit query_trajectories scope must be a nonempty list.")
        else:
            for item in scope:
                if not isinstance(item, dict):
                    errors.append("Each query scope entry must be an object.")
                    continue
                key = (item.get("task_id"), item.get("trajectory_id"))
                if key[0] in task_index and key[0] not in eligible_tasks:
                    continue
                if key not in query_index or key in explicit_scope:
                    errors.append("Query scope must contain unique, known query trajectories: " + str(key))
                explicit_scope.add(key)
            query_index = {key: value for key, value in query_index.items() if key in explicit_scope}
    for tid in eligible_tasks:
        if not any(key[0] == tid for key in query_index):
            errors.append("No explicitly evaluable query trajectory for " + tid)
    expected = {(tid, qid, rid) for (tid, qid) in query_index for (rtid, rid) in requirements if tid == rtid}
    labels = {}
    for item in reference.get("items", []):
        if not isinstance(item, dict):
            errors.append("Each reference item must be an object.")
            continue
        key = (item.get("task_id"), item.get("trajectory_id"), item.get("reference_id"))
        if key[0] in task_index and key[0] not in eligible_tasks:
            continue
        if key not in expected:
            errors.append("Reference item outside the predeclared requirement/query scope: " + str(key))
            continue
        if key in labels:
            errors.append("Duplicate reference item: " + str(key))
            continue
        if item.get("state") not in STATES:
            errors.append("Reference item needs an explicit four-state human label: " + str(key))
        source_kind = item.get("label_source", "human")
        if source_kind not in HUMAN_KINDS or item.get("provenance", {}).get("kind", "human") not in HUMAN_KINDS:
            errors.append("Model/weak labels cannot be reference truth: " + str(key))
        evidence = item.get("evidence")
        steps = {step.get("id") for step in query_index[key[:2]].get("steps", [])}
        if not isinstance(evidence, list) or any(not isinstance(sid, str) or sid not in steps for sid in evidence):
            errors.append("Reference evidence must cite existing visible query step ids: " + str(key))
        elif item.get("state") in PRIMARY_STATES and not evidence:
            errors.append("Observable human reference labels need visible evidence: " + str(key))
        labels[key] = item
    missing = expected - labels.keys()
    if missing:
        errors.append(f"Missing {len(missing)} human labels in the fixed requirement × query denominator; missing is not N/A.")
    rubric_index = {}
    for rubric in rubrics:
        rubric_id = rubric.get("id")
        if not isinstance(rubric_id, str) or not rubric_id or rubric_id in rubric_index:
            errors.append("Rubric ids must be nonempty and unique.")
        else:
            rubric_index[rubric_id] = rubric
    mappings, inverse = {}, {}
    for item in reference.get("criterion_mappings", []):
        if not isinstance(item, dict):
            errors.append("Each criterion mapping must be an object.")
            continue
        rubric = rubric_index.get(item.get("rubric_id"))
        if rubric is None or rubric.get("task_id") not in eligible_tasks:
            continue  # A reference file may include mappings for other experiments.
        tid, cid, rid = item.get("task_id"), item.get("criterion_id"), item.get("reference_id")
        known_criteria = {criterion.get("id") for criterion in rubric.get("criteria", []) if isinstance(criterion, dict)}
        if tid != rubric.get("task_id") or (tid, rid) not in requirements or cid not in known_criteria:
            errors.append("Criterion mapping must match the actual task, rubric criterion and independent requirement.")
            continue
        key = (rubric["id"], cid)
        reverse_key = (rubric["id"], rid)
        if key in mappings or reverse_key in inverse:
            errors.append("Mappings must be one-to-one within a rubric; ambiguous aggregation requires a separate protocol.")
            continue
        mappings[key], inverse[reverse_key] = rid, cid
    return errors, excluded, task_index, query_index, requirements, labels, rubric_index, mappings, inverse


def _failure(run: dict) -> bool:
    return bool(run.get("error")) or run.get("status") in ("failed", "error", "invalid", "cancelled")


def _origin(run: dict, all_runs: dict) -> str:
    seen = set()
    current = run
    while isinstance(current.get("cached_from"), str) and current.get("cached_from") in all_runs and current.get("cached_from") not in seen:
        previous = current["cached_from"]
        seen.add(previous)
        current = all_runs[previous]
    if current.get("execution_id"):
        return "execution:" + str(current["execution_id"])
    if current.get("provider_response_id"):
        return "response:" + str(current["provider_response_id"])
    if current.get("cached_from"):
        return "cached_origin:" + str(current["cached_from"])
    if current.get("cache_key"):
        # A shared key without explicit distinct execution evidence cannot prove
        # independent sampling, even if a caller forgot to set cache_hit.
        return "cache_key:" + str(current["cache_key"])
    if current.get("id"):
        return "run:" + str(current["id"])
    return "unidentified:" + hashlib.sha256(_canonical(current).encode()).hexdigest()


def _pick_run(candidates: list, run_index: dict) -> tuple[dict | None, str | None]:
    if not candidates:
        return None, "missing_run"
    by_origin = {}
    for run in candidates:
        origin = _origin(run, run_index)
        output = {"judgments": run.get("judgments"), "failure": _failure(run)}
        if origin in by_origin and _canonical(output) != _canonical(by_origin[origin][1]):
            return None, "conflicting_cached_outputs"
        by_origin[origin] = (run, output)
    if len(by_origin) != 1:
        return None, "multiple_executions_without_distinct_repeat_ids"
    return next(iter(by_origin.values()))[0], None


def _prediction_map(run: dict, rubric: dict, trajectory: dict, mappings: dict) -> tuple[dict, str | None]:
    if _failure(run):
        return {}, "failed_run"
    if run.get("task_id") != rubric.get("task_id") or run.get("trajectory_id") != trajectory.get("id"):
        return {}, "invalid_run_identity"
    if run.get("mode") == "fixture" or run.get("simulated") is True:
        return {}, "simulated_output_not_research_prediction"
    criteria = rubric.get("criteria")
    if not isinstance(criteria, list) or any(not isinstance(c, dict) or not isinstance(c.get("id"), str) for c in criteria):
        return {}, "invalid_rubric_schema"
    criterion_ids = [c["id"] for c in criteria]
    if len(criterion_ids) != len(set(criterion_ids)):
        return {}, "duplicate_rubric_criterion"
    judgments = run.get("judgments")
    if not isinstance(judgments, list):
        return {}, "invalid_judgments_schema"
    valid_steps = {step.get("id") for step in trajectory.get("steps", [])}
    predictions, seen = {}, set()
    for judgment in judgments:
        if not isinstance(judgment, dict):
            return {}, "invalid_judgment_schema"
        cid, state = judgment.get("criterion_id"), judgment.get("state")
        if not isinstance(cid, str) or not isinstance(state, str) or cid not in criterion_ids or cid in seen or state not in STATES:
            return {}, "invalid_or_duplicate_judgment"
        seen.add(cid)
        rid = mappings.get((rubric["id"], cid))
        if rid is None:
            return {}, "unmapped_judgment_outside_reference_scope"
        evidence = judgment.get("evidence")
        if not isinstance(evidence, list) or any(not isinstance(sid, str) or sid not in valid_steps for sid in evidence):
            return {}, "invalid_judgment_evidence"
        if state in PRIMARY_STATES and not evidence:
            return {}, "observable_judgment_without_evidence"
        predictions[rid] = state
    return predictions, None


def _task_metrics(task_id: str, rows: list) -> dict:
    primary = [row for row in rows if row["reference_state"] in PRIMARY_STATES]
    classes = {}
    for state in PRIMARY_STATES:
        tp = sum(row["reference_state"] == state and row["prediction"] == state for row in primary)
        fp = sum(row["reference_state"] != state and row["prediction"] == state for row in primary)
        fn = sum(row["reference_state"] == state and row["prediction"] != state for row in primary)
        support = tp + fn
        classes[state] = {"tp": tp, "fp": fp, "fn": fn, "support": support,
                          "f1": 2 * tp / (2 * tp + fp + fn) if support else None}
    violated = [row for row in primary if row["reference_state"] == "violated"]
    satisfied = [row for row in primary if row["reference_state"] == "satisfied"]
    return {
        "task_id": task_id, "reference_items": len(rows), "primary_items": len(primary),
        "macro_f1": _mean([value["f1"] for value in classes.values()]), "per_class": classes,
        "four_state_accuracy": _rate(sum(row["prediction"] == row["reference_state"] for row in rows), len(rows)),
        "violation_miss": _rate(sum(row["prediction"] != "violated" for row in violated), len(violated)),
        "violation_false_pass": _rate(sum(row["prediction"] == "satisfied" for row in violated), len(violated)),
        "legal_false_penalty": _rate(sum(row["prediction"] == "violated" for row in satisfied), len(satisfied)),
        "satisfied_item_error": _rate(sum(row["prediction"] != "satisfied" for row in satisfied), len(satisfied)),
        "error_reasons": dict(Counter(row["error"] for row in rows if row["error"])),
        "rows": rows,
    }


def evaluate_against_reference(tasks: list[dict], rubrics: list[dict], runs: list[dict],
                               reference: dict | None, *, include_splits: tuple = ("test",),
                               expected_groups: list[dict] | None = None) -> dict:
    """Score fixed human-reference cells; omit no failed or missing predictions.

    Reference schema is documented in docs/method.md. A group is identified by
    (experiment_id, method, repeat_id) on rubrics. Every group is evaluated over
    the same predeclared human reference scope, including tasks where it failed
    to produce a rubric. A cached execution may yield a group report, but is
    explicitly not a new independent repeat.
    """
    if reference is None or not isinstance(reference, dict):
        return _unavailable("independent_human_reference_required")
    if not all(isinstance(values, list) and all(isinstance(item, dict) for item in values) for values in (tasks, rubrics, runs)):
        return _unavailable("invalid_input_schema", errors=["tasks, rubrics and runs must be lists of objects."])
    for key in ("requirements", "items", "criterion_mappings"):
        if not isinstance(reference.get(key), list):
            return _unavailable("invalid_reference", errors=["reference." + key + " must be an explicit list."])
    try:
        validated = _validate_reference(tasks, rubrics, reference, tuple(include_splits))
    except (TypeError, ValueError, KeyError) as exc:
        return _unavailable("invalid_reference_or_mapping", errors=["Malformed reference or artifact structure: " + str(exc)])
    errors, excluded, task_index, query_index, requirements, labels, rubric_index, mappings, inverse = validated
    if errors:
        return _unavailable("invalid_reference_or_mapping", errors=errors, excluded=excluded)
    if not labels:
        return _unavailable("no_eligible_nonfixture_reference_items", excluded=excluded)
    groups = defaultdict(list)
    declared_groups = expected_groups if expected_groups is not None else reference.get("expected_groups", [])
    if not isinstance(declared_groups, list):
        return _unavailable("invalid_expected_groups", errors=["expected_groups must be a list."])
    for item in declared_groups:
        if not isinstance(item, dict) or not isinstance(item.get("method"), str) or not item["method"]:
            return _unavailable("invalid_expected_groups", errors=["Each expected group needs a nonempty method."])
        key = (str(item.get("experiment_id", "default")), str(item["method"]), str(item.get("repeat_id", 0)))
        groups[key] = []
    for rubric in rubrics:
        if rubric.get("task_id") not in {tid for tid, _ in requirements}:
            continue
        if rubric.get("mode") == "fixture" or rubric.get("simulated") is True:
            excluded.append({"rubric_id": rubric.get("id"), "reason": "fixture_rubric_excluded_from_research"})
            continue
        key = (str(rubric.get("experiment_id", "default")),
               str(rubric.get("method", rubric.get("selection", {}).get("method", "unspecified"))),
               str(rubric.get("repeat_id", 0)))
        groups[key].append(rubric)
    if not groups:
        return _unavailable("no_eligible_research_rubrics", excluded=excluded)
    run_index = {run["id"]: run for run in runs if isinstance(run.get("id"), str)}
    runs_by_query = defaultdict(list)
    unroutable_runs = 0
    for run in runs:
        if not isinstance(run.get("rubric_id"), str) or not isinstance(run.get("trajectory_id"), str):
            unroutable_runs += 1
            continue
        runs_by_query[(run.get("rubric_id"), run.get("trajectory_id"))].append(run)
    reports, origins_per_group, used_run_records = [], {}, []
    for group_key, group_rubrics in sorted(groups.items()):
        by_task = defaultdict(list)
        for rubric in group_rubrics:
            by_task[rubric["task_id"]].append(rubric)
        rows_by_task = defaultdict(list)
        origins, selected_runs = set(), []
        for (tid, qid), trajectory in sorted(query_index.items()):
            task_rubrics = by_task.get(tid, [])
            error, predictions, rubric_id = None, {}, None
            if not task_rubrics:
                error = "missing_rubric"
            elif len(task_rubrics) != 1:
                error = "multiple_rubrics_for_task_in_same_repeat"
            else:
                rubric = task_rubrics[0]
                rubric_id = rubric["id"]
                if rubric.get("frozen") is not True or _failure(rubric):
                    error = "failed_or_unfrozen_rubric"
                else:
                    candidates = runs_by_query.get((rubric_id, qid), [])
                    run, error = _pick_run(candidates, run_index)
                    used_run_records.extend(candidates)
                    if run is not None:
                        selected_runs.append(run)
                        origins.add(_origin(run, run_index))
                        predictions, error = _prediction_map(run, rubric, trajectory, mappings)
            for (rtid, rid) in sorted(requirements):
                if rtid != tid:
                    continue
                label = labels[(tid, qid, rid)]
                item_error = error
                if not item_error and (rubric_id, rid) not in inverse:
                    item_error = "unmapped_reference_requirement"
                if not item_error and rid not in predictions:
                    item_error = "missing_criterion_judgment"
                prediction = predictions.get(rid) if not item_error else None
                if not item_error and prediction != label["state"]:
                    item_error = "wrong_state"
                rows_by_task[tid].append({
                    "task_id": tid, "trajectory_id": qid, "reference_id": rid,
                    "reference_state": label["state"], "prediction": prediction,
                    "error": item_error, "rubric_id": rubric_id,
                })
        per_task = [_task_metrics(tid, rows) for tid, rows in sorted(rows_by_task.items())]
        report = {
            "experiment_id": group_key[0], "method": group_key[1], "repeat_id": group_key[2],
            "rubric_ids": sorted(r["id"] for r in group_rubrics),
            "task_macro_f1": _mean([item["macro_f1"] for item in per_task]),
            "task_count": len(per_task), "primary_task_count": sum(item["macro_f1"] is not None for item in per_task),
            "reference_items": sum(item["reference_items"] for item in per_task),
            "primary_items": sum(item["primary_items"] for item in per_task), "per_task": per_task,
            "effective_execution_count": len(origins),
            "fresh_execution_count": sum(run.get("cache_hit") is False and bool(run.get("execution_id") or run.get("provider_response_id")) for run in selected_runs),
            "cache_hit_count": sum(bool(run.get("cache_hit") or run.get("cached_from")) for run in selected_runs),
        }
        for metric in ("four_state_accuracy", "violation_miss", "violation_false_pass", "legal_false_penalty", "satisfied_item_error"):
            report[metric] = _rate(sum(task[metric]["numerator"] for task in per_task),
                                   sum(task[metric]["denominator"] for task in per_task))
            report[metric]["task_mean_rate"] = _mean([task[metric]["rate"] for task in per_task])
        origins_per_group[group_key] = origins
        reports.append(report)
    overlap = []
    group_keys = list(origins_per_group)
    for index, left in enumerate(group_keys):
        for right in group_keys[index + 1:]:
            common = origins_per_group[left] & origins_per_group[right]
            if common:
                overlap.append({"groups": [list(left), list(right)], "shared_execution_count": len(common)})
    total_origins = set().union(*origins_per_group.values()) if origins_per_group else set()
    return {
        "available": True, "reference_digest": hashlib.sha256(_canonical(reference).encode()).hexdigest(),
        "reference_source": "declared_independent_human_reference_not_model_labels",
        "scope": {"task_count": len({tid for tid, _ in requirements}), "query_count": len(query_index),
                  "reference_items": len(labels), "primary_items": sum(item["state"] in PRIMARY_STATES for item in labels.values())},
        "per_group": reports, "excluded": excluded, "errors": [],
        "cache_audit": {"run_records_considered": len(used_run_records),
                        "unroutable_run_records": unroutable_runs,
                        "effective_execution_count": len(total_origins),
                        "shared_executions_between_groups": overlap,
                        "independent_repeats_verified": False,
                        "uncertainty_estimate": None},
        "notes": [
            "Primary macro F1 averages represented satisfied/violated classes within each task, then gives each task equal weight; absent reference classes are not fabricated zeros.",
            "Missing criteria, missing mappings, missing/failed runs and invalid outputs remain in the fixed reference denominator. Unknown/NA predictions are errors for observable reference items.",
            "Malformed, duplicate, unsupported or out-of-mapping judgments invalidate that query output; missing judgments invalidate their corresponding reference cells.",
            "Requirement-level false penalty is not a claim that the whole trajectory is legally or globally correct.",
            "Reference NA/unknown items are assessed by four-state accuracy and excluded only from the declared observable primary F1 denominator.",
            "Reference scope and mappings must be frozen before comparing methods; provenance declarations alone do not prove annotator independence.",
            "Cached reports may be displayed but are not new experimental samples. No pooled-repeat significance or confidence interval is computed here.",
        ],
    }
