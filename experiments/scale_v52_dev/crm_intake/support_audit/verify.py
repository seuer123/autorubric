"""Validate the locked archive evidence and matched task scopes offline."""
from collections import Counter
import json
import binding
import native

HERE = native.HERE


def read(name):
    return json.loads((HERE / name).read_bytes())


def verify():
    reg, lane = binding.plan()
    manifest = read("manifest.json")
    scope = read("scope_comparison.json")
    seal = read("delivery.lock.json")
    assert seal["registration_sha256"] == manifest["registration_sha256"] == binding.PIN
    for path, h in seal["files"].items():
        assert native.sha((HERE / path).read_bytes()) == h
    assert manifest["assignment_sha256"] == native.sha(
        (binding.ROOT / "assignments/support.json").read_bytes()
    )
    assigned = {(a["task"], a["slot"]): a for a in lane["rows"]}
    rows = {(r["task"], r["slot"]): r for r in manifest["rows"]}
    assert len(manifest["rows"]) == len(rows) == 12 and set(assigned) == set(rows)
    assert scope["source_writer_git_blob"] == reg["writer_source"]["git_blob"]
    for k, r in rows.items():
        src = assigned[k]["source"]
        assert (
            src["blob"] == r["source_git_blob"]
            and src["bytes"] == r["source_bytes"]
            and src["model"] == r["model"]
            and src["run"] == r["run"]
        )
        ev = {e["event"]: e for e in r["events"]}
        assert len(ev) == len(r["events"])
        assert all(e["event"] == f"e{e['message_index']:03}" for e in ev.values())
        c = r["calls"]
        assert len({x["call"] for x in c}) == len(c) == r["native_calls"]
        have_receipts = {x["receipt"] for x in c if x["receipt"] is not None}
        assert len(have_receipts) == r["paired_receipts"] and r[
            "native_tool_responses"
        ] == sum(e["actor"] == "tool" for e in ev.values())
        assert all(
            ev[x["receipt"]]["call"] == x["call"]
            and ev[x["receipt"]]["message_index"]
            > ev[x["call"].split(".")[0]]["message_index"]
            for x in c
            if x["receipt"] is not None
        )
        turns = r["delivered_users"]
        assert [u["sha256"] for u in turns] == r["delivered_user_sha256s"] and all(
            ev[u["event"]]["actor"] == "user" for u in turns
        )
        assert (
            r["opening_user_sha256"]
            == turns[0]["sha256"]
            == r["public_task_prompt_sha256"]
        )
        if r["final_matches_terminal_delivered_assistant"]:
            assert (
                ev[r["final_reply_visible_at"]] == r["events"][-1]
                and r["events"][-1]["actor"] == "assistant"
            )
        z = next(a for a in scope["tasks"][str(k[0])] if a["slot"] == k[1])
        assert z["delivered_user_sha256s"] == r["delivered_user_sha256s"]
    for task in manifest["tasks"]:
        group = [v for (t, s), v in rows.items() if t == task["task"]]
        assert len(group) == 3
        assert task["unique_followup_sequences"] == len(
            {tuple(x["delivered_user_sha256s"][1:]) for x in group}
        )
        assert task["distinct_operation_argument_sequences"] == len(
            {x["arguments_sequence_sha256"] for x in group}
        )
    return {
        "tasks": 4,
        "support_roles": len(rows),
        "native_calls": sum(r["native_calls"] for r in rows.values()),
        "paired_receipts": sum(r["paired_receipts"] for r in rows.values()),
        "complete_final_reply_records": sum(
            r["final_matches_terminal_delivered_assistant"] for r in rows.values()
        ),
    }


if __name__ == "__main__":
    print(json.dumps(verify()))
