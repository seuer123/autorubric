"""Read-only experiment progress. Never calls a model or reads hidden audit data."""

import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


QUERY_STATES = ("completed", "failed", "blocked", "running", "pending", "unknown")


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _sealed(value, field):
    return isinstance(value, dict) and value.get(field) == _digest({k: v for k, v in value.items() if k != field})


def _silver_stage_progress(packet, plan):
    """Count existing planned records; never substitute an operator's counts.

    Stopped status requires the same plan and exact file hashes. Record
    structure/range checks are progress checks, not a second model judgment.
    """
    names, entries = set(), []
    refs = {"H" + str(i + 1) for i in range(plan["requirements_per_task"])}
    for task in plan["tasks"]:
        alias = task.get("alias", "")
        if not re.fullmatch(r"T\d{3}", alias):
            return {"available": False, "message": "阶段记录缺少合法的计划别名，数量未核验。"}
        entries.append((f"requirements/{alias}.json", "requirements", 0, task, None))
        for query in task["queries"]:
            if not re.fullmatch(r"Q\d{3}", query.get("alias", "")):
                return {"available": False, "message": "阶段记录缺少合法的计划别名，数量未核验。"}
            for repeat in (0, 1):
                entries.append((f"labels/{alias}-{query['alias']}-r{repeat}.json", "labels", repeat, task, query))
    names = {item[0] for item in entries}
    if len(names) != len(entries):
        return {"available": False, "message": "阶段计划含重复记录位置，数量未核验。"}
    raw, records = {}, {}
    for name in names:
        path = packet / name
        if path.exists() and path.resolve().parent == packet.resolve() / Path(name).parent:
            try:
                raw[name] = path.read_bytes()
                records[name] = json.loads(raw[name])
            except (ValueError, OSError):
                records[name] = None
        elif path.exists():
            records[name] = None
    stop, stop_state = None, "not_recorded"
    stop_path = packet / "execution_status.json"
    if stop_path.exists():
        stop_state = "invalid"
        try:
            value = _read_json(stop_path) if stop_path.resolve().parent == packet.resolve() else {}
            hashes = value.get("stage_file_sha256", {})
            if (value.get("kind") == "model_reference_execution_status" and value.get("status") == "stopped_service_errors"
                    and value.get("plan_digest") == plan["plan_digest"]
                    and value.get("main_freeze_digest") == plan.get("main_freeze_digest")
                    and value.get("model") == plan.get("model") and isinstance(hashes, dict)
                    and set(hashes) == set(raw) and set(hashes) <= names
                    and all(hashlib.sha256(raw[name]).hexdigest() == expected for name, expected in hashes.items())):
                stop, stop_state = value, "verified"
        except (ValueError, TypeError, AttributeError, OSError):
            pass
    frozen = None
    freeze_path = packet / "requirements_frozen.json"
    try:
        if freeze_path.exists() and freeze_path.resolve().parent == packet.resolve():
            value = _read_json(freeze_path)
            if _sealed(value, "requirements_digest") and value.get("plan_digest") == plan["plan_digest"]:
                frozen = value
    except (ValueError, TypeError, OSError):
        pass
    def counts():
        return dict(planned=0, complete=0, failed=0, interrupted=0, started=0, missing=0, invalid=0)
    requirements, labels, repeats = counts(), counts(), {0: counts(), 1: counts()}
    origins = {"requirements": {}, "labels": {}}
    http500 = 0
    for name, kind, repeat, task, query in entries:
        record = records.get(name)
        targets = [requirements] if kind == "requirements" else [labels, repeats[repeat]]
        state = "missing" if name not in records else "invalid"
        phase = "silver_requirements" if kind == "requirements" else "silver_label"
        valid = (isinstance(record, dict) and record.get("kind") == "model_reference"
                 and record.get("model") == plan.get("model") and record.get("phase") == phase
                 and type(record.get("repeat_id")) is int and record["repeat_id"] == repeat
                 and isinstance(record.get("input_digest"), str) and re.fullmatch(r"[a-f0-9]{64}", record["input_digest"]))
        if valid:
            state = {"complete": "complete", "failed": "failed", "interrupted_unresolved": "interrupted", "started": "started"}.get(record.get("status"), "invalid")
            if state == "complete":
                answer = record.get("answer")
                valid_answer = (isinstance(answer, list) and len(answer) == len(refs)
                                and all(isinstance(item, dict) for item in answer)
                                and {item.get("reference_id") for item in answer} == refs)
                if valid_answer and kind == "requirements":
                    valid_answer = all(item.get("source_id") in task.get("source_catalog", {})
                                       and all(isinstance(item.get(k), str) and item[k].strip() for k in ("text", "condition", "evidence_needed")) for item in answer)
                    if frozen:
                        slot = frozen.get("tasks", {}).get(task["task_id"], {})
                        valid_answer = valid_answer and slot.get("requirements") == answer and slot.get("input_digest") == record["input_digest"]
                elif valid_answer:
                    event_ids = query.get("event_id_map", {})
                    valid_answer = bool(frozen and task["task_id"] in frozen.get("tasks", {})) and all(
                        item.get("state") in {"satisfied", "violated", "na", "unknown"}
                        and isinstance(item.get("reason"), str) and bool(item["reason"].strip())
                        and isinstance(item.get("evidence"), list)
                        and all(isinstance(e, str) and e in event_ids for e in item["evidence"])
                        and (item["state"] not in {"satisfied", "violated"} or bool(item["evidence"])) for item in answer)
                if not valid_answer:
                    state = "invalid"
            attempts = record.get("previous_attempts", []) + [record] if isinstance(record.get("previous_attempts", []), list) else [record]
            for attempt in attempts:
                if not isinstance(attempt, dict) or attempt.get("input_digest") != record["input_digest"]:
                    continue
                if kind == "labels" and "HTTP 500" in str(attempt.get("error", {}).get("message", "")):
                    http500 += 1
                for call in attempt.get("ledger_calls", []):
                    if isinstance(call, dict) and isinstance(call.get("id"), str) and call.get("phase") == phase and call.get("model") == plan.get("model"):
                        origins[kind][call["id"]] = call.get("status")
                cost = attempt.get("cost", {})
                origin = cost.get("cached_from") or cost.get("call_id") if isinstance(cost, dict) else None
                if isinstance(origin, str):
                    origins[kind].setdefault(origin, "complete")
        for target in targets:
            target["planned"] += 1
            target[state] += 1
    for kind, target in (("requirements", requirements), ("labels", labels)):
        target.update(known_unique_calls=len(origins[kind]), known_failed_calls=sum(s == "failed" for s in origins[kind].values()))
    for value in repeats.values():
        value.update(planned_cells=value["planned"] * len(refs), complete_cells=value["complete"] * len(refs),
                     unavailable_cells=(value["planned"] - value["complete"]) * len(refs))
    mapping_dir = packet / "mappings"
    mapping_recorded = mapping_dir.exists() and mapping_dir.resolve().parent == packet.resolve() and any(mapping_dir.glob("*.json"))
    mapping_state = "records_present" if mapping_recorded else "scope_registered" if (packet / "candidates_frozen.json").exists() else "not_started"
    if stop and labels["failed"] + requirements["failed"] == 0:
        stop_state = "invalid"
    return {"available": True, "requirements": requirements, "labels": labels, "primary": repeats[0], "repeat1": repeats[1],
            "stop_record_status": stop_state, "stopped_service_errors": stop_state == "verified", "http500_attempts": http500,
            "mapping_status": mapping_state, "operator_counts_used": False,
            "note": "只统计计划内记录并检查结构、引用范围；停止标记另核对阶段文件摘要。缺失或非法主标签不补零、不替换为 repeat 1；未计算方法指标。"}


def _silver_reference(root, manifest):
    """Display saved reference reports only after exact experiment binding.

    A test freeze may identify an unfinished reference packet. A completed
    report additionally needs frozen candidate group ids; task overlap alone
    never binds a development report to a later experiment.
    """
    main = manifest["plan"]
    eid = main.get("group_experiment_id") or main.get("experiment_id")
    expected = {f"{eid}:{method}:r{main.get('repeat_id', 0)}" for method in main.get("methods", [])}
    base = (root / "var/model_reference").resolve()
    matches = []
    default = {"available": False, "status": "not_registered", "kind": "model_reference", "human_accuracy": None,
               "message": "尚无与本实验严格绑定的强模型银标准报告；不使用其他开发版本的结果。"}
    if not base.exists():
        return default
    for plan_path in sorted(base.glob("*/plan.json")):
        if plan_path.resolve().parent.parent != base:
            continue
        packet = plan_path.parent
        view = None
        try:
            plan = _read_json(plan_path)
            if (not _sealed(plan, "plan_digest") or plan.get("split") != main.get("split")
                    or plan.get("kind") != "model_reference_plan" or plan.get("primary_repeat") != 0
                    or not isinstance(plan.get("requirements_per_task"), int) or plan["requirements_per_task"] < 1):
                continue
            plan_tasks = plan.get("tasks", [])
            if {t["task_id"] for t in plan_tasks} != set(main.get("task_ids", [])):
                continue
            if any(not t.get("source_digest") or t.get("source_digest") != main.get("source_digests", {}).get(t["task_id"])
                   or not {q["trajectory_id"] for q in t["queries"]} <= set(main.get("query_ids", {}).get(t["task_id"], []))
                   for t in plan_tasks):
                continue
            freeze_bound = (bool(main.get("freeze_digest")) and plan.get("main_freeze_digest") == main["freeze_digest"])
            if main.get("split") == "test" and not freeze_bound:
                continue
            scope = None
            scope_path = packet / "candidates_frozen.json"
            if scope_path.exists() and scope_path.resolve().parent == packet.resolve():
                scope = _read_json(scope_path)
            group_bound = (scope is not None and _sealed(scope, "scope_digest")
                           and scope.get("plan_digest") == plan["plan_digest"]
                           and expected <= {g["group_id"] for g in scope.get("expected_groups", [])})
            if not group_bound and not (freeze_bound and scope is None):
                continue
            view = {"available": False, "status": "pending", "kind": "model_reference", "human_accuracy": None,
                    "packet_id": packet.name, "model": plan.get("model"), "primary_repeat": plan.get("primary_repeat"),
                    "plan_digest": plan["plan_digest"], "main_freeze_digest": plan.get("main_freeze_digest"),
                    "binding": "frozen_candidate_groups" if group_bound else "main_freeze_pending_candidates",
                    "scope": {"task_count": len(plan_tasks), "requirement_count": len(plan_tasks) * plan.get("requirements_per_task", 0),
                              "query_count": sum(len(t["queries"]) for t in plan_tasks),
                              "fixed_denominator": sum(len(t["queries"]) for t in plan_tasks) * plan.get("requirements_per_task", 0)},
                    "message": "银标准流程已登记，报告待完成；缺失结果不显示为 0。"}
            report_path, reference_path = packet / "report.json", packet / "reference_for_metrics.json"
            if not report_path.exists():
                stages = _silver_stage_progress(packet, plan)
                view["stage_progress"] = stages
                if stages.get("stopped_service_errors"):
                    service = "强模型服务返回 HTTP 500" if stages.get("http500_attempts") else "强模型服务失败"
                    incomplete = "主参考不完整，" if stages["primary"]["unavailable_cells"] else ""
                    mapping = "；映射未启动。" if stages["mapping_status"] == "not_started" else "。"
                    view.update(status="stopped_service_errors", message=service + "，本轮已停止调用。" + incomplete + "完整比较不可用" + mapping)
                elif stages.get("stop_record_status") == "invalid":
                    view.update(status="records_unverified", message="停止记录与计划或阶段文件不一致，执行状态待核验；完整比较不可用。")
                elif stages.get("labels", {}).get("failed") or stages.get("requirements", {}).get("failed"):
                    view.update(status="stage_failures", message="已记录参考调用失败；无可用完整比较报告。本页不推断后台仍在运行。")
            if report_path.exists() and group_bound:
                if (report_path.resolve().parent != packet.resolve() or not reference_path.exists()
                        or reference_path.resolve().parent != packet.resolve()):
                    raise ValueError("Unbound reference report")
                report, reference = _read_json(report_path), _read_json(reference_path)
                if (reference.get("plan_digest") != plan["plan_digest"] or reference.get("kind") != "model_reference"
                        or reference.get("model") != plan.get("model") or reference.get("primary_repeat") != 0
                        or report.get("kind") != "model_reference" or report.get("model") != plan.get("model")
                        or report.get("primary_repeat") != 0 or report.get("human_accuracy") is not None
                        or reference.get("expected_groups") != scope.get("expected_groups")):
                    raise ValueError("Reference report identity mismatch")
                groups = [g for g in report.get("groups", []) if g.get("group_id") in expected]
                if report.get("available") and (len(groups) != len(expected) or {g["group_id"] for g in groups} != expected):
                    raise ValueError("Reference report omitted a frozen group")
                if report.get("available") and (any(report.get("scope", {}).get(k) != v for k, v in view["scope"].items())
                        or any(g.get("fixed_denominator") != view["scope"]["fixed_denominator"]
                               or g.get("group_id") != f"{eid}:{g.get('method')}:r{g.get('repeat_id')}" for g in groups)):
                    raise ValueError("Reference report denominator or method scope mismatch")
                summaries = []
                for group in groups:
                    errors = {}
                    for task in group.get("per_task", []):
                        for key, count in task.get("errors", {}).items():
                            errors[key] = errors.get(key, 0) + count
                    summaries.append({key: group.get(key) for key in ("group_id", "method", "repeat_id", "fixed_denominator",
                                      "task_macro_four_state_agreement", "task_macro_observable_f1", "pooled_four_state_agreement")}
                                     | {"error_counts": errors})
                view.update(available=report.get("available") is True, status="complete" if report.get("available") else "unavailable",
                            message="以下为保存的强模型参考一致性，不是人工准确率或方法有效性结论。" if report.get("available") else "已保存报告，但参考标签不完整或非法；一致性暂不可用。",
                            groups=summaries, repeat_check=report.get("repeat_check"), reference_costs=report.get("reference_costs"),
                            report_reason=report.get("reason"), report_updated_at=datetime.fromtimestamp(report_path.stat().st_mtime, timezone.utc).isoformat(),
                            raw_report={**report, "groups": groups})
                if report.get("scope"):
                    view["scope"] = report["scope"]
            matches.append(view)
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            # An unreadable packet is never used as a fallback for another
            # revision. An already-bound packet can explain its missing view.
            if view is not None:
                matches.append({**view, "available": False, "status": "binding_invalid",
                                "message": "银标准文件的实验绑定未通过检查，暂不展示指标。"})
    if len(matches) > 1:
        return {**default, "status": "ambiguous", "packet_ids": [v["packet_id"] for v in matches],
                "message": "存在多个绑定本实验的银标准版本；未选择或合并其中的结果。"}
    return matches[0] if matches else default


def _database_snapshot(path, notices):
    result = {"task": {}, "rubric": {}, "run": {}}
    ledger = {"available": False, "amount_usd": None, "call_count": None, "statuses": {}}
    if not path.exists():
        notices.append("尚无本地数据库；账本与产物统计未提供。")
        return result, ledger
    try:
        # URI mode=ro forbids creating or changing the database. The reporting
        # module deliberately does not instantiate Store or Lab.
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as connection:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("BEGIN")
            for kind, identifier, payload in connection.execute(
                    "SELECT kind,id,payload FROM objects WHERE kind IN ('task','rubric','run')"):
                try:
                    value = json.loads(payload)
                    if isinstance(value, dict):
                        result[kind][identifier] = value
                except (ValueError, TypeError):
                    notices.append("部分已保存产物无法解析，相关统计将标记缺失。")
            rows = list(connection.execute("SELECT status,COUNT(*),SUM(amount) FROM calls GROUP BY status"))
            ledger = {"available": True, "amount_usd": sum(row[2] or 0 for row in rows),
                      "call_count": sum(row[1] for row in rows),
                      "statuses": {row[0]: row[1] for row in rows},
                      "scope": "whole_project_ledger_including_other_experiments",
                      "note": "全库账本估算，含失败或保守预留；不是某个方法的独立运行成本或供应商账单。"}
    except (sqlite3.Error, OSError):
        notices.append("数据库暂时不可读；未用零值替代缺失账本。")
    return result, ledger


def _public_inventory(root, objects, notices):
    data_root = (root / "data").resolve()
    tasks, fixture_ids = {}, set()
    if data_root.exists():
        # Non-recursive and exact-parent check: data/audit and symlink escapes
        # are never opened, including when a nested audit file is named *.json.
        for path in sorted(data_root.glob("*.json")):
            if path.resolve().parent != data_root:
                continue
            try:
                dataset = _read_json(path)
                if not isinstance(dataset, dict) or dataset.get("schema_version") != 1:
                    continue
                for task in dataset.get("tasks", []):
                    if isinstance(task, dict) and isinstance(task.get("id"), str):
                        kind = task.get("provenance", dataset.get("provenance", {})).get("kind")
                        if kind == "public":
                            tasks[task["id"]] = task
                        elif kind == "fixture":
                            fixture_ids.add(task["id"])
            except (ValueError, TypeError, AttributeError, OSError):
                notices.append("部分可见数据文件无法解析，公开数据规模可能不完整。")
    for tid, task in objects["task"].items():
        if task.get("provenance", {}).get("kind") == "public":
            tasks[tid] = task
        elif task.get("provenance", {}).get("kind") == "fixture":
            fixture_ids.add(tid)
    splits, models = {}, set()
    support = query = total = 0
    for task in tasks.values():
        splits[task.get("split", "unknown")] = splits.get(task.get("split", "unknown"), 0) + 1
        for trajectory in task.get("trajectories", []):
            total += 1
            support += trajectory.get("role") == "support"
            query += trajectory.get("role") == "query"
            if trajectory.get("model"):
                models.add(str(trajectory["model"]))
    inventory = {"public_task_count": len(tasks), "trajectory_count": total, "support_count": support,
                 "query_count": query, "model_count": len(models), "models": sorted(models), "splits": splits,
                 "fixture_excluded": True, "source": "visible_public_datasets_and_saved_public_task_overrides"}
    return tasks, inventory, fixture_ids


def _protocol_hash(plan):
    fields = ("protocol_version", "code_files", "freeze_digest", "model", "selection_config", "selection_config_status",
              "methods", "budget_ratio", "budget_scope", "seed", "repeat_id", "split", "source_digests", "query_ids",
              "exploratory", "attempt_policy")
    value = {key: plan.get(key) for key in fields}
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _saved_selection(rubric):
    selection = rubric.get("selection") if rubric else None
    if not isinstance(selection, dict):
        return {"selected_count": None, "candidate_contrast_groups": None, "candidate_alternative_groups": None,
                "selected_relation_groups": None}
    ids = selection.get("selected_ids")
    coverage = selection.get("coverage", {})
    coverage = coverage if isinstance(coverage, dict) else {}
    def total(kind):
        item = coverage.get(kind, {})
        return _number(item.get("total")) if isinstance(item, dict) else None
    relations = selection.get("relations")
    return {"selected_count": len(ids) if isinstance(ids, list) else None,
            "candidate_contrast_groups": total("contrast"), "candidate_alternative_groups": total("alternative"),
            "selected_relation_groups": len(relations) if isinstance(relations, list) else None}


def _cost_view(report):
    if not isinstance(report, dict):
        return {"available": False, "incremental_payment_estimate_usd": None, "methods": [],
                "note": "该实验尚无保存的成本汇总；未将缺失费用显示为零。"}
    incremental = report.get("incremental_payment_estimate", {})
    methods = []
    for row in report.get("per_task_method", []):
        original = row.get("original_execution_cost", {})
        paid = row.get("incremental_payment_estimate", {})
        methods.append({"task_id": row.get("task_id"), "method": row.get("method"),
                        "incremental_payment_estimate_usd": _number(paid.get("complete_amount_usd")),
                        "original_execution_cost_usd": _number(original.get("complete_amount_usd")),
                        "known_original_cost_usd": _number(original.get("known_ledger_amount_usd")),
                        "shared_preprocessing_cost_usd": _number(row.get("shared_preprocessing_cost_usd")),
                        "standalone_with_preprocessing_usd": _number(row.get("standalone_with_full_shared_preprocessing_usd"))})
    return {"available": True, "incremental_payment_estimate_usd": _number(incremental.get("complete_amount_usd")),
            "known_incremental_payment_usd": _number(incremental.get("known_ledger_amount_usd")), "methods": methods,
            "note": "只展示该实验保存的成本汇总。缓存原始费用、当前新增付款和共享预处理分别列出；缺失不视为免费。"}


def _experiment_view(manifest, directory_id, updated_at, tasks, objects, fixture_ids):
    plan = manifest.get("plan", {})
    task_scope = plan.get("task_ids", [])
    methods = plan.get("methods", [])
    if not isinstance(task_scope, list) or not isinstance(methods, list):
        raise ValueError("Invalid plan scope")
    task_scope = [tid for tid in task_scope if tid not in fixture_ids]
    rows, totals = [], {state: 0 for state in QUERY_STATES}
    missing_denominators = 0
    for tid in task_scope:
        task_result = manifest.get("tasks", {}).get(tid, {})
        raw_task = tasks.get(tid, {})
        if raw_task.get("provenance", {}).get("kind") == "fixture":
            continue
        scope = plan.get("query_ids", {}).get(tid)
        source = "frozen_plan"
        if not isinstance(scope, list):
            scope, source = task_result.get("query_ids"), "legacy_task_snapshot"
        denominator = len(scope) if isinstance(scope, list) and all(isinstance(q, str) for q in scope) and len(set(scope)) == len(scope) else None
        for method in methods:
            group = task_result.get("methods", {}).get(method, {})
            pre_status = task_result.get("preprocessing", {}).get("status")
            generation_status = group.get("generation", {}).get("status")
            rubric = objects["rubric"].get(group.get("rubric_id"))
            expected_experiment = plan.get("group_experiment_id") or plan.get("experiment_id", directory_id)
            if rubric and (rubric.get("task_id") != tid or rubric.get("mode") == "fixture" or rubric.get("simulated") is True
                           or rubric.get("experiment_id") not in (None, expected_experiment)
                           or rubric.get("method") not in (None, method)):
                rubric = None
            counts = {state: 0 for state in QUERY_STATES}
            recorded = group.get("runs", {})
            evaluations = group.get("evaluations", {})
            for qid in scope if denominator is not None else []:
                run_id = recorded.get(qid)
                run = objects["run"].get(run_id)
                stage = evaluations.get(qid, {})
                if run_id:
                    valid = (run and run.get("task_id") == tid and run.get("trajectory_id") == qid
                             and run.get("rubric_id") == group.get("rubric_id")
                             and run.get("experiment_id") in (None, expected_experiment)
                             and run.get("method") in (None, method)
                             and run.get("mode") != "fixture" and run.get("simulated") is not True
                             and isinstance(run.get("judgments"), list) and bool(run["judgments"]))
                    state = "completed" if valid else "unknown"
                elif stage.get("status") in ("failed", "interrupted_unresolved"):
                    state = "failed"
                elif group.get("status") in ("blocked_preprocessing", "failed_generation") or pre_status in ("failed", "interrupted_unresolved") or generation_status in ("failed", "interrupted_unresolved"):
                    state = "blocked"
                elif stage.get("status") == "started":
                    state = "running"
                elif any(f.get("query_id") == qid for f in group.get("failures", []) if isinstance(f, dict)):
                    state = "failed"
                else:
                    state = "pending"
                counts[state] += 1
            for state, value in counts.items():
                totals[state] += value
            if denominator is None:
                missing_denominators += 1
            if denominator is not None and counts["completed"] == denominator and denominator > 0:
                status = "complete"
            elif counts["blocked"]:
                status = "blocked"
            elif counts["failed"]:
                status = "has_failures"
            elif counts["unknown"]:
                status = "record_missing"
            elif counts["running"] or generation_status == "started" or pre_status == "started":
                status = "running"
            else:
                status = "pending"
            rows.append({"task_id": tid, "task_title": raw_task.get("title", tid), "method": method,
                         "denominator": denominator, "scope_source": source, "counts": counts, "status": status,
                         "rubric_id": rubric.get("id") if rubric else None,
                         "support_count": sum(tr.get("role") == "support" for tr in raw_task.get("trajectories", [])) if raw_task else None,
                         **_saved_selection(rubric)})
    known_planned = sum(row["denominator"] for row in rows if row["denominator"] is not None)
    totals.update(planned=None if missing_denominators else known_planned, known_planned=known_planned,
                  rows_with_missing_denominator=missing_denominators)
    return {"experiment_id": directory_id, "declared_experiment_id": plan.get("experiment_id"),
            "started_at": manifest.get("started_at"), "finished_at": manifest.get("finished_at"), "updated_at": updated_at,
            "status": manifest.get("status", "unknown"), "split": plan.get("split", "unknown"),
            "protocol_version": plan.get("protocol_version", "unrecorded"), "protocol_hash": _protocol_hash(plan),
            "freeze_digest": plan.get("freeze_digest"), "model": plan.get("model"),
            "methods": methods, "task_ids": task_scope, "repeat_id": plan.get("repeat_id"),
            "budget_ratio": plan.get("budget_ratio"), "budget_scope": plan.get("budget_scope"),
            "selection_config_status": plan.get("selection_config_status", "unrecorded"),
            "exploratory": bool(plan.get("exploratory")), "formal_effectiveness_verified": False,
            "parent_experiment_id": plan.get("group_experiment_id"),
            "parallel_protocol": manifest.get("parallel_protocol"),
            "reference_status": "model_reference_report_only_not_human_accuracy",
            "reference_note": "参考采用强模型银标准，非人工真值；一致性只适用于已登记子集，不能等同于准确率或方法有效性。",
            "rows": rows, "counts": totals, "cost_report": _cost_view(manifest.get("cost_report")),
            "note": "每项完成数表示已保存评分记录，不表示评分正确。不同协议、修订和重复分别展示，不合并研究结论。"}


def experiment_progress(root, database=None, experiment_id=None):
    root = Path(root)
    notices = []
    objects, ledger = _database_snapshot(Path(database) if database else root / "var/lab.sqlite3", notices)
    tasks, inventory, fixture_ids = _public_inventory(root, objects, notices)
    experiments_root = (root / "experiments").resolve()
    experiments = []
    manifests = {}
    if experiments_root.exists():
        for path in experiments_root.glob("*/manifest.json"):
            if path.resolve().parent.parent != experiments_root:
                continue
            try:
                manifest = _read_json(path)
                if not isinstance(manifest, dict) or not isinstance(manifest.get("plan"), dict):
                    raise ValueError("Malformed manifest")
                updated = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
                view = _experiment_view(manifest, path.parent.name, updated, tasks, objects, fixture_ids)
                if view["task_ids"]:
                    experiments.append(view)
                    manifests[view["experiment_id"]] = manifest
            except (ValueError, TypeError, KeyError, AttributeError, OSError):
                notices.append("实验 " + path.parent.name + " 的清单暂不可读；未合并或补造其进度。")
    master_ids = {e["experiment_id"] for e in experiments if not e.get("parent_experiment_id")}
    hidden_children = {}
    for experiment in experiments:
        parent = experiment.get("parent_experiment_id")
        if parent in master_ids:
            hidden_children.setdefault(parent, []).append(experiment["experiment_id"])
    experiments = [e for e in experiments if e.get("parent_experiment_id") not in master_ids]
    for experiment in experiments:
        experiment["hidden_child_experiment_ids"] = sorted(hidden_children.get(experiment["experiment_id"], []))
        if experiment.get("parallel_protocol"):
            experiment["progress_update_note"] = "显示主清单快照。并发子任务结束后协调器才同步该任务进展；任务执行期间刷新仍可能看到待运行。子清单已隐藏，未与主清单重复计数。"
        elif experiment.get("parent_experiment_id"):
            experiment["progress_update_note"] = "主清单暂不可读，暂展示此子任务记录；产物按主实验编号核对，不跨子任务汇总。"
    experiments.sort(key=lambda e: (str(e.get("started_at") or e["updated_at"]), e["experiment_id"]), reverse=True)
    if experiment_id and not any(item["experiment_id"] == experiment_id for item in experiments):
        raise ValueError("未找到指定实验；请刷新实验列表。")
    selected = next((item for item in experiments if item["experiment_id"] == experiment_id), experiments[0] if experiments else None)
    if selected:
        selected["silver_reference"] = _silver_reference(root, manifests[selected["experiment_id"]])
    summaries = [{key: item[key] for key in ("experiment_id", "started_at", "updated_at", "status", "split", "protocol_version",
                                             "protocol_hash", "model", "task_ids", "methods", "exploratory", "repeat_id")}
                 for item in experiments]
    return {"read_only": True, "generated_at": datetime.now(timezone.utc).isoformat(), "inventory": inventory,
            "project_ledger": ledger, "experiments": summaries, "selected": selected,
            "selected_experiment_id": selected["experiment_id"] if selected else None,
            "notices": list(dict.fromkeys(notices)),
            "research_metrics_available": False,
            "note": "只读汇总可见数据、清单与已保存产物；不读取隐藏审计真值，不发起模型调用。"}
