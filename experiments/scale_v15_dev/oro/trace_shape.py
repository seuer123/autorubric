"""Audit recorded models and exact native tool/receipt linkage without reading outcomes."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

import duckdb

from fetch import HERE, persist
from fetch_traces import stage

# Join aliases conservatively, counting model-family identity, not provider or TEE suffixes.
ALIASES = {"zai-org/glm-5.2-tee": "z-ai/glm-5.2",
           "moonshotai/kimi-k2.6-tee": "moonshotai/kimi-k2.6",
           "qwen/qwen3.5-397b-a17b-tee": "qwen/qwen3.5-397b-a17b"}
WRITES = {"add_to_cart", "remove_from_cart", "place_test_order"}


def shape(steps):
    pending = {}
    seen = set()
    counters = Counter()
    roles = set()
    names = Counter()
    step_ids = []
    for step in steps:
        step_ids.append(step["step_id"])
        if step["has_message"]:
            roles.add(step["source"])
        for call in step["calls"] or []:
            identity = call["tool_call_id"]
            tool = call["function_name"]
            counters["calls"] += 1
            names[tool] += 1
            if not identity or identity in seen:
                counters["invalid_or_repeated_call_id"] += 1
                continue
            seen.add(identity)
            pending[identity] = tool
        for receipt in step["receipts"] or []:
            identity = receipt["source_call_id"]
            if not identity or identity not in pending:
                counters["unmatched_receipt_id"] += 1
                continue
            pending.pop(identity)
            counters["matched_receipts"] += 1
            if not receipt["has_content"]:
                counters["empty_receipt"] += 1
    counters["unreturned_call"] = len(pending)
    counters["nonmonotone_step_ids"] = int(sorted(set(step_ids)) != step_ids)
    counters["no_user_public_message"] = int("user" not in roles)
    clean = all(counters[k] == 0 for k in
                ("invalid_or_repeated_call_id", "unmatched_receipt_id", "empty_receipt",
                 "unreturned_call", "nonmonotone_step_ids", "no_user_public_message")) and counters["calls"] > 0
    return clean, counters, names


def roster(tasks):
    candidates = []
    for task, rows in sorted(tasks.items()):
        clean = [row for row in rows if len(row["models_observed"]) == 1 and row["strict_exact_receipts"]]
        def order(row):
            return sha256(("oro-race-1-role:" + task + ":" + row["episode"]).encode()).hexdigest()
        clean.sort(key=order)
        choice = next((pair for pair in combinations(clean, 4)
                       if len({r["agent"] for r in pair}) == len({r["models_observed"][0] for r in pair}) == 4), None)
        if choice is not None:
            support = list(choice[:3])
            query = choice[3]
            candidates.append({"task": task, "support_pool": support, "held_out_query": query})
    ranked_tasks = sorted(candidates, key=lambda r: sha256(("oro-development-four-v1:" + r["task"]).encode()).hexdigest())
    # Only role metadata is locked. This allows independent reference design before opening any trace.
    return {"structurally_sealed": len(candidates), "preassigned_development_tasks": [r["task"] for r in ranked_tasks[:4]],
            "reserve_ids": [r["task"] for r in ranked_tasks[4:]], "tasks": candidates,
            "scope": "Deterministic hash-ordered roles across distinct original agent identities and observed single-model families. No transcript, state, label or reported outcome used. Identical initial state, endpoint applicability, and reference quality still require an independent development audit."}


def audit(cache):
    stage(cache, False)
    env = str(cache / "data/trajectories/sample.parquet")
    inference = str(cache / "data/inference_trajectories/sample.parquet")
    db = duckdb.connect()
    model_meta = db.execute("""
        SELECT episode_result_id, task_id, eval_run_id, agent_id, agent_version_id,
               list(DISTINCT lower(trim(step.model_name))) FILTER
                   (WHERE step.source='agent' AND step.model_name IS NOT NULL AND trim(step.model_name)<>'') AS names
        FROM read_parquet(?), unnest(steps) AS t(step)
        GROUP BY ALL
    """, [inference]).fetchall()
    models = {}
    for eid, task, run, agent, version, names in model_meta:
        assert eid not in models
        models[eid] = ((task, run, agent, version), sorted({ALIASES.get(m, m) for m in (names or [])}))
    environment = db.execute("""
        SELECT episode_result_id, task_id, eval_run_id, agent_id, agent_version_id,
            list_transform(steps, step -> struct_pack(
                step_id := step.step_id, source := step.source,
                has_message := nullif(trim(step.message), '') IS NOT NULL,
                calls := list_transform(step.tool_calls, c -> struct_pack(
                    tool_call_id := c.tool_call_id, function_name := c.function_name)),
                receipts := list_transform(step.observation_results, r -> struct_pack(
                    source_call_id := r.source_call_id, has_content := nullif(trim(r.content), '') IS NOT NULL))
            )) AS projected_steps
        FROM read_parquet(?)
    """, [env]).fetchall()
    assert len(environment) == len({x[0] for x in environment})
    counts = Counter()
    ops = Counter()
    by_task = defaultdict(list)
    for eid, task, run, agent, version, steps in environment:
        shape_ok, linkage, names = shape(steps)
        counts.update(linkage)
        ops.update(names)
        config, ids = models.pop(eid, (None, []))
        if config is not None:
            assert config == (task, run, agent, version)
        by_task[task].append({"episode": eid, "agent": agent, "agent_version": version, "run_id": run,
                              "models_observed": ids, "strict_exact_receipts": shape_ok,
                              "recorded_write_calls": sum(names[k] for k in WRITES),
                              "has_place_test_order": "place_test_order" in names})
    assert not models

    def distribution(rows, k, q):
        counts = Counter(r["models_observed"][0] for r in rows)
        return len(counts) >= k + q

    summary_rows = []
    for task, rows in sorted(by_task.items()):
        known = [r for r in rows if len(r["models_observed"]) == 1]
        exact = [r for r in known if r["strict_exact_receipts"]]
        summary_rows.append({"task": task, "episodes": len(rows), "underlying_single_models": sorted({r["models_observed"][0] for r in known}),
                             "exact_receipt_single_model_groups": sorted({r["models_observed"][0] for r in exact}),
                             "exact_receipt_single_model_rows": len(exact),
                             "has_3S1Q": distribution(exact, 3, 1), "has_4S2Q": distribution(exact, 4, 2)})
    out = {"environ_episodes": len(environment), "inference_episodes": len(model_meta), "tasks": len(by_task),
           "single_observed_model_episodes": sum(len(r["models_observed"]) == 1 for a in by_task.values() for r in a),
           "multi_observed_model_episodes": sum(len(r["models_observed"]) > 1 for a in by_task.values() for r in a),
           "strict_environment_receipt_episodes": sum(r["strict_exact_receipts"] for a in by_task.values() for r in a),
           "tasks_with_distinct_models_3S1Q": sum(r["has_3S1Q"] for r in summary_rows),
           "tasks_with_distinct_models_4S2Q": sum(r["has_4S2Q"] for r in summary_rows),
           "single_model_union": sorted({r["models_observed"][0] for a in by_task.values() for r in a if len(r["models_observed"]) == 1}),
           "tool_call_counts": dict(ops), "native_linkage_counts": dict(counts),
           "rows": summary_rows, "episode_roles_opened": 0,
           "scope": "Metadata projection only. Argument, prose, receipt values, outcome, grading and reward fields never decoded into the audit. Distinct observed model families and linked receipts are structural conditions. Matching environment pack does not prove identical episode states, de-duplicated semantics, independently selected Query, or viable reference labels. No browser or commerce actions performed."}
    persist(HERE / "trace_inventory.json", out)
    design = roster(by_task)
    persist(HERE / "role_roster.json", design)
    print("Fixed metadata roles", design["structurally_sealed"], "open development planned", len(design["preassigned_development_tasks"]),
          "untouched reserve", len(design["reserve_ids"]), flush=True)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    audit(parser.parse_args().cache)
