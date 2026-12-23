"""Register disjoint airline and shopping development cohorts from metadata."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
AIR = EXP / "scale_v23_dev" / "airline_policy"
ACB = EXP / "scale_v14_dev" / "goalshift_admission"
SHOP = EXP / "scale_v18_dev" / "oro_prospective"
ORO = EXP / "scale_v15_dev" / "oro"
SEED = "autorubric-v24-2026-12-04"
ARMS = ("random", "coverage", "evidence_generic", "evidence_policy", "policy_only")
LIMIT = {"model": "gpt-6.2-astra", "workers": 10, "request_bytes": 160000, "rule_words": 120, "attempts": 2}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        path.write_bytes(data)


def ranked(record):
    return sha256(f"{SEED}:{record['task']}".encode()).hexdigest()


def airline():
    previous = read(AIR / "roster.json")
    known = read(ACB / "catalog.json")["eligible_structural_candidates"]
    eligible = [r for r in known if r["task"] in previous["remaining"]]
    seen, tasks = set(), []
    for shifts in (0, 1, 2):
        possible = sorted((x for x in eligible if x["required_shifts"] == shifts), key=ranked)
        start = len(tasks)
        for record in possible:
            goal = record["goal_sequence_sha256"]
            if goal in seen:
                continue
            seen.add(goal)
            tasks.append({**record, "rank": ranked(record)})
            if len(tasks) == start + 2:
                break
        assert len(tasks) == start + 2
    fixed = [r["task"] for r in tasks]
    assert len(fixed) == len(set(fixed)) == 6
    return {"selected": tasks, "seed": SEED, "remaining": sorted(set(previous["remaining"]) - set(fixed)),
            "reference_shards": {"part1": fixed[::2], "part2": fixed[1::2]}}


def shopping():
    previous = read(SHOP / "roster.json")
    source = read(ORO / "role_roster.json")
    reserve = previous["untouched_reserve_ids"]
    assert len(reserve) == 33 and not set(reserve) & set(source["preassigned_development_tasks"])
    by_id = {r["task"]: r for r in source["tasks"]}
    chosen = reserve[:6]
    return {"tasks": [by_id[t] for t in chosen], "untouched_reserve_ids": reserve[6:],
            "reference_shards": {"part1": chosen[::2], "part2": chosen[1::2]},
            "source_order": "Use the first six of the unchanged original reserved order."}


def main():
    air = read(AIR / "protocol.json")
    shop = read(SHOP / "protocol.json")
    global_plan = {
        "scope": "Prospective developmental replication on six new task IDs from each of two existing public simulator sources. Fixed cohorts before environment Query messages are opened. Report sources independently, no independent family claim, no formal threshold claim from this sample.",
        "arms": list(ARMS), "limits": LIMIT,
        "definitions": {
            "random": "Fixed eligible random pair with strong generic generation.",
            "coverage": "Exhaustive strong coverage pair, with the same strong generic generation.",
            "evidence_generic": "Frozen evidence pair, with the exact same generic instruction.",
            "evidence_policy": "That same evidence pair, with Support-activated verified policy/receipt index added during generation.",
            "policy_only": "Fixed source-level rule text from the same public authority and endpoints. No historical trajectories or model-requested generation. Same scorer, projection, evidence, output and maximum request limits. Strong diagnostic comparator.",
        },
        "selection": "Review jointly available natural Support roles and keep Query model/agent isolated. Freeze source selectors and policy cards before references or judging. Keep missing materials as missing for the planned arm, and record all costs and actions.",
        "analysis": "Per-source task-weighted and raw reduction, false penalties, explicit abstention, technical misses, paired bootstrap, direct-only, and differences by endpoint and procedure. Primary comparison remains against strong coverage. Separate effect of pair choice, policy index writing and static policy. Report eligible negatives, even when there are none. Never pool into a claim of formally validated performance.",
    }
    put(HERE / "protocol.json", global_plan)
    put(HERE / "airline" / "roster.json", airline())
    put(HERE / "shopping" / "roster.json", shopping())
    put(HERE / "airline" / "protocol.json", {"endpoints": air["endpoints"], "limits": LIMIT, "arms": list(ARMS)})
    put(HERE / "shopping" / "protocol.json", {
        "endpoints": shop["endpoints"], "policy": shop["policy"], "arms": list(ARMS),
        "limits": {**LIMIT, "projected_track_bytes": shop["limits"]["projected_track_bytes"]}})
    files = [Path(__file__), HERE / "protocol.json", AIR / "roster.json", AIR / "registration.lock.json",
             AIR / "policy_index.json", AIR / "index.lock.json", ACB / "catalog.json", SHOP / "roster.json",
             SHOP / "registration.lock.json", ORO / "role_roster.json", ORO / "trace_manifest.json",
             *[HERE / source / name for source in ("airline", "shopping") for name in ("roster.json", "protocol.json")]]
    put(HERE / "registration.lock.json", {str(p.relative_to(EXP)): digest(p) for p in files})
    for source in ("airline", "shopping"):
        print(source, read(HERE / source / "roster.json")["reference_shards"], flush=True)


if __name__ == "__main__":
    main()
