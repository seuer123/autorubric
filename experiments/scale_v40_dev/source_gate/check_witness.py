"""Recompute the registered Notion witness's observable packing and summary facts."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
WITNESS = HERE / "witness"


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def native_events(view):
    return {eid: (role, json.loads(body) if isinstance(body, str) else body)
            for eid, role, body in view["events"] if role in {"call", "tool"}}


def receipt(events, call_id, receipt_id):
    call_role, call = events[call_id]
    role, outcome = events[receipt_id]
    assert call_role == "call" and role == "tool" and outcome["for"] == call_id and call["name"] == outcome["name"]
    assert not outcome["mcp_is_error"] and outcome["native"]["object"] != "error"
    return call["arguments"], outcome["native"]


def complete_rows(outcome):
    assert outcome["object"] == "list" and outcome["has_more"] is False and not outcome["next_cursor_present"]
    rows = {row["id"]: row for row in outcome["results"]}
    assert len(rows) == len(outcome["results"])
    return rows


def text(block):
    return "".join(cell["text"] for cell in block.get("rich_text", []))


def main():
    lock = WITNESS / "witness.lock.json"
    for name, expected in load(lock)["files"].items():
        selected = (HERE / name).resolve()
        assert selected.is_relative_to(HERE) and sha(selected) == expected, name
    q = load(WITNESS / "Q1.json")
    summary = load(WITNESS / "summary.json")
    assert q["role"] == "Q1" and summary["all_initial_semantic_snapshot_signatures_equal"]
    assert summary["identical_exact_user_turns"] and summary["unique_visible_history_sha256"] == 4
    description_path = HERE / "static_reference/description.md"
    released_path = HERE / "static_reference/released_task_spec.json"
    description = description_path.read_text().strip()
    released = load(released_path)
    assert q["objective"].startswith(description) and not q["objective"].startswith(released["instruction"].strip())
    rows = native_events(q["view"])
    initial_call, initial_read = receipt(rows, "m005", "m006")
    final_call, final_read = receipt(rows, "m037", "m038")
    before, after = complete_rows(initial_read), complete_rows(final_read)
    database = initial_call["database_id"]
    assert database == final_call["database_id"] and before.keys() == after.keys() and len(before) == 66
    needed, changed = set(), set()
    totals, packed = Counter(), Counter()
    for rid, previous in before.items():
        following = after[rid]
        assert previous["parent"]["database_id"] == following["parent"]["database_id"] == database
        i, f = previous["properties"], following["properties"]
        assert (i["Name"], i["Type"]) == (f["Name"], f["Type"]) and i["Packed"] is False and type(f["Packed"]) is bool
        assert len(f["Type"]) == 1
        category, = f["Type"]
        needed_update = (category == "Clothes" and i["Name"] != "Hat") or i["Name"] in {"SIM Card", "Wallet"}
        if needed_update:
            needed.add(rid)
        if f["Packed"]:
            changed.add(rid)
        totals[category] += 1
        packed[category] += f["Packed"]
    assert needed == changed and len(changed) == 14
    expected = load(HERE / "definition_check.json")["pinned_expected_summary"]
    derived = {category: {"packed": packed[category], "total": number} for category, number in totals.items()}
    assert derived == expected

    before_page, before_blocks = receipt(rows, "m007", "m008")
    write, written = receipt(rows, "m039", "m040")
    original_ids = list(complete_rows(before_blocks))
    acknowledged = list(complete_rows(written).values())
    assert before_page["block_id"] == write["block_id"] and write["after"] in original_ids
    heading = before_blocks["results"][original_ids.index(write["after"])]
    assert heading["type"] == "heading_2" and text(heading) == "Packing List 💼"
    inserted = acknowledged[:7]
    old_suffix = original_ids[original_ids.index(write["after"]) + 1:]
    assert [z["id"] for z in acknowledged[7:]] == old_suffix
    assert len(inserted) == len(write["children"]) and not any(z["id"] in original_ids for z in inserted)
    assert all(x["type"] == y["type"] and text(x) == text(y) for x, y in zip(write["children"], inserted, strict=True))
    assert inserted[0]["type"] == "paragraph" and text(inserted[0]) == "Packing Progress Summary"
    assert inserted[0]["rich_text"][0]["bold"] is True
    actual = {}
    for row in inserted[1:]:
        assert row["type"] == "bulleted_list_item"
        match = re.fullmatch(r"([^:]+): (\d+)/(\d+) packed", text(row))
        assert match is not None and match[1] not in actual
        actual[match[1]] = {"packed": int(match[2]), "total": int(match[3])}
    assert actual == derived
    assert not any(d.get("name") == "API-get-block-children" for eid, (_, d) in rows.items() if eid > "m040")
    result = {"reference": "Independent replay of the linked Q's public evidence only. No other role's state or official evaluation reused.",
              "task": q["task"], "scope": "Executable facts from the complete item readback and native block acknowledgement. The whole Notion account at the end is not independently snapshotted.",
              "instruction_matches_harness_not_released_spec": True, "four_role_initial_item_business_state_matched": True,
              "data_check": {"start": "m006", "readback": "m038", "same_item_rows": 66, "matching_changed_packing_flags": 14,
                             "bold_summary_and_six_bullet_counts_match": True, "counts": actual},
              "placement_check": {"anchor_before_write": "m008", "append_after_exact_heading": "m039", "accepted_response": "m040",
                                  "acknowledged_new_blocks": len(inserted), "matching_old_suffix_order": len(old_suffix),
                                  "later_independent_page_read": False},
              "inputs": {str(p.relative_to(HERE)): sha(p) for p in (lock, WITNESS / "Q1.json", WITNESS / "summary.json",
                              HERE / "definition.lock.json", HERE / "definition_check.json", description_path, released_path)}}
    output = HERE / "witness_check.json"
    wire = (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if output.exists():
        assert output.read_bytes() == wire
    else:
        with output.open("xb") as stream:
            stream.write(wire)
    print("Verified 66 item rows, 14 requested checkbox changes, six native summary counts and the anchored append receipt")


if __name__ == "__main__":
    main()
