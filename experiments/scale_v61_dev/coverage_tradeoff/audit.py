"""Post-hoc, Support-only tradeoff check on the already exposed MultiVerse histories."""

import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
V60 = HERE.parents[1] / "scale_v60_dev" / "multiverse_admission"
sys.path.insert(0, str(V60))
import support_lane as base
from shared import digest, read, seal


# These six schema families were selected from action/argument names in the
# already exposed development histories. Every write and unknown verb outside
# the ordinary read allowlist remains a protected operation/outcome feature.
FAMILIES = {
    "document": ({"gridwell_docs_get_document"}, {"gridwell_docs_batch_update_document"}, "documentId", ("id",), ("name", "content")),
    "file_metadata": ({"gridwell_drive_get_file_metadata_or_content"}, {"gridwell_drive_update_file_metadata_or_content"}, "fileId", ("id",), ("name", "parents", "trashed")),
    "presentation": ({"gridwell_slides_get_presentation"}, {"gridwell_slides_batch_update_presentation"}, "presentationId", ("presentationId",), ("title", "slides")),
    "spreadsheet_cells": ({"gridwell_sheets_get_spreadsheet_values"}, {"gridwell_sheets_update_spreadsheet_values", "gridwell_sheets_append_spreadsheet_values"}, "spreadsheet_id", (), ("range", "values")),
    "ticket": ({"zenhelp_get_ticket_details"}, {"zenhelp_update_ticket"}, "ticket_id", ("id",), ("status", "assignee_id", "priority")),
    "order": ({"shopster_get_order_by_id"}, {"shopster_create_an_order_transaction"}, "order_id", ("id",), ("financial_status", "fulfillment_status", "transactions")),
}
NONMUTATING = re.compile(r"(?:^|_)(?:get|list|read|search|fetch|lookup|retrieve|show)(?:_|$)")
POTENTIALLY_WRITES = re.compile(r"(?:^|_)(?:add|append|archive|assign|cancel|close|create|delete|edit|mark|modify|move|post|remove|send|set|submit|update|upload)(?:_|$)")


def is_read(tool):
    return bool(NONMUTATING.search(tool.lower()) and not POTENTIALLY_WRITES.search(tool.lower()))


def source_tracks():
    support = V60 / "support"
    frozen = read(support / "delivery.lock.json")
    assert digest(support / "delivery.lock.json") == "5ff580ea8cdf430cbf40edc3e152b7854bb31445ab324f4f2eaaab86a4a0f442"
    for name, expected in frozen["files"].items():
        path = (support / name).resolve()
        assert path.is_relative_to(support) and digest(path) == expected
    rows = read(support / "manifest.json")["rows"]
    tracks = {}
    for row in rows:
        assert row["packet_sha256"] == frozen["files"][row["packet"]]
        tracks.setdefault(row["task"], {})[row["slot"]] = read(support / row["packet"])
    return tracks, read(support / "selection.json")["rows"]


def observations(view):
    events = {e["pos"]: e for e in view["events"]}
    out = []
    for row in base.track_profile(view):
        call = next(c for c in events[row["call_pos"]]["calls"] if c["name"] == row["tool"])
        receipt = events.get(row["receipt_pos"])
        out.append({**row, "parameters": base.structured(base.complete_text(call["arguments"])),
                    "payload": base.structured(base.complete_text(receipt["text"])) if receipt else None})
    return out


def subject(fields, family, key):
    if not isinstance(fields, dict):
        return None
    primary = fields.get(key)
    if type(primary) is not int and not (isinstance(primary, str) and 0 < len(primary) <= 256):
        return None
    if family == "spreadsheet_cells":
        cells = fields.get("range")
        if not isinstance(cells, str) or "!" not in cells:
            return None
        return (str(primary), cells)
    return (str(primary),)


def state_from(row, family, target, ids, content_fields):
    payload = row["payload"]
    if row["outcome"] not in {"explicit_success", "structured_result"} or not isinstance(payload, dict):
        return None
    if ids and not any(str(payload.get(field)) == target[0] for field in ids):
        return None
    if family == "spreadsheet_cells" and (payload.get("range") != target[1] or not isinstance(payload.get("values"), list)):
        return None
    fields = {k: payload[k] for k in content_fields if k in payload and payload[k] is not None}
    if not fields:
        return None
    return sorted(fields)


def track_witnesses(rows):
    observed = []
    for family, (reads, writes, key, ids, content) in FAMILIES.items():
        for write in rows:
            if write["tool"] not in writes or not write["receipt_pos"]:
                continue
            target = subject(write["parameters"], family, key)
            if not target:
                continue
            seen = {}
            for reader in rows:
                if reader["tool"] not in reads or subject(reader["parameters"], family, key) != target or not reader["receipt_pos"]:
                    continue
                fields = state_from(reader, family, target, ids, content)
                if not fields:
                    continue
                if reader["receipt_pos"] < write["call_pos"]:
                    seen["before"] = (reader, fields)
                if write["receipt_pos"] < reader["call_pos"] and "after" not in seen:
                    intervening = [x for x in rows if x["tool"] in writes and subject(x["parameters"], family, key) == target
                                   and write["receipt_pos"] < x["call_pos"] < reader["receipt_pos"]]
                    if not intervening:
                        seen["after"] = (reader, fields)
            observed.append({"family": family, "target_sha256": base.hashed(target), "write": base.anchor(write),
                             "observations": {when: {**base.anchor(r), "returned_fields": fields} for when, (r, fields) in seen.items()}})
    return observed


def evidence_pair(pair, witnesses):
    a, b = pair
    opportunities = {}
    for x in witnesses[a]:
        for y in witnesses[b]:
            if (x["family"], x["target_sha256"], x["write"]["tool"]) != (y["family"], y["target_sha256"], y["write"]["tool"]):
                continue
            before, after = set(x["observations"]), set(y["observations"])
            if before == after:
                continue
            # This is a contrast in available observations. Absence of a read in
            # one member does not denote a violation, failed action, or hidden state.
            phases = "before_and_after" if (before | after) == {"before", "after"} else next(iter(before | after))
            opportunities.setdefault(x["family"] + "_" + phases, {"slots": list(pair), "left": x, "right": y})
    return opportunities


def features(pair):
    return {tuple(row) for row in pair["coverage"]}


def authority_after_first(view):
    positions = [e for e in view["events"] if e["role"] == "user"][1:]
    return {base.hashed(base.complete_text(e["text"])) for e in positions if base.complete_text(e["text"]) is not None}


def readiness(task, tracks, initial):
    witnesses = {slot: track_witnesses(observations(view)) for slot, view in tracks.items()}
    authority = {slot: authority_after_first(view) for slot, view in tracks.items()}
    baseline = next(p for p in initial["all_pairs"] if p["pair"] == initial["coverage"])
    inherited = features(baseline)
    guarded = {feature for feature in inherited if not is_read(feature[0])}
    baseline_later_user = set().union(*(authority[s] for s in baseline["pair"]))
    base_evidence = evidence_pair(baseline["pair"], witnesses)
    rows = []
    for p in initial["all_pairs"]:
        current = features(p)
        evidence = evidence_pair(p["pair"], witnesses)
        exact_writes = {f for f in current if not is_read(f[0])} == guarded
        complete_read_features_kept = not any(is_read(name) and status in ("structured_result", "explicit_success", "explicit_error", "other_receipt")
                                               for name, status in inherited - current)
        later_user = set().union(*(authority[s] for s in p["pair"]))
        add = sorted(set(evidence) - set(base_evidence))
        lose = sorted(set(base_evidence) - set(evidence))
        alternative = bool(exact_writes and baseline_later_user <= later_user and add and not lose)
        rows.append({"pair": p["pair"], "protected_operation_receipt_set_equal": exact_writes,
                     "contains_baseline_later_user_texts": baseline_later_user <= later_user,
                     "complete_read_operation_receipt_features_kept": complete_read_features_kept,
                     "coverage_lost": [list(z) for z in sorted(inherited - current)],
                     "coverage_gained": [list(z) for z in sorted(current - inherited)],
                     "added_evidence_classes": add, "lost_evidence_classes": lose, "evidence": evidence,
                     "exploratory_alternative": alternative,
                     "alternative_preserving_complete_read_features": alternative and complete_read_features_kept})
    return {"task": task, "unchanged_baseline": initial["coverage"], "baseline_evidence_classes": sorted(base_evidence),
            "local_object_bound_observation_counts": {slot: sum(len(x["observations"]) for x in w) for slot, w in witnesses.items()},
            "alternatives": rows}


def run():
    tracks, original = source_tracks()
    rows = [readiness(item["task"], tracks[item["task"]], item) for item in original]
    all_pairs = [p for t in rows for p in t["alternatives"]]
    return {"scope": "Post-hoc development only, four Support per task. No Query, archive fetches, grade, hidden state, or newly enrolled data. Preserve frozen strong coverage; report a separate tradeoff against it. Exact operation/ack protection is a proxy for preserving observed actions, not proof of obligation coverage.",
            "v60_support_delivery_sha256": digest(V60 / "support/delivery.lock.json"), "tasks": rows,
            "totals": {"tasks": len(rows), "pairs": len(all_pairs),
                       "tasks_with_object_bound_before_or_after_observation": sum(any(r["local_object_bound_observation_counts"].values()) for r in rows),
                       "pairs_with_genuine_cross_history_comparison": sum(bool(p["evidence"]) for p in all_pairs),
                       "pairs_with_strictly_more_evidence_classes_than_baseline": sum(bool(p["added_evidence_classes"]) and not p["lost_evidence_classes"] for p in all_pairs),
                       "tradeoff_alternative_pairs": sum(p["exploratory_alternative"] for p in all_pairs),
                       "tradeoff_pairs_preserving_complete_read_features": sum(p["alternative_preserving_complete_read_features"] for p in all_pairs),
                       "tradeoff_alternative_tasks": sum(any(p["exploratory_alternative"] for p in t["alternatives"]) for t in rows)}}


if __name__ == "__main__":
    result = run()
    seal(HERE / "results.json", result)
    print(json.dumps(result["totals"], sort_keys=True))
