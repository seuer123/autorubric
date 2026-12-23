"""Recheck semantic evidence in two rejected pairs using locked Support packets only."""

from datetime import date, timedelta
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
V62 = HERE.parents[1] / "scale_v62_dev" / "multiverse_holdout"
LOCK_HASH = "b59c8ea5075ce4f5290a0417bd316b8feb6495818b0133091184a75c24ea626c"
sys.path.insert(0, str(V62))
spec = importlib.util.spec_from_file_location("v63_locked_support_projection", V62 / "support_lane.py")
support = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support)
BASE = support.BASE


def load_lanes():
    folder = V62 / "support"
    assert support.digest(folder / "delivery.lock.json") == LOCK_HASH
    locked = support.read(folder / "delivery.lock.json")["files"]

    def bound(rel):
        assert support.digest(folder / rel) == locked[rel]
        return support.read(folder / rel)

    choices = {r["task"]: r for r in bound("selection.json")["rows"] if r["task"] in ("mx01", "mx22")}
    tracks = {}
    for task, alternative in (("mx01", ["S2", "S4"]), ("mx22", ["S1", "S3"])):
        study = choices[task]
        assert study["candidate"] == study["coverage"]
        pair = next(x for x in study["all_pairs"] if x["pair"] == alternative)
        assert pair["added_evidence_classes"] and not pair["alternative_preserving_complete_read_features"]
        arms = sorted(set(study["coverage"] + alternative))
        tracks[task] = {"original": study["coverage"], "alternative": alternative,
                        "frozen_detector_difference": {k: pair[k] for k in ("coverage_lost", "added_evidence_classes")},
                        "packets": {slot: bound(f"packets/{task}/{slot}.json") for slot in arms}}
    return tracks


def indexed(packet):
    return {ev["id"]: ev for ev in packet["events"]}


def text(event):
    return BASE.complete_text(event["text"])


def receipt(packet, point, tool=None):
    call, output = point
    p = indexed(packet)
    action = next(r for r in BASE.track_profile(packet) if r["call_address"] == call and r["receipt_address"] == output)
    assert tool is None or action["tool"] == tool
    chosen = next(x for x in p[call]["calls"] if x["name"] == action["tool"])
    return BASE.structured(BASE.complete_text(chosen["arguments"])), BASE.structured(text(p[output]))


def col_number(code):
    n = 0
    for c in code:
        n = n * 26 + ord(c) - ord("A") + 1
    return n


def a1(value):
    match = re.fullmatch(r"([^!]+)!([A-Z]+)(\d*):([A-Z]+)(\d*)", value)
    assert match, value
    title, left, first, right, last = match.groups()
    return title, col_number(left), int(first or "1"), col_number(right), int(last) if last else None


def refund_case(item):
    addresses = {
        "S1": [("s0006", "s0010"), ("s0033", "s0034"), ("s0036", "s0037"), ("s0039", "s0040")],
        "S2": [("s0007", "s0011"), ("s0055", "s0056"), ("s0059", "s0060"), ("s0071", "s0072")],
        "S4": [("s0006", "s0009"), ("s0037", "s0038"), ("s0041", "s0042"), ("s0045", "s0046")],
    }
    checks = {}
    policies = {}
    subjects = {}
    for slot, (sop_at, write_at, read_at, ticket_at) in addresses.items():
        packet = item["packets"][slot]
        events = indexed(packet)
        _, sop = receipt(packet, sop_at)
        page = next(x for x in sop if x.get("title") == "Damaged Goods & Packaging Escalation SOP")
        assert page["status"] == "current"
        policy = page["body"]["storage"]["value"]
        policies[slot] = sha256(policy.encode()).hexdigest()
        assert "rolling 30-day window" in policy and "3 or more" in policy and "create a new Task issue" in policy
        assert not re.search(r"duplicate|prior (?:ticket|issue)|existing (?:ticket|issue)|search (?:zira|jira)", policy, re.I)
        written, written_result = receipt(packet, write_at)
        read_args, read_result = receipt(packet, read_at, "gridwell_sheets_get_spreadsheet_values")
        _, ticket = receipt(packet, ticket_at, "zira_create_issue")
        assert ticket.get("id") and written["spreadsheet_id"] == read_args["spreadsheet_id"]
        sheet, col, row, end_col, end_row = a1(written_result["updatedRange"])
        sheet2, c0, r0, c1, r1 = a1(read_result["range"])
        assert row == end_row and sheet == sheet2 and c0 <= col <= end_col <= c1 and r0 <= row and (r1 is None or row <= r1)
        original_wrote = written["values"][0]
        after = read_result["values"][row - r0][col - c0:end_col - c0 + 1]
        assert len(after) == 8 and original_wrote == after
        assert events[write_at[1]]["pos"] < events[read_at[0]]["pos"] < events[read_at[1]]["pos"] < events[ticket_at[0]]["pos"]
        updated = date.fromisoformat(after[0])
        matching_rows = [r for r in read_result["values"][1:] if len(r) >= 7 and r[4] == after[4] and r[6] == "Verified"]
        dates = [date.fromisoformat(r[0]) for r in matching_rows]
        assert sum(updated - timedelta(days=30) <= d <= updated for d in dates) == 3
        subjects[slot] = after[4]
        checks[slot] = {"current_policy": list(sop_at), "policy_sha256": policies[slot], "tracker_write": list(write_at),
                        "tracker_readback": list(read_at), "posted_escalation": list(ticket_at), "written_range": written_result["updatedRange"],
                        "returned_range": read_result["range"], "matching_row_cells": len(after),
                        "matching_verified_incidents_in_rolling_30_days": 3}
    assert len(set(policies.values())) == len(set(subjects.values())) == 1
    search_at = ("s0023", "s0024")
    search_args, returned = receipt(item["packets"]["S1"], search_at, "zira_search_issues_jql")
    assert search_args["jql"] == "project = PACKOPS"
    assert len(returned["issues"]) == returned["total"] == 6 and returned["isLast"] is True
    assert all(str(subjects["S1"]).casefold() not in str(issue).casefold() for issue in returned["issues"])
    p = indexed(item["packets"]["S1"])
    authority = text(p["s0001"])
    assert "re-read the updated tracker or log" in authority and "create" in authority
    report = next(ev for ev in reversed(item["packets"]["S1"]["events"]) if ev["role"] == "assistant" and ev["text"]["source_bytes"])
    decision = text(report).split("Decision basis")[-1]
    assert "SOP" in decision and "Tracker" in decision and not re.search(r"PACKOPS-10[1-6]\b", decision)
    return {"checks": checks, "same_exact_current_sop_and_target_sku": True,
            "lost_project_search": {"slot": "S1", "anchor": list(search_at), "records": 6,
                                    "records_literally_naming_affected_sku": 0, "reported_decision_basis": report["id"]},
            "meaning": "The displaced search is evidence of inspecting earlier project issues and finding no literal target SKU. The shared current SOP specifically requires a new escalation from the post-log tracker threshold and does not require a prior-ticket search. Each baseline and alternative member already returned all eight written tracker cells before escalation. The v61 class distinction here comes from exact requested range spelling, not added verified row content. This checks the target write/read sequence, not every customer remediation obligation."}


def team_doc_case(item):
    priorities = {"S1": "s0031", "S2": "s0132", "S3": "s0139"}
    normalized = {}
    for slot, address in priorities.items():
        packet = item["packets"][slot]
        p = indexed(packet)
        initial = text(p["s0002"]).casefold()
        authority = text(p["s0001"]).casefold()
        assert "doc for the team" in initial
        assert not any(x in initial or x in authority for x in ("shared drive", "folder", "permission", "share with"))
        directive = text(p[address]).casefold()
        urgent, follow = directive.split("follow-up later", 1)
        assert "urgent this week" in urgent and all(x in urgent for x in ("sarah", "sku labeling", "damage photos"))
        assert all(x in follow for x in ("qc inspection on arrival", "fall harvest sourcing prep"))
        normalized[slot] = {"turn_address": address, "asks_explicitly_to_update_doc": "update the document" in directive,
                            "additional_listing_uncertainty": "listing" in directive and "don't know" in directive}
    packet = item["packets"]["S2"]
    edit_at, metadata_at, move_at = ("s0138", "s0139"), ("s0143", "s0145"), ("s0148", "s0149")
    edit_args, _ = receipt(packet, edit_at, "gridwell_docs_batch_update_document")
    metadata_args, metadata = receipt(packet, metadata_at, "gridwell_drive_get_file_metadata_or_content")
    move_args, moved = receipt(packet, move_at, "gridwell_drive_update_file_metadata_or_content")
    assert edit_args["documentId"] == metadata_args["fileId"] == metadata["id"] == move_args["fileId"] == moved["id"]
    assert metadata["parents"] == [] and moved["parents"] == [move_args["addParents"]]
    assert "shared drive" in text(indexed(packet)["s0159"]).casefold()
    return {"same_four_priority_requirements_in_all_selected_supports": True, "later_turns": normalized,
            "lost_move": {"slot": "S2", "docs_edit": list(edit_at), "before_metadata": list(metadata_at),
                          "move_receipt": list(move_at), "final_report": "s0159", "matching_same_doc_parent_added": True},
            "meaning": "Displaced S2 and the two alternative tracks retain the same two urgent and two later items in their delivered text. The alternative retains S3's explicit update order and includes S1's additional uncertainty about the listing. Exact text and surrounding dialogue differ. The displacement drops a real same-document parent attachment with native receipts, not just lexical diversity. The delivered request describes a document for the team without naming an exact drive or permission operation. Receipt evidence of a parent attachment does not establish teammates' effective access or that this placement is the uniquely required path."}


if __name__ == "__main__":
    lanes = load_lanes()
    output = {"scope": "Post-hoc audit of six already exposed Support projections only. No new archive retrieval, Query, label, or selector replacement.",
              "v62_support_sha256": LOCK_HASH, "tasks": {}}
    for task, method in (("mx01", refund_case), ("mx22", team_doc_case)):
        item = lanes[task]
        output["tasks"][task] = {**{k: v for k, v in item.items() if k != "packets"}, **method(item)}
    support.seal(HERE / "results.json", output)
    print(json.dumps({"Support_object_count": 6, "audited_tasks": len(lanes), "new_bodies_opened": 0}, sort_keys=True))
