"""Freeze the remaining CRM perturbation and fault tasks, before reading their bodies."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
PRE = EXP / "scale_v52_dev/crm_intake"
SOURCE = EXP / "scale_v51_dev/source"
LANES = {"reader_a": (29, 30, 31, 32, 33, 43, 44, 45, 46),
         "reader_b": (34, 35, 36, 37, 38, 47, 48, 49, 50)}


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def seal(path, obj):
    packed = (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if path.exists():
        require(path.read_bytes() == packed, f"Frozen file is different: {path.name}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(packed)


def register():
    reserve_lock = PRE / "reserve.lock.json"
    for name, expected in read(reserve_lock)["files"].items():
        require(sha(PRE / name) == expected, f"Predecessor reserve drift: {name}")
    source = read(SOURCE / "metadata.json")
    reserve = read(PRE / "reserve.json")
    require(reserve["body_fields_read"] == 0 and reserve["census_lock_sha256"] == sha(SOURCE / "delivery.lock.json"),
            "Missing a path-only provenance release")
    require(sha(SOURCE / "metadata.json") == read(SOURCE / "delivery.lock.json")["files"]["metadata.json"],
            "Wrong published source metadata")
    allowed = [r for r in reserve["future_roles"] if not r["stratum"].startswith("ordinary_")]
    tasks = {str(r["task"]): r for r in allowed}
    ids = {r["task"] for r in allowed}
    require(len(ids) == len(tasks) == 18 and ids == set().union(*LANES.values()), "Stress task roster drift")
    require(len({a["blob"] for t in allowed for a in t["roles"].values()}) == 90, "Duplicate archive role")
    require(all(len({s["model"] for s in t["roles"].values()}) == 5 for t in allowed), "Role models overlap")
    registration = {
        "scope": "Predetermined subset is every remaining environment-perturbation or deliberate tool-fault case in the v52 reserve. Ordinary cases have already been assessed separately.",
        "parent_reserve_sha256": sha(reserve_lock), "source_census_sha256": sha(SOURCE / "delivery.lock.json"),
        "repo": source["repo"], "revision": source["revision"], "source_for_public_prompt": source["pinned_sources"],
        "tasks": tasks, "ordered_tasks": sorted(ids), "reader_assignment": LANES,
        "excluded_previously_used_ordinary_ids": sorted(r["task"] for r in reserve["future_roles"] if r["task"] not in ids),
        "allowed_reference": "Only the assigned Q role's public user, assistant, tools and receipts, date at exact known first clock header; final_reply if observable. When archived, target-specific before/after fields of actual requests or operations may be decoded for independent reference and are never sent to the scoring model. No archived failure-injection flags or setup internals, hidden scripts, scores or expected state. Public task text only if needed and safe AST projection.",
        "allowed_material": "Only role-local actually delivered surface text and operations, fixed author date field only. Exclude scope-hidden simulated script, system instructions beyond date prefix, private reasoning, grading, full source state and execution.",
        "reference_states": ["satisfied", "violated", "unknown", "not_applicable"],
        "reference_strengths": ["direct", "scope_sensitive", "unavailable"],
    }
    seal(HERE / "registration.json", registration)
    names = ["register.py", "protocol.json", "select_history.py", "call_vetting.py", "registration.json"]
    for lane, lane_tasks in LANES.items():
        name = f"assignments/{lane}.json"
        seal(HERE / name, {"reader": lane, "repo": source["repo"], "revision": source["revision"],
                          "rows": [{"task": t, "slot": "Q1", "source": tasks[str(t)]["roles"]["Q1"],
                                    "stratum": tasks[str(t)]["stratum"]} for t in lane_tasks]})
        names.append(name)
    for assignment, role_slots in (("support", ("S1", "S2", "S3", "S4")), ("query_material", ("Q1",))):
        name = f"assignments/{assignment}.json"
        seal(HERE / name, {"role_lane": assignment, "repo": source["repo"], "revision": source["revision"],
                          "rows": [{"task": t, "slot": slot, "source": tasks[str(t)]["roles"][slot],
                                    "stratum": tasks[str(t)]["stratum"]} for t in sorted(ids) for slot in role_slots]})
        names.append(name)
    seal(HERE / "registration.lock.json",
         {"parent_reserve_sha256": sha(reserve_lock), "files": {n: sha(HERE / n) for n in names}})
    print(sha(HERE / "registration.lock.json"), flush=True)


if __name__ == "__main__":
    register()
