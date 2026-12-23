"""Index within-batch model capacity without opening any other CRM transcript."""

from collections import Counter, defaultdict
from hashlib import sha256

from register import HERE, PARENT, SOURCE, TASKS, read, require, seal, sha


STRATA = {
    "level2-extra": "ordinary_multi_turn",
    "level3-final": "environment_perturbation",
    "level4": "ordinary_long_job",
    "level5": "deliberately_faulted_tool",
}
EXPOSED = {*TASKS, 42}
SEED = "v52-crm-heldout-role-allocation-2026-12-05"


def hashed(value):
    return sha256(f"{SEED}|{value}".encode()).hexdigest()


def main():
    parent = SOURCE / "delivery.lock.json"
    current = HERE / "registration.lock.json"
    require(sha(parent) == PARENT, "Wrong path census")
    require(all(sha(SOURCE / n) == stored for n, stored in read(parent)["files"].items()), "Frozen census changed")
    require(all(sha(HERE / n) == stored for n, stored in read(current)["files"].items()), "Cohort registration changed")
    metadata = read(SOURCE / "metadata.json")
    events = defaultdict(list)
    cohort = read(HERE / "registration.json")
    require({int(t) for t in cohort["tasks"]} | {42} == EXPOSED, "Exposure blocklist disagrees")
    for row in metadata["role_index"]:
        events[row["task"], row["batch"]].append(row)
    eligible = {key: rows for key, rows in events.items() if len({r["model"] for r in rows}) >= 4}
    by_task = defaultdict(list)
    for task, batch in eligible:
        by_task[task].append(batch)
    multi = {k: sorted(v) for k, v in by_task.items() if len(v) > 1}
    require(multi == {25: ["level2-extra", "level3-final"]}, "Unexpected duplicate task across qualifying batches")
    reserve = sorted((t, v[0]) for t, v in by_task.items() if t not in EXPOSED)
    require(len(reserve) == 27 and len(by_task) == 32, "Within-batch capacity changed")
    per_batch = defaultdict(list)
    for task, batch in reserve:
        per_batch[batch].append(task)
    allocated = []
    for batch, tasks in sorted(per_batch.items()):
        require(batch in STRATA, "Unknown batch")
        offset = int(hashed(batch)[:8], 16) % 5
        for rank, task in enumerate(sorted(tasks, key=hashed)):
            models = sorted({r["model"] for r in eligible[task, batch]})
            require(len(models) == 5, "Expected five separate named models in each reserve task")
            q = models[(rank + offset) % len(models)]
            ordered = [m for m in models if m != q] + [q]
            roles = {}
            for slot, model in zip(("S1", "S2", "S3", "S4", "Q1"), ordered, strict=True):
                roles[slot] = min((r for r in eligible[task, batch] if r["model"] == model),
                                  key=lambda r: (r["run"], r["path"]))
            require(len({r["blob"] for r in roles.values()}) == 5, "Duplicate archive role")
            allocated.append({"task": task, "batch": batch, "stratum": STRATA[batch], "roles": roles,
                              "provider_count_in_support": len({roles[k]["model"].split("_", 1)[0]
                                                                for k in ("S1", "S2", "S3", "S4")})})
    out = {
        "scope": "Provisional metadata reserve only. No body access; no formal enrolment or inferred reference.",
        "role_rule": "Use a single fixed batch per task. In each batch hash-rank the task IDs and rotate the independent Query model; use earliest published run and all four other model roles as candidate histories. Distinct model role does not imply independent provider.",
        "seed": SEED, "metadata_tasks_total": len({t for t, _ in events}),
        "eligible_task_ids_within_one_published_batch": len(by_task), "eligible_task_batch_pairs": len(eligible),
        "task_ids_only_possible_by_mixing_published_batches": sorted({t for t, _ in events} - by_task.keys()),
        "fixed_batch_overlap_excluded_from_reserve": multi,
        "excluded_already_open_task_ids": sorted(EXPOSED),
        "ordinary_within_batch_reserve": sum(r["stratum"].startswith("ordinary") for r in allocated),
        "reserve_by_stratum": dict(sorted(Counter(r["stratum"] for r in allocated).items())),
        "query_models": dict(sorted(Counter(r["roles"]["Q1"]["model"] for r in allocated).items())),
        "future_roles": sorted(allocated, key=lambda r: r["task"]),
        "body_fields_read": 0, "grade_fields_read": 0, "model_calls": 0,
        "census_lock_sha256": sha(parent), "current_registration_sha256": sha(current),
    }
    path = HERE / "reserve.json"
    seal(path, out)
    seal(HERE / "reserve.lock.json", {"files": {n: sha(HERE / n) for n in ("reserve.py", "reserve.json", "registration.lock.json")}})
    print(out["eligible_task_ids_within_one_published_batch"], out["reserve_by_stratum"], out["query_models"], flush=True)


if __name__ == "__main__":
    main()
