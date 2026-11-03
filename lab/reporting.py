"""Read-only experiment progress. Never calls a model or reads hidden audit data."""

import hashlib
import json
import math
from pathlib import Path
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


QUERY_STATES = ("completed", "failed", "blocked", "running", "pending", "unknown")


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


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
            expected_experiment = plan.get("experiment_id", directory_id)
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
            "reference_status": "independent_human_reference_not_verified_on_this_page",
            "reference_note": "独立人工参考与映射尚未在本页核验；正式效果未验证，不计算准确率或 F1。",
            "rows": rows, "counts": totals, "cost_report": _cost_view(manifest.get("cost_report")),
            "note": "每项完成数表示已保存评分记录，不表示评分正确。不同协议、修订和重复分别展示，不合并研究结论。"}


def experiment_progress(root, database=None, experiment_id=None):
    root = Path(root)
    notices = []
    objects, ledger = _database_snapshot(Path(database) if database else root / "var/lab.sqlite3", notices)
    tasks, inventory, fixture_ids = _public_inventory(root, objects, notices)
    experiments_root = (root / "experiments").resolve()
    experiments = []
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
            except (ValueError, TypeError, KeyError, AttributeError, OSError):
                notices.append("实验 " + path.parent.name + " 的清单暂不可读；未合并或补造其进度。")
    experiments.sort(key=lambda e: (str(e.get("started_at") or e["updated_at"]), e["experiment_id"]), reverse=True)
    if experiment_id and not any(item["experiment_id"] == experiment_id for item in experiments):
        raise ValueError("未找到指定实验；请刷新实验列表。")
    selected = next((item for item in experiments if item["experiment_id"] == experiment_id), experiments[0] if experiments else None)
    summaries = [{key: item[key] for key in ("experiment_id", "started_at", "updated_at", "status", "split", "protocol_version",
                                             "protocol_hash", "model", "task_ids", "methods", "exploratory", "repeat_id")}
                 for item in experiments]
    return {"read_only": True, "generated_at": datetime.now(timezone.utc).isoformat(), "inventory": inventory,
            "project_ledger": ledger, "experiments": summaries, "selected": selected,
            "selected_experiment_id": selected["experiment_id"] if selected else None,
            "notices": list(dict.fromkeys(notices)),
            "research_metrics_available": False,
            "note": "只读汇总可见数据、清单与已保存产物；不读取隐藏审计真值，不发起模型调用。"}
