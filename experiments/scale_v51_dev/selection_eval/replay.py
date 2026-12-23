"""Replay two-example selection on two frozen Support-only collections."""

from collections import Counter
import hashlib
import json
from pathlib import Path

from selector import FIELDS, choose, projected_events
from legacy_adapter import iter_tasks


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
AIR = EXP / "scale_v50_dev/airline_holdout/support_material"
BLIND = HERE / "reader_a/assigned"
SEED = "v51-source-evidence-registered-2026-12-05"


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return hash_bytes(path.read_bytes())


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    wire = (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if path.is_file():
        if path.read_bytes() != wire:
            raise ValueError(f"Frozen output changed: {path.name}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(wire)


def read_air():
    for name, expected in read(AIR / "delivery.lock.json")["files"].items():
        if sha(AIR / name) != expected:
            raise ValueError(f"Support-only v50 freeze changed: {name}")
    return read(AIR / "materials.json"), read(AIR / "selection.json")["tasks"]


def scope_tools(domain):
    if domain == "airline":
        return {k for k in FIELDS if k.endswith("reservation") or k.startswith("update_reservation_") or k == "send_certificate"}
    return {k for k in FIELDS if "order" in k}


def aggregate(rows):
    return {
        "tasks": len(rows), "changed": sum(r["changed"] for r in rows),
        "by_domain": dict(Counter(r["domain"] for r in rows if r["changed"])),
        "examined_pairs": sum(r["pairs_examined"] for r in rows),
        "published_baseline_attempted_write_families_retained": all(
            r["selected"]["preserves_baseline_write_operations"] for r in rows
        ),
        "changed_with_new_cross_history_stage_pair": sum(
            r["changed"] and r["selected"]["rank"][0] > r["coverage"]["rank"][0] for r in rows
        ),
    }


def packet_id(task, scope):
    return hash_bytes(f"{SEED}|{task}|{scope}".encode())[:15]


def blind_packets(rows, materials):
    allowed, key, hashes = [], [], {}
    for row in rows:
        if not row["changed"]:
            continue
        task = row["task"]
        material = materials[task]
        for arm in ("coverage", "selected"):
            pair = row[arm]["pair"]
            unit = packet_id(task, "|".join(pair))
            order = sorted(pair, key=lambda slot: packet_id(unit, slot))
            packet = {
                "unit": unit, "shared_policy": material["input"]["policy"], "objective": material["input"]["objective"],
                "histories": [{"id": f"history_{i}", "events": material["support"][slot]["events"]}
                              for i, slot in enumerate(order, 1)],
                "capture": "Native public turns and linked calls/observations. Private reasoning is excluded. No Query is included.",
            }
            path = BLIND / f"{unit}.json"
            save(path, packet)
            digest = sha(path)
            hashes[path.name] = digest
            allowed.append({"unit": unit, "file": path.name, "sha256": digest})
            key.append({"unit": unit, "task": task, "arm": arm, "ranked_pair": pair, "history_slot_order": order})
    policy_lock = BLIND.parent / "protocol.lock.json"
    save(BLIND / "assignment.json", {"scope": "Every changed v50 pairing plus its same-task coverage pair, all disclosed in anonymous order.",
                                    "reader_protocol_lock_sha256": sha(policy_lock),
                                    "rows": sorted(allowed, key=lambda r: r["unit"])})
    save(BLIND / "assignment.lock.json", {"files": {**hashes, "assignment.json": sha(BLIND / "assignment.json")}})
    save(HERE / "assessor_key.json", {"reader_must_not_read": True, "rows": key, "assignment_sha256": sha(BLIND / "assignment.lock.json")})
    return len(allowed)


def main():
    materials, current = read_air()
    converted = []
    for task, m in materials.items():
        traces = {slot: tuple(projected_events(obj["events"])) for slot, obj in m["support"].items()}
        converted.append({"task": task, "domain": "airline",
                          **choose(traces, current[task]["coverage"], scope_tools("airline"))})
    legacy = []
    for row in iter_tasks():
        views = {v["trajectory_id"]: v["events"] for v in row["support_pool"]}
        report = choose(views, row["coverage"], scope_tools(row["domain"]))
        legacy.append({"task": row["task"], "domain": row["domain"], "historical_family": row["family"],
                       "older_route_pair": row["prior_route"], "older_policy_pair": row["prior_policy"], **report})
    blind = blind_packets(converted, materials)
    result = {"scope": "Support-side replay only. New validation labels or Query outcomes were not read.",
              "v50_airline": {"summary": aggregate(converted), "rows": converted},
              "formal_v1_development": {"summary": aggregate(legacy), "rows": legacy},
              "blind_airline_packets": blind, "model_calls": 0}
    save(HERE / "replay.json", result)
    files = [HERE / n for n in ("selector.py", "replay.py", "legacy_adapter.py", "replay.json", "assessor_key.json")]
    files.extend((BLIND / "assignment.lock.json", BLIND.parent / "protocol.lock.json", AIR / "delivery.lock.json"))
    save(HERE / "replay.lock.json", {"files": {str(p.relative_to(EXP)): sha(p) for p in files}})
    print(result["v50_airline"]["summary"], result["formal_v1_development"]["summary"], "blind", blind)


if __name__ == "__main__":
    main()
