"""Join the three sealed lanes and report evidence sufficiency on the fixed roster."""

from collections import Counter
from hashlib import sha256
import json
from math import ceil, log
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
REGISTRATION = "cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4"
ROLE_NAMES = ("S1", "S2", "S3", "Q1")
ENDPOINTS = ("task_completion", "reports")
READERS = ("reader_a", "reader_b")


def check(test, note):
    if not test:
        raise ValueError(note)


def read(path):
    return json.loads(path.read_bytes())


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, payload):
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists():
        check(path.read_bytes() == encoded, f"Frozen output differs: {path.name}")
    else:
        path.write_bytes(encoded)


def verify_lock(path):
    lock = read(path)
    check(isinstance(lock.get("files"), dict) and lock["files"], f"No subordinated files: {path.name}")
    verified = set()
    for name, expected in lock["files"].items():
        named = [resolved for root in (path.parent, HERE, REPO)
                 if (resolved := (root / name).resolve()).is_relative_to(REPO)]
        matches = {p for p in named if p.is_file() and hash_file(p) == expected}
        check(len(matches) == 1, f"Unbound or ambiguous {name} at {path}")
        verified.update(matches)
    return lock, verified


def read_stage(folder, result_name):
    lock = HERE / folder / "delivery.lock.json"
    file = lock.parent / result_name
    content, dependencies = verify_lock(lock)
    check(file in dependencies and content.get("registration_sha256") == REGISTRATION, f"Wrong registered lane: {folder}")
    data = read(file)
    check(data.get("registration_sha256", data.get("registration_lock_sha256")) == REGISTRATION, f"Wrong registration at {file}")
    return data, lock


def role(task, label, data):
    source = task["roles"][label]
    if data is None:
        return {"role": label, "provider": source["provider"], "source_verified": False, "failure": "role_missing"}
    check(data["source_git_blob"] == source["blob"], f"Unexpected Git object for {task['task']}/{label}")
    check(data["compressed_bytes"] == source["size"], f"Unexpected input size for {task['task']}/{label}")
    check(0 < data["decompressed_bytes"] <= 8 * 1024 * 1024, f"Unexpected expanded trace size for {task['task']}/{label}")
    check(isinstance(data["action_kinds"], list) and all(isinstance(v, str) for v in data["action_kinds"]), "Unrecognized native actions")
    return {"role": label, "provider": source["provider"], "source_verified": True,
            "source_git_blob": source["blob"], "compressed_bytes": source["size"], "decompressed_bytes": data["decompressed_bytes"],
            "prompt_digest": data["normalized_prompt_sha256"], "action_kinds": data["action_kinds"],
            "actions_paired": data["actions_paired"],
            "explicit_finish": data["explicit_finish"]}


def classify_task(task, support, q, reference):
    check(support["prompt_git_blob"] == task["prompt"]["blob"], "Wrong source prompt")
    by_role = {r["role"]: {**r, "actions_paired": r["all_observed_tool_actions_have_exactly_one_bound_nonempty_receipt"]}
               for r in support["verified_roles"]}
    check(len(by_role) == len(support["verified_roles"]) and set(by_role) <= {"S1", "S2", "S3"}, "Invalid Support roster")
    by_role["Q1"] = q
    roles = [role(task, label, by_role.get(label)) for label in ROLE_NAMES]
    ready = all(r["source_verified"] for r in roles)
    equal = ready and all(r["prompt_digest"] == support["normalized_prompt_sha256"] for r in roles)
    paired = ready and all(r["actions_paired"] for r in roles)
    finished = ready and all(r["explicit_finish"] for r in roles)
    sequences = ready and all(r["action_kinds"] for r in roles) and len({tuple(r["action_kinds"]) for r in roles}) == 4
    duplicate_concern = any("duplicate" in label or "similar" in label for label in support["pair_results"])
    structural = bool(equal and paired and sequences and not duplicate_concern)
    direct = {row["endpoint"]: row["state"] for row in reference if row["strength"] == "direct"}
    return {"task": task["task"], "family": task["family"], "reader": task["reader"], "roles": roles,
            "all_four_source_verified": ready, "all_four_same_captured_prompt": equal, "all_four_action_side_paired": paired,
            "all_four_explicit_finish": finished, "all_four_distinct_action_kind_sequences": bool(sequences),
            "support_duplicate_concern": duplicate_concern, "strict_structure_ready": structural,
            "strict_structure_with_all_finish": structural and finished,
            "whole_initial_state_certified": False, "reference": reference,
            "direct_violation_task": "violated" in direct.values(), "direct_satisfied_task": "satisfied" in direct.values(),
            "strict_structure_violation_task": structural and "violated" in direct.values(),
            "strict_structure_with_all_finish_violation_task": structural and finished and "violated" in direct.values(),
            "strict_structure_nonviolation_task": structural and any(s in ("satisfied", "not_applicable") for s in direct.values())}


def summarize(rows, registered):
    count_keys = ("all_four_source_verified", "all_four_same_captured_prompt", "all_four_action_side_paired",
                  "all_four_explicit_finish", "all_four_distinct_action_kind_sequences", "support_duplicate_concern", "strict_structure_ready",
                  "strict_structure_with_all_finish", "whole_initial_state_certified", "direct_violation_task", "direct_satisfied_task", "strict_structure_violation_task",
                  "strict_structure_with_all_finish_violation_task",
                  "strict_structure_nonviolation_task")
    known = {}
    for endpoint in ENDPOINTS:
        observations = [r for row in rows for r in row["reference"] if r["endpoint"] == endpoint]
        known[endpoint] = {"state_counts": dict(Counter(r["state"] for r in observations)),
                           "state_by_strength": {strength: dict(Counter(r["state"] for r in observations if r["strength"] == strength))
                                                 for strength in ("direct", "scope_sensitive", "unavailable")}}
    remaining_tac = registered["protected_office_title_keys"]
    mcp_path = HERE.parent / "scale_v41_dev" / "reserve_roles.json"
    mcp_lock, inventory_files = verify_lock(mcp_path.with_name("reserve_roles.lock.json"))
    check(mcp_path in inventory_files and mcp_lock["files"], "MCPMark inventory not bound")
    remaining_mcp = read(mcp_path)["summary"]["all_static_definition_fields_exact"]
    all_remaining = remaining_tac + remaining_mcp
    bound = 1 - 0.05 ** (1 / all_remaining)
    return {"registered_tasks": len(rows), "registered_roles": len(rows) * len(ROLE_NAMES),
            "verified_roles": sum(r["source_verified"] for item in rows for r in item["roles"]),
            "verified_role_compressed_bytes": sum(r.get("compressed_bytes", 0) for item in rows for r in item["roles"]),
            "verified_role_uncompressed_bytes": sum(r.get("decompressed_bytes", 0) for item in rows for r in item["roles"]),
            "retained_reference_positions": sum(len(t["reference"]) for t in rows), "counts_by_task": {key: sum(x[key] for x in rows) for key in count_keys},
            "reference_by_endpoint": known, "formal_sample_slots_opened": 0, "new_model_scores": 0,
            "size_sensitivity": {"remaining_TACTitleKeys": remaining_tac, "remaining_MCPMarkStaticMatchingKeys": remaining_mcp,
                                 "sum_of_conditional_identity_ceilings": all_remaining, "zero_discordance_1s_95_upper_if_all_are_independent_known_nonviolations": bound,
                                 "min_known_nonviolation_tasks_in_zero_discordance_case": ceil(log(0.05) / log(0.98)),
                                 "caveat": "This is the former exact zero-discordance guard, not a universal floor. The two sources' keys may not be poolable or independent, and a key is not a confirmed reference."}}


def reader_a(inputs, task):
    q = inputs["sources"][task["task"]]
    captured = {r["normalized_sha256"] for r in q["captured_task_prompt_digests"]}
    expected = q["published_prompt_normalized_sha256"]
    proof = q["source"]["Q1"]
    check(q["source"]["prompt"]["blob"] == task["prompt"]["blob"], "Wrong prompt object in reader A")
    return {"source_git_blob": proof["blob"], "compressed_bytes": proof["compressed_or_original_bytes"], "decompressed_bytes": proof["decoded_bytes"],
            "normalized_prompt_sha256": expected if captured == {expected} else None, "action_kinds": q["action_kinds"],
            "actions_paired": q["all_tools_locally_paired"],
            "explicit_finish": q["last_event_kind"] == "finish" and not q["last_event_is_observation"]}, q["event_ids"]


def reader_b(inputs, task):
    q = inputs["tasks"][task["task"]]
    check(q["prompt_git_blob"] == task["prompt"]["blob"], "Wrong prompt object in reader B")
    return {"source_git_blob": q["source_git_blob"], "compressed_bytes": q["compressed_bytes"], "decompressed_bytes": q["decompressed_bytes"],
            "normalized_prompt_sha256": q["normalized_prompt_sha256"] if q["public_prompt_readback_all_lines"] else None, "action_kinds": q["action_kinds"],
            "actions_paired": q["all_tools_locally_paired"],
            "explicit_finish": q["explicit_finish"]}, q["event_ids"]


def report():
    registration = HERE / "registration.lock.json"
    check(hash_file(registration) == REGISTRATION, "Unexpected roster")
    registered, _ = verify_lock(registration)
    manifest = read(HERE / "manifest.json")
    spec = manifest["endpoint_policy"]
    check(registered["registered_tasks"] == len(manifest["tasks"]) == 12, "Roster count mismatch")
    data, support_lock = read_stage("support", "summary.json")
    support = {r["task"]: r for r in data["rows"]}
    check(len(support) == len(data["rows"]) == 12, "Missing or duplicate Support row")
    lane = {r: read_stage(r, "reference.json") for r in READERS}
    references = {}
    for shard, (payload, _) in lane.items():
        for row in payload["rows"]:
            key = (row["task"], row["endpoint"])
            check(row["task"] in manifest["task_partition"][shard] and key not in references, "Reference role or duplication mismatch")
            check(row["state"] in spec["states"] and row["strength"] in spec["strength"], "Unknown state or proof strength")
            check(row["query"] == "Q1" and bool(row["reason"]), "Invalid reference row")
            references[key] = row
    check(len(references) == 24, "Every task must retain both adjudication positions")
    out = []
    for task in manifest["tasks"]:
        title = task["task"]
        read_q = reader_a if task["reader"] == "reader_a" else reader_b
        q, event_ids = read_q(lane[task["reader"]][0], task)
        judgments = [references[(title, endpoint)] for endpoint in ENDPOINTS]
        for row in judgments:
            check(set(row["witness_events"]) <= set(event_ids), f"Reference cited an unknown event: {title}")
            check(row.get("source_git_blob", task["roles"]["Q1"]["blob"]) == task["roles"]["Q1"]["blob"], "Reference changed its Query source")
        out.append(classify_task(task, support[title], q, judgments))
    sensitivity_path = HERE / "reader_a" / "terminal_sensitivity.json"
    sensitivity = read(sensitivity_path)
    check(sensitivity["original_delivery_lock_sha256"] == hash_file(lane["reader_a"][1]), "Terminal sensitivity changed the original Reference A")
    alternatives = []
    for option in sensitivity["rows"]:
        primary = references[(option["task"], "reports")]["state"]
        check(primary == option["sealed_report_state"], "Terminal sensitivity does not match the frozen row")
        if option["whole_task_completion_counts"] != primary:
            alternatives.append({"task": option["task"], "endpoint": "reports", "primary": primary, "alternative": option["whole_task_completion_counts"]})
    check(len(alternatives) == sensitivity["changed_if_whole_task_completion_assertion_is_scored"], "Unexpected alternative label count")
    input_locks = [registration, HERE / "design.lock.json", support_lock, *(v[1] for v in lane.values()), sensitivity_path,
                   HERE.parent / "scale_v41_dev" / "reserve_roles.lock.json"]
    joined = HERE / "admission.json"
    save(joined, {"registration_sha256": REGISTRATION, "scope": "Fixed 12-task development admission; no new estimates of method effect.",
                  "summary": summarize(out, registered), "sensitivity_if_generic_completion_claim_covers_all_obligations": alternatives, "tasks": out})
    save(HERE / "delivery.lock.json", {"registration_sha256": REGISTRATION,
         "files": {str(p.relative_to(REPO)): hash_file(p) for p in [Path(__file__).resolve(), HERE / "admission_plan.md", joined, *input_locks]}})
    print(json.dumps(read(joined)["summary"], ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    report()
