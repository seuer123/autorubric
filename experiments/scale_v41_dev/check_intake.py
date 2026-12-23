"""Join opaque acquisition receipts and compare the registered same-task roles."""

from collections import Counter
from hashlib import sha256
import json
import re

from register import HERE, bind, digest, put, read, verify


WITHIN_RUN_IDS = re.compile(r"\b(?:obj|call|named)-[0-9a-f]{16}\b")


def local_lock(path):
    data = read(path)
    for name, value in data["files"].items():
        selected = (path.parent / name).resolve()
        assert selected.is_relative_to(path.parent) and digest(selected) == value, name
    return data


def observed_path_signature(events):
    """Normalize opaque run-local aliases while preserving their relationships and all event order."""
    aliases = {}
    event_alias = {row[0]: f"event-{i}" for i, row in enumerate(events)}

    def normalize(data, key=None):
        if isinstance(data, dict):
            return {k: normalize(data[k], k) for k in sorted(data)}
        if isinstance(data, list):
            return [normalize(x) for x in data]
        if isinstance(data, str):
            if key == "for" and data in event_alias:
                return event_alias[data]
            return WITHIN_RUN_IDS.sub(lambda m: aliases.setdefault(m[0], f"{m[0].split('-')[0]}-{len(aliases)}"), data)
        return data

    return sha256(json.dumps([[role, normalize(body)] for _, role, body in events], ensure_ascii=False,
                             separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def check_receipts(events):
    actions = {eid: (i, d) for i, (eid, role, d) in enumerate(events) if role == "call"}
    assert len({row[0] for row in events}) == len(events)
    bound = set()
    for i, (_, role, d) in enumerate(events):
        if role != "tool":
            continue
        call_offset, call = actions[d["for"]]
        assert d["for"] not in bound and call_offset < i and call["name"] == d["name"] and call["id"] == d["id"]
        bound.add(d["for"])
    return len(actions), len(bound)


def collect(task, role, exposure):
    directory = "query" if role == "Q1" else "support"
    base = HERE / "intake" / directory / task["opaque_task"]
    lock_path = base / f"{role}.lock.json"
    summary = local_lock(lock_path)
    row = task["roles"][role]
    source = summary["source_binding"]["messages"]
    assert summary["exposure_sha256"] == exposure and summary["role"] == role
    assert all(source[f] == row[f] for f in ("path", "git_blob", "bytes"))
    assert summary["source_binding"]["objective"]["git_blob"] == next(x["git_blob"] for x in task["public_definition_directory_entries"]
                                                                      if x["path"].endswith("/description.md"))
    if summary["status"] != "ready":
        return {"status": summary["status"], "raw_bytes": source["bytes"]}, [lock_path], []
    supplemental = HERE / "intake" / "supplement" / directory / task["opaque_task"] / f"{role}.lock.json"
    if supplemental.exists():
        attach = local_lock(supplemental)
        assert attach["original_per_role_lock_sha256"] == digest(lock_path) and attach["exposure_sha256"] == exposure
        active = supplemental.parent
        used = [lock_path, supplemental]
    else:
        active = base
        used = [lock_path]
    q = read(active / f"{role}.json")
    scope = read(active / f"{role}.scope.json")
    original_scope = read(base / f"{role}.scope.json")
    assert q["task"] == task["opaque_task"] and q["role"] == role and q["source_binding"] == summary["source_binding"]
    c, n = check_receipts(q["view"]["events"])
    assert c == scope["calls"] and n == scope["paired_receipts"] and c == n
    current = [(r["name"], r["input_scope_sha256"], r["visible_result_sha256"])
               for r in scope["pre_mutation_read_observations"] if not r["mcp_is_error"] and not r["native_error"]]
    return {"status": "ready", "supplemented": supplemental.exists(), "public_user_sha256": original_scope["published_user_text_sha256"],
            "actual_core_prompt_matches_harness": True, "visible_events": len(q["view"]["events"]),
            "normalized_path_sha256": observed_path_signature(q["view"]["events"]), "native_calls": c, "linked_receipts": n,
            "raw_bytes": source["bytes"], "base_projection_sha256": digest(base / f"{role}.json"),
            "active_view": str((active / f"{role}.json").relative_to(HERE)),
            "active_view_sha256": digest(active / f"{role}.json"), "post_known_write_readbacks": len(scope["post_all_known_mutations_read_observations"]),
            "unclassified_calls": scope["unknown_operation_classes"], "whole_state_attested": False}, used, current


def main():
    exposure = HERE / "exposure.lock.json"
    verify(exposure)
    plan = read(exposure)
    verifiers = HERE / "reference" / "definitions.lock.json"
    verify(verifiers)
    versions = read(verifiers)["tasks"]
    files = [exposure, verifiers, HERE / "check_intake.py"]
    counts, rows = Counter(), {}
    for task in plan["tasks"]:
        roles, views = {}, []
        for role in ("S1", "S2", "S3", "Q1"):
            summary, links, initial = collect(task, role, digest(exposure))
            roles[role] = summary
            files.extend(links)
            views.append(set(initial))
        ready = all(r["status"] == "ready" for r in roles.values())
        exact = ready and len({v["public_user_sha256"] for v in roles.values()}) == 1
        distinct = ready and len({r["normalized_path_sha256"] for r in roles.values()}) == 4
        shared = set.intersection(*views)
        v = versions[task["opaque_task"]]
        counts.update({"registered_tasks": 1, "four_roles_ready": ready, "all_four_paths_distinct": distinct,
                       "exact_full_user_message_all_four": exact, "exact_harness_core_all_four": ready,
                       "has_exact_common_prewrite_receipt": bool(shared), "scoped_query_readback": roles["Q1"].get("post_known_write_readbacks",0)>0,
                       "calls": sum(r.get("native_calls",0) for r in roles.values()),
                       "receipts": sum(r.get("linked_receipts",0) for r in roles.values()),
                       "distinct_source_message_bytes": sum(r.get("raw_bytes",0) for r in roles.values()),
                       "release_instruction_differs_from_actual_harness": v.get("instruction_matches_trimmed") is False})
        rows[task["opaque_task"]] = {"service": task["service"], "roles": roles, "four_ready": ready, "paths_distinct": distinct,
                                    "whole_user_message_equal": exact, "common_projected_prewrite_receipts": len(shared),
                                    "whole_runtime_state_equivalence": None, "definitions": {k: v for k,v in v.items() if k != "artifacts"}}
    out = HERE / "material.json"
    put(out, {"tasks": rows, "counts": dict(counts),
              "scope": "Exact source-role, prompt, trace and observation checks. The actual raw prompt was verified to begin with the pinned harness task. A matching read fingerprint proves only that visible projected read. No reference judgment or official result was read. All cases are already development-exposed."})
    put(HERE / "material.lock.json", {"files": bind([out, *files])})
    print("Intake", dict(counts), flush=True)


if __name__ == "__main__":
    main()
