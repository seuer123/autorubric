#!/usr/bin/env python3
"""Prospective protocol validation and resumable, cost-audited pilot execution."""
import argparse
import copy
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import load_local_env
from lab.service import Lab, digest, timestamp
from lab.engine import selection_material, estimate_tokens, freeze_selection_config

METHODS = {"rules", "random", "coverage", "combined", "relations", "prompt",
           "relations_no_contrast", "relations_no_alternative", "relations_single"}
DEFAULT_METHODS = ["rules", "random", "coverage", "combined", "relations"]
CODE_FILES = ["lab/engine.py", "lab/service.py", "lab/model.py", "lab/schemas.py", "lab/metrics.py",
              "scripts/run_pilot.py", "scripts/freeze_development.py", "scripts/run_parallel_pilot.py"]
VERSION = "pilot-v2"
ATTEMPT_POLICY = {"max_attempts_per_stage": 1, "retry_failed_on_resume": False}


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fingerprints(root):
    return {name: digest((Path(root) / name).read_text(encoding="utf-8")) for name in CODE_FILES}


def task_ids(inventory, split, requested=None):
    ids = sorted(requested or [tid for tid, t in inventory.items()
                               if t.get("split") == split and t.get("provenance", {}).get("kind") == "public"])
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Task scope must be nonempty and unique.")
    for tid in ids:
        t = inventory.get(tid)
        if not t or t.get("split") != split or t.get("provenance", {}).get("kind") != "public":
            raise ValueError("Unknown, nonpublic or wrong-split task: " + str(tid))
    return ids


def query_scope(inventory, ids, limit=0):
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError("Query limit must be a nonnegative integer.")
    result = {}
    for tid in ids:
        queries = sorted(tr["id"] for tr in inventory[tid]["trajectories"] if tr.get("role") == "query")
        if not queries or len(queries) != len(set(queries)):
            raise ValueError("Every included task needs unique query ids: " + tid)
        result[tid] = queries[:limit] if limit else queries
    return result


def validate_design(methods, ratio):
    if not isinstance(methods, list) or not methods or len(set(methods)) != len(methods) or not set(methods) <= METHODS:
        raise ValueError("Methods must be nonempty, unique and supported.")
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or not math.isfinite(ratio) or not 0 < ratio <= 1:
        raise ValueError("Budget ratio must be within (0, 1].")


def validated_config(raw, inventory, dev_ids):
    if raw is None:
        return None
    if not isinstance(raw, dict) or raw.get("frozen") is not True or raw.get("tuned_on_split") != "dev":
        raise ValueError("Config must declare frozen=true and tuned_on_split=dev.")
    ids = raw.get("tuning_task_ids")
    if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids) or not set(ids) <= set(dev_ids):
        raise ValueError("Config tuning_task_ids must be unique actual development tasks.")
    return freeze_selection_config([inventory[tid] for tid in ids],
        combination_alpha=raw.get("combination_alpha", 0.5), relation_weights=raw.get("relation_weights"))


def build_freeze(lab, root, *, methods, budget_ratio, seed=17, repeat_ids=None,
                 dev_ids=None, test_ids=None, selection_config=None, query_limit=0, allow_unverified=False):
    """Read-only creation; the CLI writes a new immutable filename."""
    validate_design(methods, budget_ratio)
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("Seed must be an integer.")
    repeat_ids = [0] if repeat_ids is None else repeat_ids
    if not repeat_ids or len(set(repeat_ids)) != len(repeat_ids) or any(isinstance(r, bool) or not isinstance(r, int) or r < 0 for r in repeat_ids):
        raise ValueError("Repeat ids must be distinct nonnegative integers.")
    inventory = lab.tasks()
    dev = task_ids(inventory, "dev", dev_ids)
    test = task_ids(inventory, "test", test_ids)
    if set(dev) & set(test):
        raise ValueError("Development and test task scopes overlap.")
    if any(c.get("task_id") in test for c in lab.store.calls()):
        raise ValueError("Chosen test tasks already have model calls; choose untouched test tasks for a prospective freeze.")
    config = validated_config(selection_config, inventory, dev)
    codes = fingerprints(root)
    model = lab.model.config()
    record = dict(schema_version=1, protocol_version=VERSION, frozen=True, created_at=timestamp(),
        dev_task_ids=dev, test_task_ids=test, source_digests={tid: digest(inventory[tid]) for tid in dev + test},
        query_ids=query_scope(inventory, test, query_limit), query_limit=query_limit, methods=list(methods),
        budget_ratio=budget_ratio, seed=seed, allowed_repeat_ids=sorted(repeat_ids), selection_config=config,
        selection_config_status="declared_dev_selected" if config else "fixed_default_not_tuned",
        model=model["model"], base_url=model.get("base", ""), code_files=codes,
        prompt_implementation_digest=codes["lab/service.py"], model_request_implementation_digest=codes["lab/model.py"],
        attempt_policy=copy.deepcopy(ATTEMPT_POLICY),
        expected_group_templates=[{"method": method, "repeat_id": repeat} for repeat in sorted(repeat_ids) for method in methods],
        budget_scope="full selection material proxy; API system/message overhead and provider input tokens are separate",
        reference_status="independent_reference_and_explicit_human_or_model_provenance_required",
        exploratory=bool(allow_unverified), formal=False,
        evidence_status="exploratory_not_efficacy_evidence" if allow_unverified else "requires_independent_reference",
        scope_status="smoke_subset_only" if query_limit else "prospective_full_query_scope")
    record["freeze_digest"] = digest(record)
    return record


def validate_freeze(record, lab, root, *, ids, methods, budget_ratio, seed, repeat_id, query_limit, selection_config=None, allow_unverified=False):
    if not isinstance(record, dict) or record.get("frozen") is not True or record.get("protocol_version") != VERSION:
        raise ValueError("A valid pilot-v2 development freeze is required.")
    if record.get("freeze_digest") != digest({k: v for k, v in record.items() if k != "freeze_digest"}):
        raise ValueError("Freeze content digest does not match.")
    inventory = lab.tasks()
    dev = task_ids(inventory, "dev", record.get("dev_task_ids"))
    test = task_ids(inventory, "test", record.get("test_task_ids"))
    if set(dev) & set(test) or sorted(ids) != test:
        raise ValueError("Test task scope differs from frozen dev/test scopes.")
    if {tid: digest(inventory[tid]) for tid in dev + test} != record.get("source_digests"):
        raise ValueError("Frozen development/test task source changed.")
    codes = fingerprints(root)
    if codes != record.get("code_files") or record.get("prompt_implementation_digest") != codes["lab/service.py"] or record.get("model_request_implementation_digest") != codes["lab/model.py"]:
        raise ValueError("Frozen code, prompt or model request implementation changed.")
    model = lab.model.config()
    checks = dict(methods=methods, budget_ratio=budget_ratio, seed=seed, query_limit=query_limit,
                  model=model["model"], base_url=model.get("base", ""), attempt_policy=ATTEMPT_POLICY,
                  exploratory=bool(allow_unverified))
    for key, value in checks.items():
        if record.get(key) != value:
            raise ValueError("Test setting differs from freeze: " + key)
    if repeat_id not in record.get("allowed_repeat_ids", []):
        raise ValueError("Repeat id was not frozen.")
    if query_scope(inventory, test, query_limit) != record.get("query_ids"):
        raise ValueError("Frozen query scope changed.")
    config = validated_config(record.get("selection_config"), inventory, dev)
    if config != record.get("selection_config"):
        raise ValueError("Frozen config does not match its actual dev tasks.")
    if selection_config is not None and validated_config(selection_config, inventory, dev) != config:
        raise ValueError("CLI config differs from freeze.")
    templates = [{"method": m, "repeat_id": r} for r in record["allowed_repeat_ids"] for m in methods]
    if templates != record.get("expected_group_templates"):
        raise ValueError("Expected group templates changed.")
    return config


def build_plan(lab, root, *, split, requested=None, methods=None, budget_ratio=0.6, repeat_id=0, seed=17,
               allow_unverified=False, query_limit=0, selection_config=None, freeze=None):
    methods = DEFAULT_METHODS if methods is None else methods
    validate_design(methods, budget_ratio)
    if split not in ("dev", "test") or not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("Split must be dev/test and seed must be an integer.")
    if isinstance(repeat_id, bool) or not isinstance(repeat_id, int) or repeat_id < 0:
        raise ValueError("Repeat id must be nonnegative.")
    inventory = lab.tasks()
    ids = task_ids(inventory, split, requested)
    if split == "test":
        selection_config = validate_freeze(freeze, lab, root, ids=ids, methods=methods,
            budget_ratio=budget_ratio, seed=seed, repeat_id=repeat_id, query_limit=query_limit,
            selection_config=selection_config, allow_unverified=allow_unverified)
    else:
        selection_config = validated_config(selection_config, inventory, task_ids(inventory, "dev"))
    plan = dict(schema_version=2, protocol_version=VERSION, split=split, task_ids=ids,
        source_digests={tid: digest(inventory[tid]) for tid in ids}, query_ids=query_scope(inventory, ids, query_limit),
        methods=list(methods), budget_ratio=budget_ratio, repeat_id=repeat_id, seed=seed,
        model=lab.model.config()["model"], selection_config=selection_config,
        selection_config_status="declared_dev_selected" if selection_config else "fixed_default_not_tuned",
        budget_unit="UTF-8 material proxy, not provider input tokens",
        budget_scope="base + ratio * (full_support_material - base); API system/message overhead excluded",
        exploratory=bool(allow_unverified), formal=False,
        evidence_status="exploratory_not_efficacy_evidence" if allow_unverified else "requires_independent_reference",
        query_limit=query_limit, reference_status="not_yet_verified",
        code_files=fingerprints(root), freeze_digest=freeze.get("freeze_digest") if freeze else None,
        attempt_policy=copy.deepcopy(ATTEMPT_POLICY))
    plan["experiment_id"] = "pilot_" + digest(plan)[:16]
    plan["expected_groups"] = [{"experiment_id": plan["experiment_id"], "method": m, "repeat_id": repeat_id} for m in methods]
    return plan


def cost_ids(artifact):
    """Traverse only artifact cost fields, never task or tool contents."""
    found = set()
    def walk(value):
        if isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, dict):
            for key in ("call_id", "cached_from"):
                if isinstance(value.get(key), str):
                    found.add(value[key])
            walk(value.get("calls"))
    if isinstance(artifact, dict):
        walk(artifact.get("cost"))
        for key in ("execution_id", "cached_from"):
            if isinstance(artifact.get(key), str):
                found.add(artifact[key])
        if isinstance(artifact.get("selection"), dict):
            found.update(cost_ids(artifact["selection"]))
    return found


def summarize_cost(ids, calls):
    indexed = {c["id"]: c for c in calls}
    ids = sorted(set(ids))
    missing = [i for i in ids if i not in indexed]
    rows = [indexed[i] for i in ids if i in indexed]
    phases = defaultdict(lambda: dict(amount_usd=0.0, execution_count=0, reported_input_tokens=0, input_usage_missing=0))
    for row in rows:
        p = phases[row.get("phase", "unknown")]
        p["amount_usd"] += row.get("amount_usd", 0)
        p["execution_count"] += 1
        tokens = row.get("input_tokens")
        if isinstance(tokens, int) and not isinstance(tokens, bool) and tokens >= 0:
            p["reported_input_tokens"] += tokens
        else:
            p["input_usage_missing"] += 1
    total = sum(row.get("amount_usd", 0) for row in rows)
    return dict(call_ids=ids, identified_execution_count=len(rows), missing_call_ids=missing,
                known_ledger_amount_usd=total, complete_amount_usd=None if missing else total,
                by_phase=dict(phases), billing_status="ledger estimate; failures can retain conservative reservations, not provider invoice")


def cost_report(manifest, calls):
    shared, groups, new_ids, unresolved = {}, [], set(), False
    for tid, task in manifest["tasks"].items():
        pre = task["preprocessing"]
        unresolved = unresolved or pre.get("status") == "interrupted_unresolved"
        new_ids.update(pre.get("new_call_ids", []))
        shared[tid] = summarize_cost(pre.get("origin_call_ids", []), calls)
        shared[tid]["trace_complete"] = pre.get("trace_complete", False)
        if not shared[tid]["trace_complete"]:
            shared[tid]["complete_amount_usd"] = None
        shared[tid]["incremental_payment_estimate"] = summarize_cost(pre.get("new_call_ids", []), calls)
        for method in manifest["plan"]["methods"]:
            group = task["methods"][method]
            operations = [group["generation"]] + list(group["evaluations"].values())
            origins = set().union(*(set(op.get("origin_call_ids", [])) for op in operations))
            fresh = set().union(*(set(op.get("new_call_ids", [])) for op in operations))
            new_ids.update(fresh)
            reconstructed = summarize_cost(origins, calls)
            unresolved = unresolved or any(op.get("status") == "interrupted_unresolved" for op in operations)
            if any(op.get("status") in ("failed", "interrupted_unresolved") and not op.get("trace_complete") for op in operations):
                reconstructed["complete_amount_usd"] = None
            pre_amount, own_amount = shared[tid]["complete_amount_usd"], reconstructed["complete_amount_usd"]
            groups.append(dict(task_id=tid, method=method, status=group["status"],
                incremental_payment_estimate=summarize_cost(fresh, calls), original_execution_cost=reconstructed,
                shared_preprocessing_cost_usd=pre_amount,
                standalone_with_full_shared_preprocessing_usd=pre_amount + own_amount if pre_amount is not None and own_amount is not None else None,
                equal_share_preprocessing_usd=pre_amount / len(manifest["plan"]["methods"]) if pre_amount is not None else None))
    incremental = summarize_cost(new_ids, calls)
    if unresolved:
        incremental["complete_amount_usd"] = None
        incremental["unresolved_interrupted_stage"] = True
    return dict(experiment_id=manifest["plan"]["experiment_id"],
        incremental_payment_estimate=incremental, shared_preprocessing=shared, per_task_method=groups,
        notes=["Material budget is a proxy, not complete API input; reported input usage is separate and missing usage stays missing.",
               "Cached original calls are charged at original ledger amounts for standalone reconstruction, with no new payment or independent sample.",
               "Shared preprocessing is separate; do not sum standalone method totals as actual project spending.",
               "Failures use same-task ledger deltas during sequential operations; concurrent same-task calls can make attribution inexact.",
               "Interrupted or untraceable histories receive null complete costs rather than invented zero totals.",
               "A failed stage may have consumed cached earlier calls without returning their IDs; its known ledger delta is retained but full reconstruction is unknown."])


def initial_manifest(plan):
    return dict(plan=copy.deepcopy(plan), started_at=timestamp(), status="running",
        tasks={tid: dict(query_ids=list(plan["query_ids"][tid]), preprocessing={},
            methods={m: dict(status="pending", runs={}, failures=[], generation={},
                             evaluations={qid: {} for qid in plan["query_ids"][tid]}) for m in plan["methods"]})
            for tid in plan["task_ids"]})


def execute_stage(lab, tid, target, operation, persist):
    if target.get("status"):
        if target["status"] == "started":
            target.update(status="interrupted_unresolved", trace_complete=False)
            persist()
        return None
    before = {c["id"] for c in lab.store.calls()}
    target.update(status="started", started_at=timestamp(), trace_complete=False)
    persist()
    artifact = None
    try:
        artifact = operation()
        target.update(status="complete", artifact_id=artifact.get("id"), trace_complete=True)
    except Exception as exc:
        target.update(status="failed", error={"type": type(exc).__name__, "message": str(exc)[:1000]}, trace_complete=False)
    fresh = {c["id"] for c in lab.store.calls() if c["id"] not in before and c.get("task_id") == tid}
    target.update(new_call_ids=sorted(fresh), origin_call_ids=sorted(fresh | cost_ids(artifact)), finished_at=timestamp(),
                  attribution="returned artifact IDs plus same-task ledger delta; assumes no concurrent same-task calls")
    persist()
    return artifact


def run_plan(lab, root, plan, progress=print):
    for tid in plan["task_ids"]:
        raw = lab.tasks()[tid]
        if digest(raw) != plan["source_digests"][tid]:
            raise ValueError("Planned source changed before execution: " + tid)
        if raw.get("provenance", {}).get("version_alignment") != "verified" and not plan["exploratory"]:
            raise ValueError("Task has unverified version alignment; use explicit dev exploration: " + tid)
    path = Path(root) / "experiments" / plan["experiment_id"] / "manifest.json"
    manifest = read_json(path) if path.exists() else initial_manifest(plan)
    if manifest.get("plan") != plan:
        raise ValueError("Existing manifest does not match immutable execution plan.")
    persist = lambda: save(path, manifest)
    persist()  # Every expected group and query slot exists before any model call.
    for tid in plan["task_ids"]:
        result = manifest["tasks"][tid]
        progress("Task " + tid)
        task = lab.task(tid)
        ready = bool(task.get("requirements")) and all(tr.get("features") for tr in task["trajectories"] if tr["role"] == "support")
        pre = result["preprocessing"]
        if not pre:
            if ready:
                annotation = lab.store.get("annotation", tid)
                pre.update(status="reused_existing", origin_call_ids=sorted(cost_ids(annotation)), new_call_ids=[],
                           trace_complete=bool(annotation and annotation.get("cost")),
                           note="Historical annotation costs are not assumed zero if missing.")
                persist()
            else:
                execute_stage(lab, tid, pre, lambda: lab.annotate(tid), persist)
        elif pre.get("status") == "started":
            execute_stage(lab, tid, pre, lambda: None, persist)
        if pre.get("status") not in ("complete", "reused_existing"):
            for group in result["methods"].values():
                group["status"] = "blocked_preprocessing"
            persist()
            continue
        task = lab.task(tid)
        ids = [tr["id"] for tr in task["trajectories"] if tr["role"] == "support"]
        full, base = estimate_tokens(selection_material(task, ids)), estimate_tokens(selection_material(task, []))
        budget = base + math.floor((full - base) * plan["budget_ratio"])
        if result.get("annotation_digest") and result["annotation_digest"] != digest(task):
            raise ValueError("Annotations changed during resume; create a new registered task version.")
        result.update(annotation_digest=digest(task), budget=budget, full_material_estimate=full, context_estimate=base)
        persist()
        for method in plan["methods"]:
            group = result["methods"][method]
            rubric = lab.store.get("rubric", group.get("rubric_id", ""))
            if not rubric:
                rubric = execute_stage(lab, tid, group["generation"],
                    lambda: lab.rubric(tid, method, budget, plan["seed"], "live",
                        repeat_id=plan["repeat_id"], experiment_id=plan.get("group_experiment_id", plan["experiment_id"]), config=plan["selection_config"]), persist)
                if rubric:
                    group["rubric_id"] = rubric["id"]
                    persist()
            if not rubric:
                group["status"] = "failed_generation"
                if group["generation"].get("error") and not group["failures"]:
                    group["failures"].append({"stage": "rubric", **group["generation"]["error"]})
                persist()
                continue
            for qid in result["query_ids"]:
                if qid in group["runs"]:
                    continue
                outcome = group["evaluations"][qid]
                run = execute_stage(lab, tid, outcome, lambda: lab.evaluate(tid, rubric["id"], qid, "live"), persist)
                if run:
                    group["runs"][qid] = run["id"]
                elif outcome.get("error") and not any(f.get("query_id") == qid for f in group["failures"]):
                    group["failures"].append({"stage": "evaluation", "query_id": qid, **outcome["error"]})
                persist()
            group["status"] = "complete" if len(group["runs"]) == len(result["query_ids"]) else "attempted_with_failures"
            persist()
            progress("  " + method + ": " + str(len(group["runs"])) + " scored; fixed reference slots retained")
    manifest.update(status="attempted", finished_at=timestamp())
    calls = lab.store.calls()
    report = cost_report(manifest, calls)
    manifest.update(cost_report=report, project_ledger_spent_usd=lab.store.spent())
    persist()
    ids = set(report["incremental_payment_estimate"]["call_ids"])
    for shared in report["shared_preprocessing"].values():
        ids.update(shared["call_ids"])
    for group in report["per_task_method"]:
        ids.update(group["original_execution_cost"]["call_ids"])
    save(path.parent / "calls.json", [c for c in calls if c["id"] in ids])
    save(path.parent / "cost_report.json", report)
    return manifest


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=["dev", "test"], default="dev")
    p.add_argument("--task", action="append", default=[])
    p.add_argument("--methods", nargs="+", default=DEFAULT_METHODS)
    p.add_argument("--budget-ratio", type=float, default=0.6)
    p.add_argument("--repeat-id", type=int, default=0)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--allow-unverified", action="store_true", help="Exploratory only; test requires the same flag in its prospective freeze")
    p.add_argument("--plan-only", action="store_true", help="Validate/print plan; no model calls")
    p.add_argument("--query-limit", type=int, default=0, help="0=all; nonzero declares a smoke-only subset")
    p.add_argument("--selection-config", type=Path, help="Dev-declared/frozen engine config JSON")
    p.add_argument("--freeze-file", type=Path, default=ROOT / "experiments/development_freeze.json")
    args = p.parse_args()
    load_local_env()
    lab = Lab(ROOT)
    try:
        config = read_json(args.selection_config) if args.selection_config else None
        freeze = read_json(args.freeze_file) if args.split == "test" and args.freeze_file.exists() else None
        plan = build_plan(lab, ROOT, split=args.split, requested=args.task, methods=args.methods,
            budget_ratio=args.budget_ratio, repeat_id=args.repeat_id, seed=args.seed,
            allow_unverified=args.allow_unverified, query_limit=args.query_limit, selection_config=config, freeze=freeze)
        if args.plan_only:
            status = {k: v for k, v in lab.model.status().items() if k != "base_url"}
            print(json.dumps({"plan": plan, "api_status": status}, ensure_ascii=False, indent=2))
            return
        if not lab.model.status()["live_configured"]:
            raise ValueError("Model configuration incomplete; no model call made.")
        manifest = run_plan(lab, ROOT, plan)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        raise SystemExit(str(exc)) from None
    print(json.dumps({"experiment_id": plan["experiment_id"], "status": manifest["status"],
        "incremental_payment_estimate": manifest["cost_report"]["incremental_payment_estimate"],
        "reference_status": "requires_independent_reference_with_explicit_provenance",
        "expected_groups": plan["expected_groups"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
