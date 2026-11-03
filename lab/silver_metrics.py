"""Agreement with a model reference on a declared subset, never human accuracy.

Pure functions only: no files, database, network, or reuse of human-reference
metrics. Primary labels are always the predeclared repeat 0. Missing candidate
outputs stay in the fixed denominator; missing primary reference labels make
agreement unavailable rather than inventing reference truth.
"""

from collections import Counter, defaultdict


STATES = {"satisfied", "violated", "na", "unknown"}
OBSERVABLE = ("satisfied", "violated")
NOTICE = "Model-reference agreement on the declared requirement/query subset; not human accuracy, full-task accuracy, or verified method efficacy."


def _rate(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}


def _mean(values):
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def _identifier(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_judgment(value, event_ids):
    if not isinstance(value, dict) or not isinstance(value.get("state"), str) or value["state"] not in STATES:
        return False
    evidence = value.get("evidence")
    return (isinstance(evidence, list) and all(isinstance(e, str) and e in event_ids for e in evidence)
            and (value["state"] not in OBSERVABLE or bool(evidence)))


def _unavailable(reason, model=None, details=None):
    return {"available": False, "kind": "model_reference", "model": model,
            "metric_family": "silver_reference_agreement", "human_accuracy": None,
            "primary_repeat": 0, "groups": [], "reason": reason,
            "details": details or [], "notice": NOTICE}


def _reference_index(reference):
    if not isinstance(reference, dict) or reference.get("kind") != "model_reference" or not _identifier(reference.get("model")):
        raise ValueError("An explicitly named model_reference is required.")
    if type(reference.get("primary_repeat")) is not int or reference["primary_repeat"] != 0:
        raise ValueError("Primary reference repeat must be predeclared as integer 0.")
    for field in ("requirements", "query_scope", "labels", "mappings", "expected_groups"):
        if not isinstance(reference.get(field), list) or any(not isinstance(item, dict) for item in reference[field]):
            raise ValueError("Reference field must be an explicit list of objects: " + field)
    requirements, queries, groups = {}, {}, {}
    for item in reference["requirements"]:
        key = (item.get("task_id"), item.get("reference_id"))
        if not all(_identifier(part) for part in key) or key in requirements:
            raise ValueError("Reference requirements need unique task/reference ids.")
        requirements[key] = item
    task_ids = {tid for tid, _ in requirements}
    for item in reference["query_scope"]:
        key = (item.get("task_id"), item.get("trajectory_id"))
        events = item.get("event_ids")
        if (not all(_identifier(part) for part in key) or key in queries or key[0] not in task_ids
                or not isinstance(events, list) or any(not _identifier(e) for e in events) or len(set(events)) != len(events)):
            raise ValueError("Query scope needs unique known task/query ids and explicit event_ids.")
        queries[key] = set(events)
    if not requirements or task_ids != {tid for tid, _ in queries}:
        raise ValueError("Every declared reference task needs a nonempty query scope.")
    for item in reference["expected_groups"]:
        gid = item.get("group_id")
        if (not _identifier(gid) or gid in groups or not _identifier(item.get("method"))
                or type(item.get("repeat_id")) is not int or item["repeat_id"] < 0):
            raise ValueError("Expected groups need unique group_id, method and nonnegative integer repeat_id.")
        groups[gid] = item
    if not groups:
        raise ValueError("Expected groups must be specified before inspecting candidate success.")
    cells = {(tid, qid, rid) for tid, qid in queries for rtid, rid in requirements if tid == rtid}
    labels = defaultdict(list)
    outside = 0
    for item in reference["labels"]:
        key = (item.get("task_id"), item.get("trajectory_id"), item.get("reference_id"))
        repeat = item.get("repeat_id")
        if not all(_identifier(part) for part in key) or type(repeat) is not int or repeat not in (0, 1) or key not in cells:
            outside += 1
            continue
        labels[(repeat, *key)].append(item)
    return requirements, queries, groups, cells, labels, outside


def _repeat_check(cells, labels, primary, queries):
    valid, missing, invalid, matching, distinct_matching, distinct_cells = 0, 0, 0, 0, 0, 0
    primary_ids = {label["execution_id"] for label in primary.values()}
    second_ids = set()
    for key in sorted(cells):
        candidates = labels.get((1, *key), [])
        if not candidates:
            missing += 1
            continue
        if len(candidates) != 1 or not _valid_judgment(candidates[0], queries[key[:2]]) or not _identifier(candidates[0].get("execution_id")):
            invalid += 1
            continue
        label = candidates[0]
        valid += 1
        second_ids.add(label["execution_id"])
        same = label["state"] == primary[key]["state"]
        matching += same
        # A call returning five requirement labels remains one execution. Any
        # reuse of a primary execution id is replay, including cross-cell reuse.
        if label["execution_id"] not in primary_ids:
            distinct_cells += 1
            distinct_matching += same
    return {"planned_cells": len(cells), "valid_repeat1_cells": valid, "missing_repeat1_cells": missing,
            "invalid_repeat1_cells": invalid, "observed_label_match": _rate(matching, valid),
            "coverage_adjusted_label_match": _rate(matching, len(cells)),
            "distinct_execution_cells": distinct_cells,
            "distinct_execution_label_match": _rate(distinct_matching, distinct_cells),
            "distinct_execution_coverage": _rate(distinct_cells, len(cells)),
            "primary_unique_execution_count": len(primary_ids), "repeat1_unique_execution_count": len(second_ids),
            "reused_primary_execution_count": len(primary_ids & second_ids),
            "fully_distinct_repeat_recorded": distinct_cells == len(cells),
            "statistical_independence_verified": False,
            "note": "Missing/invalid repeat1 cells count as unmatched in coverage-adjusted agreement; observed matches can include replay. Distinct execution ids do not prove statistical independence."}


def _prediction(group_id, tid, qid, rid, candidate_index, run_index, mapping_index, queries):
    slots = candidate_index.get((group_id, tid), [])
    if len(slots) != 1:
        return None, "missing_or_ambiguous_candidate_slot", None
    slot = slots[0]
    rubric_id, criterion_ids = slot.get("rubric_id"), slot.get("criterion_ids")
    if not _identifier(rubric_id):
        return None, "missing_rubric", None
    if (not isinstance(criterion_ids, list) or any(not _identifier(c) for c in criterion_ids)
            or len(set(criterion_ids)) != len(criterion_ids)):
        return None, "invalid_candidate_schema", None
    mappings = mapping_index.get((tid, rubric_id, rid), [])
    if len(mappings) != 1:
        return None, "missing_or_ambiguous_mapping", None
    mapping = mappings[0]
    cid = mapping.get("criterion_id")
    if mapping.get("match") != "full" or cid is None:
        return None, "reference_not_fully_mapped", cid
    if not _identifier(cid) or cid not in criterion_ids:
        return None, "invalid_mapping_criterion", None
    # One verdict cannot be silently assigned to several distinct atomic
    # requirements without a predeclared aggregation protocol.
    full_refs = {key[2] for key, items in mapping_index.items() if key[:2] == (tid, rubric_id)
                 for item in items if item.get("match") == "full" and item.get("criterion_id") == cid}
    if len(full_refs) != 1:
        return None, "ambiguous_full_mapping", cid
    outputs = run_index.get((group_id, tid, rubric_id, qid), [])
    if len(outputs) != 1:
        return None, "missing_or_ambiguous_run", cid
    output = outputs[0]
    if output.get("status") != "complete":
        return None, "failed_run", cid
    judgments = output.get("judgments")
    if not isinstance(judgments, list) or any(not isinstance(j, dict) for j in judgments):
        return None, "invalid_judgments_schema", cid
    matched = [j for j in judgments if j.get("criterion_id") == cid]
    if len(matched) != 1:
        return None, "missing_or_duplicate_criterion_judgment", cid
    if not _valid_judgment(matched[0], queries[(tid, qid)]):
        return None, "invalid_judgment", cid
    return matched[0]["state"], None, cid


def _task_summary(tid, rows):
    observable = [row for row in rows if row["reference_state"] in OBSERVABLE]
    classes = {}
    for state in OBSERVABLE:
        tp = sum(row["reference_state"] == state and row["prediction"] == state for row in observable)
        fp = sum(row["reference_state"] != state and row["prediction"] == state for row in observable)
        fn = sum(row["reference_state"] == state and row["prediction"] != state for row in observable)
        classes[state] = {"tp": tp, "fp": fp, "fn": fn, "support": tp + fn,
                          "f1": 2 * tp / (2 * tp + fp + fn) if tp + fn else None}
    correct = sum(row["prediction"] == row["reference_state"] for row in rows)
    return {"task_id": tid, "four_state_agreement": _rate(correct, len(rows)),
            "observable_macro_f1": _mean([item["f1"] for item in classes.values()]),
            "observable_support": len(observable), "per_class": classes,
            "errors": dict(Counter(row["error"] for row in rows if row["error"])), "rows": rows}


def evaluate_silver(reference, candidates, runs):
    """Task-equal agreement on the fixed silver scope, retaining all failures."""
    model = reference.get("model") if isinstance(reference, dict) else None
    try:
        requirements, queries, expected, cells, labels, outside = _reference_index(reference)
        if not all(isinstance(items, list) and all(isinstance(item, dict) for item in items) for items in (candidates, runs)):
            raise ValueError("Candidates and runs must be lists of objects.")
        primary, invalid_primary = {}, []
        for key in sorted(cells):
            entries = labels.get((0, *key), [])
            if len(entries) != 1 or not _valid_judgment(entries[0], queries[key[:2]]) or not _identifier(entries[0].get("execution_id")):
                invalid_primary.append(list(key))
            else:
                primary[key] = entries[0]
        if invalid_primary:
            return _unavailable("primary_repeat0_incomplete_or_invalid", model, invalid_primary)
        candidate_index, run_index, mapping_index = defaultdict(list), defaultdict(list), defaultdict(list)
        for item in candidates:
            key = (item.get("group_id"), item.get("task_id"))
            if all(_identifier(part) for part in key):
                candidate_index[key].append(item)
        for item in runs:
            key = tuple(item.get(k) for k in ("group_id", "task_id", "rubric_id", "trajectory_id"))
            if all(_identifier(part) for part in key):
                run_index[key].append(item)
        for item in reference["mappings"]:
            key = tuple(item.get(k) for k in ("task_id", "rubric_id", "reference_id"))
            if all(_identifier(part) for part in key) and (key[0], key[2]) in requirements:
                mapping_index[key].append(item)
        reports = []
        for gid, group in expected.items():
            task_rows = defaultdict(list)
            for tid, qid, rid in sorted(cells):
                prediction, error, cid = _prediction(gid, tid, qid, rid, candidate_index, run_index, mapping_index, queries)
                truth = primary[(tid, qid, rid)]["state"]
                task_rows[tid].append({"task_id": tid, "trajectory_id": qid, "reference_id": rid,
                                       "criterion_id": cid, "reference_state": truth, "prediction": prediction,
                                       "error": error or ("state_disagreement" if prediction != truth else None)})
            per_task = [_task_summary(tid, rows) for tid, rows in sorted(task_rows.items())]
            reports.append({"group_id": gid, "method": group["method"], "repeat_id": group["repeat_id"],
                            "reference_kind": "model_reference", "fixed_denominator": len(cells),
                            "task_macro_four_state_agreement": _mean([task["four_state_agreement"]["rate"] for task in per_task]),
                            "task_macro_observable_f1": _mean([task["observable_macro_f1"] for task in per_task]),
                            "pooled_four_state_agreement": _rate(sum(task["four_state_agreement"]["numerator"] for task in per_task), len(cells)),
                            "per_task": per_task})
        return {"available": True, "kind": "model_reference", "model": model,
                "metric_family": "silver_reference_agreement", "human_accuracy": None, "primary_repeat": 0,
                "scope": {"task_count": len({tid for tid, _ in requirements}), "requirement_count": len(requirements),
                          "query_count": len(queries), "fixed_denominator": len(cells),
                          "ignored_out_of_scope_reference_labels": outside},
                "groups": reports, "repeat_check": _repeat_check(cells, labels, primary, queries),
                "notice": NOTICE,
                "notes": ["Only full, unambiguous mappings earn credit; missing slots, mappings, criteria and failed outputs stay in the denominator.",
                          "Additional rubric criteria outside the declared reference subset are not evaluated and do not establish full-task coverage.",
                          "Observable F1 averages represented satisfied/violated classes within each task, then tasks equally; reference NA/unknown remain in four-state agreement.",
                          "Model reference labels and mappings can be wrong. This computation does not turn them into independent human truth."]}
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return _unavailable("invalid_silver_input", model, [str(exc)])
