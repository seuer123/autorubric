"""Count same-environment ORO Bench candidate groups without opening trajectory or verdict values."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import duckdb

from fetch import HERE, manifest, persist


def audit(cache):
    pinned = manifest(cache, False)
    db = duckdb.connect()
    ep, runs, tasks, agents = [str(cache / f"data/{x}/sample.parquet") for x in ("episodes", "runs", "tasks", "agents")]
    roster = db.execute("SELECT task_id, family, pack_sha256, json_keys(runtime), json_keys(task) FROM read_parquet(?)", [tasks]).fetchall()
    groups = db.execute("""
        SELECT e.task_id, e.family, e.env_pack_sha256, e.episode_result_id, e.step_count,
               r.agent_version_id, r.run_id, a.agent_id
        FROM read_parquet(?) e JOIN read_parquet(?) r
            ON e.eval_run_id=r.run_id AND e.env_pack_sha256=r.env_pack_sha256
        JOIN read_parquet(?) a ON r.agent_version_id=a.agent_version_id
        JOIN read_parquet(?) t ON e.task_id=t.task_id AND e.env_pack_sha256=t.pack_sha256
        ORDER BY e.task_id, r.agent_version_id, r.run_id
    """, [ep, runs, agents, tasks]).fetchall()
    assert len(groups) == db.execute("SELECT count(*) FROM read_parquet(?)", [ep]).fetchone()[0]
    assert len(groups) == len({r[3] for r in groups})
    expected = {r[0]: (r[1], r[2]) for r in roster}
    assert all(expected[t] == (family, pack) for t, family, pack, *_ in groups)
    by_task = defaultdict(list)
    for task, family, pack, episode, steps, version, run_id, agent in groups:
        by_task[task].append({"episode": episode, "declared_steps": steps, "agent": agent,
                              "agent_version": version, "run_id": run_id})
    per_task = []
    for task, rows in sorted(by_task.items()):
        visible = [r for r in rows if r["declared_steps"] > 0]
        model_proxies = {r["agent"] for r in visible}
        per_task.append({"task_id": task, "family": expected[task][0], "episode_count": len(rows),
                         "nonzero_declared_step_count": len(visible), "nominal_agent_groups": len(model_proxies),
                         "nominal_3S1Q_by_agent_identity": len(model_proxies) >= 4,
                         "nominal_4S2Q_by_agent_identity": len(model_proxies) >= 6})
    result = {"source_revision": pinned["revision"], "episodes": len(groups), "task_count": len(per_task),
              "agents": len({r[-1] for r in groups}), "runs": len({r[-2] for r in groups}),
              "same_environment_pack_count": len({r[2] for r in groups}), "families": dict(Counter(r[1] for r in roster)),
              "declared_step_count_zero": sum(not r[4] for r in groups),
              "nominal_3S1Q_task_count": sum(r["nominal_3S1Q_by_agent_identity"] for r in per_task),
              "nominal_4S2Q_task_count": sum(r["nominal_4S2Q_by_agent_identity"] for r in per_task),
              "runtime_field_key_sets": [list(x) for x in sorted({tuple(sorted(r[3])) for r in roster})],
              "task_field_key_sets": [list(x) for x in sorted({tuple(sorted(r[4])) for r in roster})],
              "rows": per_task,
              "scope": "Episode joins for a public release sampled at agent level. Stable agent identity is neither underlying model identity nor proof of independent execution. Declared positive steps are not verified receipt alignment or evidence quality. Exact repeated task IDs share the publisher-supplied environment pack. No private task values, policy details, verdicts or trajectory contents read."}
    persist(HERE / "inventory.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    audit(parser.parse_args().cache)
