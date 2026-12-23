"""Summarise the four visible Support paths per registered task without opening archives."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import re
import build

HERE = Path(__file__).resolve().parent
WORD = re.compile(r"\w+", re.UNICODE)
ERROR_TEXT = re.compile(
    r"^\s*(?:error|exception|failed|failure|permission denied|access denied|invalid)\b",
    re.I,
)
WRITE = {
    "create_record",
    "update_record",
    "delete_record",
    "merge_records",
    "upsert_record",
}


def digest(obj):
    return build.h(
        json.dumps(
            obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    )


def normalize(text):
    return " ".join(WORD.findall(text.casefold()))


def receipt(obj):
    if isinstance(obj, dict):
        if obj.get("success") is False:
            return "explicit_success_false"
        if obj.get("error") or obj.get("errorCode") or obj.get("errors"):
            return "native_error_field"
        if obj.get("success") is True:
            return "explicit_success_true"
        return "structured_object"
    if isinstance(obj, list):
        return "list"
    if isinstance(obj, str) and ERROR_TEXT.search(obj):
        return "explicit_error_text"
    return "other_native_response"


def history(row):
    packet = build.read(HERE / row["packet"])
    events = packet["view"]["events"]
    calls = []
    shapes = []
    sequence = []
    positions = {}
    outcomes = Counter()
    spoken = []
    turns = []
    for eid, actor, body in events:
        if actor == "user":
            spoken.append(body)
            turns.append(eid)
        elif actor == "assistant" and isinstance(body, dict):
            for c in body["calls"]:
                op = c["name"]
                args = c["args"]
                kind = args.get("object", args.get("object_name"))
                shape = (op, kind if isinstance(kind, str) else None)
                shapes.append(shape)
                calls.append([op, args])
                positions[c["id"]] = shape
                sequence.append(("call", *shape))
        elif actor == "tool":
            shape = positions.get(body["call_id"], ("unpaired", None))
            state = receipt(body["result"])
            outcomes[state] += 1
            sequence.append(("receipt", *shape, state))
    assert len(calls) == row["calls"] and len(spoken) == len(
        row["delivered_user_sha256s"]
    )
    return {
        "slot": row["slot"],
        "runtime_date": row["runtime_date"],
        "opening_raw_sha256": row["opening_user_sha256"],
        "opening_projected_sha256": row["redacted_objective_sha256"],
        "user_turn_addresses": turns,
        "followup_raw_sha256s": row["delivered_user_sha256s"][1:],
        "normalized_masked_followup_sequence": digest(
            [normalize(x) for x in spoken[1:]]
        ),
        "operation_sequence": digest([op for op, _ in shapes]),
        "operation_object_type_sequence": digest(shapes),
        "operation_argument_sequence": digest(calls),
        "operation_and_receipt_shape_sequence": digest(sequence),
        "operation_counts": dict(Counter(op for op, _ in shapes)),
        "public_receipt_kinds": dict(outcomes),
        "writes": sum(op in WRITE for op, _ in shapes),
        "calls": len(calls),
        "native_call_receipts_paired": row["paired_receipts"],
        "terminal_reply_matches": row["final_reply_matches_last_delivered_assistant"],
        "source_bytes": row["source_bytes"],
        "packet_bytes": row["compact_bytes"],
    }


def snapshot():
    lane, _, _ = build.registration()
    m = build.read(HERE / "manifest.json")
    strata = {r["task"]: r["stratum"] for r in lane["rows"]}
    groups = []
    for task in sorted(strata):
        allrows = [r for r in m["rows"] if r["task"] == task]
        roles = [history(r) for r in allrows if r["status"] == "ready"]
        counts = Counter()
        for r in roles:
            counts.update(r["public_receipt_kinds"])
        groups.append(
            {
                "task": task,
                "stratum": strata[task],
                "ready": len(roles),
                "missing_slots": [r["slot"] for r in allrows if r["status"] != "ready"],
                "distinct_openings_exact": len(
                    {r["opening_raw_sha256"] for r in roles}
                ),
                "distinct_openings_masked": len(
                    {r["opening_projected_sha256"] for r in roles}
                ),
                "actual_user_turns_in_slot_order": [
                    len(r["user_turn_addresses"]) for r in roles
                ],
                "distinct_delivered_followup_sequences_exact": len(
                    {tuple(r["followup_raw_sha256s"]) for r in roles}
                ),
                "distinct_delivered_followup_sequences_normalized_masked": len(
                    {r["normalized_masked_followup_sequence"] for r in roles}
                ),
                "distinct_operation_sequences": len(
                    {r["operation_sequence"] for r in roles}
                ),
                "distinct_operation_object_sequences": len(
                    {r["operation_object_type_sequence"] for r in roles}
                ),
                "distinct_operation_argument_sequences": len(
                    {r["operation_argument_sequence"] for r in roles}
                ),
                "distinct_call_and_receipt_shape_sequences": len(
                    {r["operation_and_receipt_shape_sequence"] for r in roles}
                ),
                "reported_dates": sorted(
                    {r["runtime_date"] for r in roles if r["runtime_date"]}
                ),
                "roles_without_reported_date": [
                    r["slot"] for r in roles if r["runtime_date"] is None
                ],
                "source_bytes": sum(
                    r["source_bytes"] for r in allrows if "source_bytes" in r
                ),
                "projected_bytes": sum(r["packet_bytes"] for r in roles),
                "native_calls": sum(r["calls"] for r in roles),
                "paired_receipts": sum(r["native_call_receipts_paired"] for r in roles),
                "writes": sum(r["writes"] for r in roles),
                "receipt_types": dict(counts),
                "roles": roles,
            }
        )
    return {
        "registration_sha256": build.PIN,
        "material_manifest_sha256": build.h((HERE / "manifest.json").read_bytes()),
        "tasks": groups,
        "scope": "Distinct public user text sequences describe delivered behavior. They do not establish the intended hidden script or distinct business obligations. Exact arguments may differ only because object IDs change across runs. Public response shape and explicit fields do not certify the true backend state. Distinct models do not establish independent task families.",
    }


if __name__ == "__main__":
    data = snapshot()
    build.frozen(HERE / "scope.json", build.dump(data))
    print(
        [
            (
                r["task"],
                r["distinct_openings_exact"],
                r["distinct_delivered_followup_sequences_exact"],
                r["distinct_operation_sequences"],
                r["source_bytes"],
            )
            for r in data["tasks"]
        ]
    )
