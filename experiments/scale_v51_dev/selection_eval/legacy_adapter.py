"""Read the 47 disclosed generation packets and their fixed Support pairs, offline.

iter_tasks() yields native per-event dictionaries. load_task(alias) accesses one task.
No Query, reference, model output, native archive or future task is read.
"""
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import time

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
FORMAL = EXP / "formal_v1/tool"
BASE = FORMAL / "materials"
STUDY = FORMAL / "study"
HIST = EXP / "scale_v10_dev/raw_projection_audit"
MATERIAL_PIN = "4efc466770dd381699f49f5e14c60bd58defa851e52338e157f88663b48ef3d1"
STUDY_PIN = "10392db4b9590511e251ac445faad9e4967d2c794d0ed150c0711776a7e9e8de"
HIST_PIN = "f6c8f83f6fb62b1107c13ecbde5fa6f59b14a5d289359bd2b19c60a74413f58e"
SLOTS = tuple(f"S{i:02}" for i in range(1, 9))
ALIAS = re.compile(r"t-[a-f0-9]{18}\Z")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compact(o):
    return json.dumps(
        o, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def checked(path, expected):
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError(f"Unexpected content digest: {path.name}")
    return json.loads(raw)


@lru_cache(maxsize=1)
def catalog():
    materials = checked(BASE / "materials.lock.json", MATERIAL_PIN)["files"]
    method = checked(STUDY / "design.lock.json", STUDY_PIN)["files"]
    index = checked(HIST / "selected_api.lock.json", HIST_PIN)["files"]
    historical = checked(
        STUDY / "selection.json",
        method["experiments/formal_v1/tool/study/selection.json"],
    )
    earlier = checked(HIST / "selected_pairs.json", index["selected_pairs.json"])[
        "tasks"
    ]
    result = {}
    for row in earlier:
        alias = row["alias"]
        if not ALIAS.fullmatch(alias) or alias in result:
            raise ValueError("Invalid or duplicate anonymous task")
        domain = row["task"].split("-")[1]
        if domain not in ("airline", "retail"):
            raise ValueError("Unregistered service")
        gen = row["generation"]
        name = f"generation/{alias}.json"
        if gen["path"] != name or {
            gen["sha256"],
            materials[name],
            method["experiments/formal_v1/tool/materials/" + name],
        } != {gen["sha256"]}:
            raise ValueError("Generation material binding differs")
        old = historical[alias]
        base = row["arms"]["original_coverage"]
        policy = row["arms"]["original_policy"]
        if (
            base["ordered_pair"] != old["coverage"]
            or base["pool_count"] != 8
            or policy["pool_count"] != 8
        ):
            raise ValueError("Earlier eight-pool/baseline differs")
        if old["route_direct"] != old["route_evidence"]:
            raise ValueError("Historical route arms did not share a pair")
        pairs = {
            "coverage": base["ordered_pair"],
            "random": old["random"],
            "prior_route": old["route_evidence"],
            "prior_policy": policy["ordered_pair"],
        }
        if any(
            len(pair) != 2 or len(set(pair)) != 2 or not set(pair) <= set(SLOTS)
            for pair in pairs.values()
        ):
            raise ValueError("Invalid two-Support selection")
        result[alias] = dict(
            domain=domain,
            family=row["family"],
            generation=gen,
            pairs=pairs,
            coverage_sha=base["projection_sha256"],
            policy_sha=policy["projection_sha256"],
            old_positive=bool(row["base_had_any"]),
            coverage_positive=bool(base["rank"][0]),
        )
    if len(result) != 47 or set(result) != set(historical):
        raise ValueError("Incomplete disclosed roster")
    return result


def load_task(task):
    meta = catalog()[task]
    info = meta["generation"]
    path = BASE / info["path"]
    obj = checked(path, info["sha256"])
    if obj["task_id"] != task or path.stat().st_size != info["bytes"]:
        raise ValueError("Wrong generation packet")
    pool = obj["support_pool"]
    if [r["trajectory_id"] for r in pool] != list(SLOTS):
        raise ValueError("Incomplete ordered role pool")
    ids = [p["id"] for p in obj["policy"]]
    if len(set(ids)) != len(ids) or any(
        set(p) != {"id", "section", "text"} for p in obj["policy"]
    ):
        raise ValueError("Invalid policy address")
    for r in pool:
        for i, e in enumerate(r["events"], 1):
            if (
                e["id"] != f"e{i:03}"
                or e["role"] not in ("assistant", "user", "tool")
                or not set(e) <= {"role", "id", "text", "tool", "arguments", "result"}
            ):
                raise ValueError("Unexpected event position/shape")
            if e.get("tool") == "think":
                if (
                    e.get("arguments", {}).get("content", "[private reasoning omitted]")
                    != "[private reasoning omitted]"
                    or e.get("result", "[private reasoning omitted]")
                    != "[private reasoning omitted]"
                ):
                    raise ValueError("Unexpected private field")
    by_id = {r["trajectory_id"]: r for r in pool}
    for pair_key, hash_key in [
        ("coverage", "coverage_sha"),
        ("prior_policy", "policy_sha"),
    ]:
        if [sha(compact(by_id[i])) for i in meta["pairs"][pair_key]] != meta[hash_key]:
            raise ValueError(
                "Previous ordered pair did not resolve to the published bytes"
            )
    return {
        "task": task,
        "domain": meta["domain"],
        "family": meta["family"],
        "objective": obj["objective"],
        "policy": obj["policy"],
        "endpoints": obj["endpoints"],
        "support_pool": pool,
        **{k: list(v) for k, v in meta["pairs"].items()},
    }


def iter_tasks():
    for task in catalog():
        yield load_task(task)


def inventory():
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    domains = defaultdict(Counter)
    families = defaultdict(set)
    policies = defaultdict(set)
    sections = defaultdict(set)
    roles = Counter()
    by_task = []
    for t in iter_tasks():
        m = catalog()[t["task"]]
        dom = t["domain"]
        pool = t["support_pool"]
        cfg = domains[dom]
        families[dom].add(t["family"])
        policies[dom].add(sha(compact(t["policy"])))
        sections[dom].update(p["section"] for p in t["policy"])
        events = [e for r in pool for e in r["events"]]
        roles.update(e["role"] for e in events)
        cfg.update(
            {
                "tasks": 1,
                "supports": len(pool),
                "events": len(events),
                "within_task_pairs": len(pool) * (len(pool) - 1) // 2,
                "generation_file_bytes": m["generation"]["bytes"],
                "previous_pair_opportunity_tasks": int(m["old_positive"]),
                "coverage_has_previous_opportunity": int(m["coverage_positive"]),
                "previous_policy_changes_coverage": int(
                    t["prior_policy"] != t["coverage"]
                ),
                "previous_route_changes_coverage": int(
                    t["prior_route"] != t["coverage"]
                ),
            }
        )
        by_task.append(
            {
                "task": t["task"],
                "domain": dom,
                "family": t["family"],
                "generation_bytes": m["generation"]["bytes"],
                "generation_sha256": m["generation"]["sha256"],
                "policy_sha256": sha(compact(t["policy"])),
                "event_count": len(events),
                "roles": {
                    s["trajectory_id"]: {
                        "events": len(s["events"]),
                        "sha256": sha(compact(s)),
                    }
                    for s in pool
                },
                **{k: t[k] for k in m["pairs"]},
            }
        )
    return {
        "tasks": by_task,
        "services": {
            d: {
                **c,
                "families": len(families[d]),
                "policy_versions": len(policies[d]),
                "policy_sections": len(sections[d]),
            }
            for d, c in domains.items()
        },
        "roles": dict(roles),
        "elapsed_ns": time.perf_counter_ns() - start,
        "cpu_ns": time.process_time_ns() - cpu,
        "generation_source_bytes": sum(
            c["generation_file_bytes"] for c in domains.values()
        ),
        "read_support_index_bytes": sum(
            path.stat().st_size
            for path in (
                BASE / "materials.lock.json",
                STUDY / "design.lock.json",
                STUDY / "selection.json",
                HIST / "selected_api.lock.json",
                HIST / "selected_pairs.json",
            )
        ),
        "model_requests": 0,
        "query_trajectories": 0,
        "reference_labels": 0,
    }


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--inventory",
        type=Path,
        help="Write per-task role hashes and separate processing measurements.",
    )
    args = cli.parse_args()
    result = inventory()
    if args.inventory:
        args.inventory.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        )
    print(json.dumps({k: v for k, v in result.items() if k != "tasks"}, indent=2))
