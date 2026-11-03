#!/usr/bin/env python3
"""Run a fully frozen test scope in independently persisted task shards.

Workers share the original SQLite budget ledger, never a shared manifest file.
Worker count is an execution setting, not a research-plan parameter. Resume
delegates to run_pilot's one-attempt stage policy; failed stages are not retried.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_pilot as pilot

PROTOCOL = "parallel-task-shards-v1"


def build_master_plan(lab, root, *, freeze, repeat_id=0, methods=None, budget_ratio=None,
                      seed=None, query_limit=None, selection_config=None, allow_unverified=False):
    """Validate the entire frozen test scope before creating or executing shards."""
    if not isinstance(freeze, dict) or not freeze.get("test_task_ids"):
        raise ValueError("A complete prospective test freeze is required.")
    return pilot.build_plan(lab, root, split="test", requested=list(freeze["test_task_ids"]),
        methods=freeze["methods"] if methods is None else methods,
        budget_ratio=freeze["budget_ratio"] if budget_ratio is None else budget_ratio,
        seed=freeze["seed"] if seed is None else seed,
        query_limit=freeze["query_limit"] if query_limit is None else query_limit,
        selection_config=selection_config, repeat_id=repeat_id,
        allow_unverified=allow_unverified, freeze=freeze)


def shard_plans(master_plan):
    shards = {}
    for tid in master_plan["task_ids"]:
        plan = copy.deepcopy(master_plan)
        plan.pop("experiment_id")
        plan.update(task_ids=[tid], source_digests={tid: master_plan["source_digests"][tid]},
                    query_ids={tid: list(master_plan["query_ids"][tid])},
                    parent_experiment_id=master_plan["experiment_id"],
                    group_experiment_id=master_plan["experiment_id"])
        # expected_groups intentionally retain the master experiment identity.
        plan["experiment_id"] = "pilot_shard_" + pilot.digest(plan)[:16]
        shards[tid] = plan
    return shards


def _path(root, plan):
    return Path(root) / "experiments" / plan["experiment_id"] / "manifest.json"


def _registration(root, shards):
    return {tid: {"experiment_id": plan["experiment_id"], "plan": plan,
                  "child_manifest": str(_path(root, plan).relative_to(root))}
            for tid, plan in shards.items()}


def _validate_child(child, plan, tid):
    if child.get("plan") != plan or set(child.get("tasks", {})) != {tid}:
        raise ValueError("Shard manifest differs from its registered immutable plan.")
    task = child["tasks"][tid]
    if task.get("query_ids") != plan["query_ids"][tid] or set(task.get("methods", {})) != set(plan["methods"]):
        raise ValueError("Shard task/method/query scope was changed.")
    for group in task["methods"].values():
        if set(group.get("evaluations", {})) != set(plan["query_ids"][tid]):
            raise ValueError("Shard lost or changed its fixed evaluation slots.")


def run_parallel(lab, root, *, freeze, workers=4, lab_factory=None, progress=print, **plan_options):
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 4:
        raise ValueError("workers must be an integer between 1 and 4.")
    root = Path(root)
    plan = build_master_plan(lab, root, freeze=freeze, **plan_options)
    shards = shard_plans(plan)
    registration = _registration(root, shards)
    path = _path(root, plan)
    if path.exists():
        master = pilot.read_json(path)
        if master.get("plan") != plan or master.get("parallel_protocol") != PROTOCOL or master.get("shards") != registration:
            raise ValueError("Existing master does not match the registered parallel protocol.")
    else:
        master = pilot.initial_manifest(plan)
        master.update(parallel_protocol=PROTOCOL, shards=registration, shard_results={}, execution_invocations=[])
    # Check every existing child before writing or submitting any work.
    children = {}
    for tid, shard in shards.items():
        child_path = _path(root, shard)
        child = pilot.read_json(child_path) if child_path.exists() else pilot.initial_manifest(shard)
        _validate_child(child, shard, tid)
        children[tid] = child
        master["tasks"][tid].update(child_experiment_id=shard["experiment_id"],
                                  child_manifest=registration[tid]["child_manifest"])
    master["execution_invocations"].append({"started_at": pilot.timestamp(), "workers": workers})
    master["status"] = "running"
    pilot.save(path, master)
    for tid, shard in shards.items():
        pilot.save(_path(root, shard), children[tid])
    if lab_factory is None:
        database = lab.store.path
        lab_factory = lambda: pilot.Lab(root, database=database)

    def execute(tid):
        if pilot.fingerprints(root) != plan["code_files"]:
            raise ValueError("Frozen implementation changed before shard execution.")
        child_lab = lab_factory()
        return pilot.run_plan(child_lab, root, shards[tid], progress=lambda message: progress(tid + ": " + message))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(execute, tid): tid for tid in shards}
        for future in as_completed(futures):
            tid = futures[future]
            error = None
            try:
                child = future.result()
            except Exception as exc:
                # Keep already-persisted stage failures and fixed empty slots.
                child = pilot.read_json(_path(root, shards[tid]))
                error = {"type": type(exc).__name__, "message": "Shard execution failed; inspect its persisted stage record."}
            _validate_child(child, shards[tid], tid)
            master["tasks"][tid] = copy.deepcopy(child["tasks"][tid])
            master["tasks"][tid].update(child_experiment_id=shards[tid]["experiment_id"],
                                      child_manifest=registration[tid]["child_manifest"])
            master["shard_results"][tid] = {"status": child.get("status"), "error": error}
            pilot.save(path, master)  # Only this coordinating thread writes master.
    calls = lab.store.calls()
    report = pilot.cost_report(master, calls)
    if any(result.get("error") for result in master["shard_results"].values()):
        report["incremental_payment_estimate"]["complete_amount_usd"] = None
        report["notes"].append("A shard-level failure leaves full cost attribution unresolved; no failed task was removed.")
    master.update(status="attempted", finished_at=pilot.timestamp(), cost_report=report,
                  project_ledger_spent_usd=lab.store.spent())
    master["execution_invocations"][-1]["finished_at"] = master["finished_at"]
    pilot.save(path, master)
    ids = set(report["incremental_payment_estimate"]["call_ids"])
    for shared in report["shared_preprocessing"].values():
        ids.update(shared["call_ids"])
    for group in report["per_task_method"]:
        ids.update(group["original_execution_cost"]["call_ids"])
    pilot.save(path.parent / "calls.json", [row for row in calls if row["id"] in ids])
    pilot.save(path.parent / "cost_report.json", report)
    return master


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--repeat-id", type=int, default=0)
    parser.add_argument("--freeze-file", type=Path, default=pilot.ROOT / "experiments/development_freeze.json")
    parser.add_argument("--allow-unverified", action="store_true")
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    pilot.load_local_env()
    lab = pilot.Lab(pilot.ROOT)
    try:
        freeze = pilot.read_json(args.freeze_file)
        options = {"freeze": freeze, "repeat_id": args.repeat_id, "allow_unverified": args.allow_unverified}
        if args.plan_only:
            plan = build_master_plan(lab, pilot.ROOT, **options)
            print(json.dumps({"plan": plan, "shards": shard_plans(plan), "workers": args.workers}, ensure_ascii=False, indent=2))
            return
        if not lab.model.status()["live_configured"]:
            raise ValueError("Model configuration incomplete; no model call made.")
        result = run_parallel(lab, pilot.ROOT, workers=args.workers, **options)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        raise SystemExit(str(exc)) from None
    print(json.dumps({"experiment_id": result["plan"]["experiment_id"], "status": result["status"],
                      "incremental_payment_estimate": result["cost_report"]["incremental_payment_estimate"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
