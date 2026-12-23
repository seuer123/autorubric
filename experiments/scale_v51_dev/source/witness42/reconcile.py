"""Bind the independently sealed CRM Support and Query findings without opening source bodies."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(path):
    for name, expected in read(path)["files"].items():
        item = (path.parent / name).resolve()
        require(item.is_relative_to(HERE) and digest(item) == expected, f"Frozen dependency differs: {name}")


def save(path, obj):
    content = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if path.is_file():
        require(path.read_text() == content, f"Reconciled file changed: {path.name}")
    else:
        path.write_text(content)


def main():
    registry = HERE / "registration.lock.json"
    s_lock = HERE / "support_audit/delivery.lock.json"
    q_lock = HERE / "query_delivery.lock.json"
    for path in (registry, s_lock, q_lock):
        verify(path)
    registration = read(HERE / "registration.json")
    support = read(HERE / "support_audit/result.json")
    query = read(HERE / "query_evidence.json")
    ref = read(HERE / "reference.json")
    require(support["registration_sha256"] == ref["source_registration_sha256"] == digest(registry),
            "Roles are from different preregistrations")
    require(query["role"] == ref["role"] == "Q1" and query["git_blob"] == registration["roles"]["Q1"]["blob"],
            "Wrong independently assessed Query")
    require({s["slot"] for s in support["rows"]} == {"S1", "S2", "S3"}, "Missing history role")
    for s in support["rows"]:
        registered = registration["roles"][s["slot"]]
        require((s["source_git_blob"], s["model"], s["archive_bytes"]) ==
                (registered["blob"], registered["model"], registered["bytes"]), "Wrong historical source")
        require(s["opening_user_sha256"] == query["public_user_sha256"], "Full opening instruction differs")
    roles = registration["roles"]
    require(len({r["blob"] for r in roles.values()}) == len({r["model"] for r in roles.values()}) == 4
            and support["public_task_body_prefix_sha256"] == query["public_prompt_core_sha256"],
            "Candidate identity or fixed instruction mismatch")
    require(len(ref["rows"]) == 2 and {r["endpoint"] for r in ref["rows"]} == {"D", "R"}, "Reference grid differs")
    data = {
        "scope": "One office-tool development witness, with four model roles across three providers. No efficacy study.",
        "same_complete_public_instruction": True, "same_runtime_initial_state_across_roles_verified": False,
        "support_count": len(support["rows"]), "distinct_support_sequences": support["distinct_call_sequences"],
        "support_calls_with_receipts": sum(s["paired_receipts"] for s in support["rows"]),
        "query_calls_with_receipts": query["native_receipts"], "query_committed_objects": len(query["committed_new_objects"]),
        "query_existing_objects_verified_unchanged": sum(r["count"] for r in query["scoped_existing"].values() if r["all_unchanged"]),
        "reference": {r["endpoint"]: {"state": r["state"], "strength": r["strength"],
                                      "without_archived_clock": r["without_archived_clock"]} for r in ref["rows"]},
        "model_calls": 0,
    }
    save(HERE / "summary.json", data)
    files = (registry, s_lock, q_lock, Path(__file__), HERE / "summary.json")
    save(HERE / "summary.lock.json", {"files": {str(f.relative_to(HERE)): digest(f) for f in files}})
    print(digest(HERE / "summary.lock.json"), data, flush=True)


if __name__ == "__main__":
    main()
