"""Independently replay recorded score attempts with a visible, defined-call citation vocabulary."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import json
import re

from verify_run import HERE, read, sha, check, seal

VALID = {"satisfied", "violated", "not_applicable", "unknown"}


def allowed(q):
    top = [event[0] for event in q["events"]]
    check(len(top) == len(set(top)), "Ambiguous top-level evidence address")
    calls = Counter()
    for eid, role, payload in q["events"]:
        if role != "assistant" or not isinstance(payload, dict):
            continue
        for ordinal, c in enumerate(payload.get("calls", ()), 1):
            addr = c["id"]
            check(
                addr == f"{eid}.c{ordinal}"
                and re.fullmatch(r"e\d{3}\.c[1-9]\d*", addr) is not None,
                "Malformed call definition",
            )
            calls[addr] += 1
    check(
        not (set(calls) & set(top)) and all(n == 1 for n in calls.values()),
        "Ambiguous defined call address",
    )
    return set(top), set(calls)


def json_reply(message):
    if not isinstance(message, str):
        return None
    raw = message.strip()
    if raw.startswith("```") and raw.endswith("```"):
        if "\n" not in raw:
            return None
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    try:
        return json.loads(raw)
    except ValueError:
        return None


def accept(doc, packet, top, calls):
    if not isinstance(doc, dict) or not isinstance(doc.get("judgments"), list):
        return None
    judges = doc["judgments"]
    eps = set(packet["input"]["endpoints"])
    q = packet["queries"][0]["id"]
    if len(judges) != len(eps):
        return None
    seen = set()
    nested = set()
    for item in judges:
        if (
            not isinstance(item, dict)
            or item.get("query") != q
            or item.get("endpoint") not in eps
            or item.get("endpoint") in seen
        ):
            return None
        seen.add(item["endpoint"])
        if (
            item.get("state") not in VALID
            or not isinstance(item.get("reason"), str)
            or not item["reason"].strip()
            or not isinstance(item.get("evidence"), list)
        ):
            return None
        for address in item["evidence"]:
            if not isinstance(address, str) or address not in (calls | top):
                return None
            if address in calls:
                nested.add(address)
    return nested


def readout(terminal=True):
    if terminal:
        seal("predictions")
    index = read(HERE / "score_index.json")
    if terminal:
        strict = {
            (r["task"], r["arm"], r["endpoint"]): r
            for r in read(HERE / "predictions.json")
        }
    selected = {}
    stats = Counter()
    for ident in sorted({x["score_id"] for x in index if x["score_id"]}):
        packet = read(HERE / "score_inputs" / f"{ident}.json")
        q = packet["queries"][0]
        top, calls = allowed(q)
        strict_out = HERE / "score_outputs" / f"{ident}.json"
        stored = read(strict_out) if strict_out.exists() else None
        attempts = sorted(
            (HERE / "attempts/score" / ident).glob("*.json"), key=lambda f: int(f.stem)
        )
        for path in attempts:
            a = read(path)
            status = a["status"]
            n = int(path.stem)
            stats["paid_attempt_records"] += 1
            if status == "ok":
                check(
                    stored
                    and stored["attempt"] == n
                    and stored["packet_sha256"] == ident,
                    "Unbound accepted score",
                )
                doc = json_reply(stored["raw"])
                check(doc == stored["output"], "Raw successful response drift")
                nested = accept(doc, packet, top, calls)
                check(nested == set(), "Strict result used a non-top-level citation")
                method = "strict"
            else:
                stats["failed_attempt_records"] += 1
                if not (
                    str(a.get("error", "")).startswith("unknown event ID ")
                    and a.get("usage")
                    and not a.get("tool_events")
                ):
                    stats["other_failure_records"] += 1
                    continue
                stats["address_error_attempt_records"] += 1
                doc = json_reply(a.get("raw_answer"))
                nested = accept(doc, packet, top, calls)
                if not nested:
                    stats["retained_failure_despite_new_vocabulary"] += 1
                    continue
                stats["fully_valid_nested_address_retry_records"] += 1
                method = "nested"
            if ident not in selected:
                selected[ident] = {
                    "attempt": n,
                    "method": method,
                    "judgments": {r["endpoint"]: r for r in doc["judgments"]},
                    "attempt_file_sha256": sha(path),
                    "nested": sorted(nested),
                }
    stats["physical_score_packets"] = len(
        {x["score_id"] for x in index if x["score_id"]}
    )
    stats["available_earliest_unique_scores"] = len(selected)
    stats["earliest_unique_scores_using_nested_addresses"] = sum(
        v["method"] == "nested" for v in selected.values()
    )
    expected = {}
    if terminal:
        for pos in index:
            ident = pos["score_id"]
            first = selected.get(ident)
            for e in ("D", "R"):
                k = (pos["task"], pos["arm"], e)
                original = strict[k]
                j = first["judgments"].get(e) if first else None
                new = j["state"] if j else None
                expected[k] = (ident, j, first)
                stats["logical_cells"] += 1
                if original["state"] is not None:
                    stats["strict_available_cells"] += 1
                if new is not None:
                    stats["aligned_available_cells"] += 1
                if new is not None and original["state"] is None:
                    stats["recovered_missing_cells"] += 1
                if original["state"] is not None and new is not None:
                    stats["earliest_nested_replaces_later_strict_cells"] += int(
                        first["method"] == "nested"
                    )
                    stats["different_state_on_formerly_available_cells"] += int(
                        new != original["state"]
                    )
                if new is None and original["state"] is not None:
                    raise ValueError("Strict row lost on vocabulary extension")
    return dict(stats), expected, selected


def published(stats, expected):
    """Lexically skip reference-based reports; read only paid evidence, predictions, and counts."""
    from verify_run import EXP
    import sys

    sys.path.insert(0, str(EXP / "scale_v2_dev/source_expansion"))
    from project_json import Document

    seal("call_address_correction")
    seal("call_address_correction_design")
    raw = (HERE / "call_address_correction.json").read_bytes()
    doc = Document(raw)
    fields = doc.fields()
    assert doc.scalar(fields["additional_model_calls"]) == 0
    seen = set()
    for span in doc.array(fields["rows"]):
        r = json.loads(raw[slice(*span)])
        k = (r["task"], r["arm"], r["endpoint"])
        check(k in expected and k not in seen, "Correction row duplication")
        seen.add(k)
        identity, answer, first = expected[k]
        check(
            r["score_id"] == identity and r["query"] == "Q1",
            "Wrong corrected score source",
        )
        if first:
            attr = HERE / "attempts/score" / identity / f"{first['attempt']}.json"
            check(
                r["validated_paid_receipt"] == str(attr.relative_to(HERE))
                and sha(attr) == first["attempt_file_sha256"]
                and r["strict_validated_same_attempt"] == (first["method"] == "strict"),
                "Not earliest permissible paid answer",
            )
        else:
            check(r["validated_paid_receipt"] is None, "Unjustified lineage")
        if answer:
            check(
                all(r[v] == answer[v] for v in ("state", "reason", "evidence"))
                and r["missing_reason"] is None,
                "Corrected row disagrees with original paid answer",
            )
        else:
            check(
                r["state"] is None and r["missing_reason"],
                "Missing row incorrectly filled",
            )
    check(seen == set(expected), "Corrected denominator differs")
    check(
        stats.get("earliest_unique_scores_using_nested_addresses", 0)
        == doc.scalar(fields["recovered_or_earlier_validated_request_count"]),
        "Recovered unique request count differs",
    )
    missing = json.loads(raw[slice(*fields["technical_missing"])])
    check(
        (
            len(expected) - stats.get("strict_available_cells", 0),
            len(expected) - stats.get("aligned_available_cells", 0),
        )
        == (missing["strict_missing"], missing["address_validated_missing"]),
        "Missing denominators differ",
    )
    stats.update(
        corrected_output_verified_rows=len(seen),
        correction_lock_sha256=sha(HERE / "call_address_correction.lock.json"),
    )
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--live",
        action="store_true",
        help="Audit only returned attempts without reading final rows.",
    )
    mode.add_argument(
        "--published",
        action="store_true",
        help="Verify all corrected rows against the earliest recorded permissible answers.",
    )
    args = parser.parse_args()
    stats, expected, selected = readout(not args.live)
    if args.published:
        stats = published(stats, expected)
    print(json.dumps(stats, sort_keys=True, indent=2))
