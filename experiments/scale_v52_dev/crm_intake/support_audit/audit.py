"""Static 12-Support transcript inventory. No off-roster body or simulated action is evaluated."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import re
import sys
import time
import binding
import native

KINDS = {
    "Account",
    "Contact",
    "Opportunity",
    "Task",
    "Call",
    "User",
    "Lead",
    "Case",
    "Campaign",
    "Event",
    "Note",
}
WRITE = {"create_record", "update_record", "delete_record", "upsert_record"}
KEYWORDS = (
    "amount",
    "close date",
    "stage",
    "owner",
    "exception",
    "instead",
    "actually",
    "update",
    "reassign",
    "move",
    "assign",
    "confirm",
    "change",
    "priority",
    "task",
    "deal",
    "stalled",
    "summary",
    "phone",
    "email",
    "leave",
    "exclude",
    "only",
    "note",
    "yes",
    "no",
    "hold",
    "list",
    "cancel",
    "follow up",
    "price",
    "due",
    "date",
)


def canonical(data):
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


def fingerprint(data):
    return native.sha(canonical(data))


def tags(text):
    return [k for k in KEYWORDS if re.search(r"\b" + re.escape(k) + r"\b", text, re.I)]


def run_one(job):
    reg, row, opening = job
    loc = row["source"]
    t = row["task"]
    slot = row["slot"]
    raw = native.fetch(reg["repo"], reg["revision"], loc)
    identity, events, final = native.public_events(raw)
    assert (
        identity["model"].replace("/", "_") == loc["model"]
        and identity["task"] == t
        and identity["run"] == loc["run"]
    )
    turns = []
    by_id = {}
    pending = {}
    call_rows = []
    event_index = []
    ops = []
    actions = []
    unpaired = []
    reuse = Counter()
    receipts = 0
    for e in events:
        event = f"e{e['index']:03d}"
        actor = e["role"]
        text = e.get("text") or ""
        node = {"event": event, "message_index": e["index"], "actor": actor}
        event_index.append(node)
        if actor == "user":
            turns.append(
                {
                    "event": event,
                    "sha256": native.sha(text.encode()),
                    "terms": tags(text),
                }
            )
        if actor == "assistant":
            node["has_public_text"] = bool(text.strip())
            node["has_native_calls"] = bool(e.get("calls"))
            if text.strip():
                node["terms"] = tags(text)
            for j, c in enumerate(e.get("calls", []), 1):
                cid = c["binding"]
                op = c["name"]
                assert re.fullmatch(r"[a-z][a-z0-9_]{0,60}", op)
                args = c["arguments"]
                kind = args.get("object") if isinstance(args, dict) else None
                kind = kind if kind in KINDS else None
                ref = event + f".c{j}"
                item = {
                    "call": ref,
                    "operation": op,
                    "object_type": kind,
                    "receipt": None,
                }
                call_rows.append(item)
                if cid in pending:
                    unpaired.append(pending[cid]["call"])
                reuse[cid] += 1
                pending[cid] = item
                ops.append((op, kind))
                actions.append((op, args))
        elif actor == "tool":
            receipts += 1
            cid = e.get("tool_call_id")
            if cid not in pending:
                unpaired.append(event)
                continue
            call = pending.pop(cid)
            call["receipt"] = event
            node["call"] = call["call"]
            try:
                result = json.loads(text)
            except (ValueError, TypeError):
                result = None
            state = "unclassified_text"
            if isinstance(result, list):
                state = "returned_list"
                node["record_count"] = len(result)
            elif isinstance(result, dict):
                state = "returned_object"
                if isinstance(result.get("success"), bool):
                    state = "success_true" if result["success"] else "success_false"
                elif any(k in result for k in ("error", "errorCode", "errors")):
                    state = "explicit_error_field"
                node["returned_id_present"] = bool(result.get("id") or result.get("Id"))
            elif re.match(r"^\s*(?:error|exception)\b", text, re.I):
                state = "native_error_text"
            node["receipt_type"] = state
            call["receipt_type"] = state
    unpaired.extend(x["call"] for x in pending.values())
    assert turns
    first = next(e["text"] for e in events if e["role"] == "user")
    final_event = events[-1]
    final_present = isinstance(final, str) and bool(final.strip())
    last_equal = (
        final_present
        and final_event["role"] == "assistant"
        and not final_event.get("calls")
        and final == final_event.get("text")
    )
    digest = native.sha(raw)
    return {
        "task": t,
        "slot": slot,
        "source_git_blob": loc["blob"],
        "source_sha256": digest,
        "source_bytes": len(raw),
        "provider": loc["model"].split("_", 1)[0],
        "model": loc["model"],
        "run": loc["run"],
        "opening_user_sha256": turns[0]["sha256"],
        "delivered_user_sha256s": [x["sha256"] for x in turns],
        "delivered_users": turns,
        "opening_exact_registered_public_string": first == opening,
        "opening_starts_with_registered_public_string": first.startswith(opening),
        "public_task_prompt_sha256": native.sha(opening.encode()),
        "native_calls": len(call_rows),
        "native_tool_responses": receipts,
        "paired_receipts": sum(x["receipt"] is not None for x in call_rows),
        "unpaired_event_ids": unpaired,
        "call_id_reuse_count": sum(n - 1 for n in reuse.values()),
        "write_calls": sum(x["operation"] in WRITE for x in call_rows),
        "write_success_true": sum(
            x["operation"] in WRITE and x.get("receipt_type") == "success_true"
            for x in call_rows
        ),
        "operation_object_sequence_sha256": fingerprint(ops),
        "arguments_sequence_sha256": fingerprint(actions),
        "public_events_sha256": fingerprint(events),
        "final_reply_present": final_present,
        "final_matches_terminal_delivered_assistant": bool(last_equal),
        "final_reply_visible_at": f"e{final_event['index']:03d}"
        if last_equal
        else None,
        "final_reply_terms": tags(final) if final_present else [],
        "final_reply_sha256": native.sha(final.encode()) if final_present else None,
        "events": event_index,
        "calls": call_rows,
        "scope_validity": {
            "opening_bound": first == opening,
            "followups": "Only messages actually appended with role=user are counted. Unsent branches and hypothetical requirements remain unobserved.",
            "receipt_link": "direct native tool_call_id to preceding assistant call; an unpaired event retains its address",
            "terminal_report": "Exact last delivered assistant message and archived final_reply are compared. This proves preservation of the outward report; substantive coverage and business success require separate adjudication.",
        },
    }


def summarize(rows):
    result = []
    for task in binding.TASKS:
        group = [r for r in rows if r["task"] == task]
        assert len(group) == 3
        seq = [r["delivered_user_sha256s"][1:] for r in group]
        bodies = [set(s) for s in seq]
        ordered = {tuple(s) for s in seq}
        sets = {frozenset(s) for s in seq}
        result.append(
            {
                "task": task,
                "opening_texts": len({r["opening_user_sha256"] for r in group}),
                "all_public_openings_exact": all(
                    r["opening_exact_registered_public_string"] for r in group
                ),
                "different_source_models": len({r["model"] for r in group}),
                "different_source_providers": len({r["provider"] for r in group}),
                "followup_counts_by_slot": {
                    r["slot"]: len(r["delivered_user_sha256s"]) - 1 for r in group
                },
                "unique_followup_sequences": len(ordered),
                "unique_followup_unordered_text_sets": len(sets),
                "same_followup_text_set_different_order_pair_count": sum(
                    set(seq[i]) == set(seq[j])
                    and seq[i] != seq[j]
                    and Counter(seq[i]) == Counter(seq[j])
                    for i in range(3)
                    for j in range(i + 1, 3)
                ),
                "shared_exact_followup_bodies_all_three": len(
                    set.intersection(*bodies)
                ),
                "factual_scope_identity": "Same opening plus delivered follow-up identity only. Different wording alone cannot prove different business targets.",
                "distinct_visible_histories": len(
                    {r["public_events_sha256"] for r in group}
                ),
                "distinct_operation_object_sequences": len(
                    {r["operation_object_sequence_sha256"] for r in group}
                ),
                "distinct_operation_argument_sequences": len(
                    {r["arguments_sequence_sha256"] for r in group}
                ),
                "complete_archived_terminal_reports": sum(
                    r["final_matches_terminal_delivered_assistant"] for r in group
                ),
                "native_calls": sum(r["native_calls"] for r in group),
                "paired_receipts": sum(r["paired_receipts"] for r in group),
                "writes": sum(r["write_calls"] for r in group),
            }
        )
    return result


def main():
    reg, lane = binding.plan()
    openings, public_size = binding.prompts(reg, lane)
    with ThreadPoolExecutor(max_workers=3) as ex:
        rows = list(
            ex.map(run_one, [(reg, r, openings[r["task"]]) for r in lane["rows"]])
        )
    obj = {
        "registration_sha256": binding.PIN,
        "assignment_sha256": native.sha(
            (binding.ROOT / "assignments/support.json").read_bytes()
        ),
        "public_definition_git_blob": reg["source_for_public_prompt"]["git_blob"],
        "public_definition_bytes": public_size,
        "rows": rows,
        "tasks": summarize(rows),
        "total_archive_bytes": sum(r["source_bytes"] for r in rows),
        "query_bodies": 0,
        "simulator_runs": 0,
        "external_service_actions": 0,
        "model_calls": 0,
        "restrictions": "No other episodes, undelivered scripts, system or reasoning fields, state snapshots, grading fields or per-run verdicts were decoded.",
    }
    out = (
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode()
    path = native.HERE / "manifest.json"
    if path.exists():
        assert path.read_bytes() == out
    else:
        path.write_bytes(out)
    print(json.dumps(obj["tasks"], indent=2))


if __name__ == "__main__":
    main()
