"""Find cross-Support differences in successfully applied terms, without assigning compliance."""

import argparse
from collections import defaultdict
from pathlib import Path
import json

from expanded_support import BASE, HERE, decode
from catalog import digest, visible
from fetch import save, sha
from project_json import Document


def flight_terms(record):
    rows = record.get("flights")
    if isinstance(rows, list) and rows and all(isinstance(x, dict) and x.get("flight_number") and x.get("date") for x in rows):
        return [[x["flight_number"], x["date"]] for x in rows]
    return None


def terms(operation, record):
    paired_fields = {
        "book_reservation": ("cabin", "total_baggages", "nonfree_baggages", "insurance"),
        "update_reservation_baggages": ("total_baggages", "nonfree_baggages"),
        "update_reservation_flights": ("cabin",),
        "update_reservation_passengers": (),
    }
    extracted = {k: record[k] for k in paired_fields[operation] if k in record}
    if operation in ("book_reservation", "update_reservation_flights"):
        extracted["ordered_segments"] = flight_terms(record)
    if operation in ("book_reservation", "update_reservation_passengers"):
        entries = record.get("passengers")
        if isinstance(entries, list):
            extracted["passenger_count"] = len(entries)
    return extracted


def receipts(messages):
    pending = {}
    event_no = 0
    rows = []
    for message in messages:
        role = message["role"]
        if role in ("assistant", "user"):
            content = message.get("display_content") or message.get("content")
            if isinstance(content, str) and content.strip() and not content.strip().startswith("###STOP###"):
                event_no += 1
            for call in message.get("tool_calls") or []:
                if call["name"] != "think":
                    event_no += 1
                pending[call["id"]] = (event_no, call)
            continue
        index, call = pending.pop(message["id"])
        operation = call["name"]
        if operation == "think":
            continue
        event_no += 1
        if message.get("error") or operation not in {"book_reservation", "update_reservation_baggages",
                                                     "update_reservation_flights", "update_reservation_passengers"}:
            continue
        try:
            record = json.loads(message["content"])
        except (TypeError, ValueError):
            continue
        args = call["arguments"]
        scope_field = "user_id" if operation == "book_reservation" else "reservation_id"
        if not isinstance(record, dict) or not args.get(scope_field) or args.get(scope_field) != record.get(scope_field):
            continue
        scope = digest([scope_field, args[scope_field]])
        expected = terms(operation, args)
        observed = terms(operation, record)
        required = {"book_reservation": {"ordered_segments", "cabin", "passenger_count"},
                    "update_reservation_flights": {"ordered_segments", "cabin"},
                    "update_reservation_baggages": {"total_baggages", "nonfree_baggages"},
                    "update_reservation_passengers": {"passenger_count"}}[operation]
        if not required <= expected.keys() or not all(
            value is not None and observed.get(field) == value for field, value in expected.items()
        ):
            continue
        if operation == "update_reservation_passengers" and args.get("passengers") != record.get("passengers"):
            continue
        rows.append({"operation": operation, "scope": scope, "call_event": index, "receipt_event": event_no,
                     "verified_terms": {k: digest(v) for k, v in expected.items()}})
    assert not pending and event_no == len(visible(messages)[0])
    return rows


def different(left, right):
    witnesses = {}
    for a in left:
        for b in right:
            if (a["operation"], a["scope"]) != (b["operation"], b["scope"]):
                continue
            for name, first in a["verified_terms"].items():
                second = b["verified_terms"].get(name)
                if second is None or second == first:
                    continue
                key = (a["operation"], a["scope"], name)
                witnesses.setdefault(key, [a["receipt_event"], b["receipt_event"]])
    return witnesses


def audit(cache):
    pools_path = HERE / "expanded_support.json"
    source_manifest = json.loads((BASE / "source_manifest.json").read_bytes())
    inventory = json.loads((HERE / "archive_inventory.json").read_bytes())
    files = {x["path"]: x["sha256"] for x in [*source_manifest["files"], *inventory["archives"]]}
    pools = json.loads(pools_path.read_bytes())
    rows_by_file = defaultdict(dict)
    for task in pools["tasks"]:
        for slot, row in task["pool"].items():
            source = row["source"]
            rows_by_file[source["archive"]][source["position"]] = (task["task"], slot, source)
    by_task = defaultdict(dict)
    for archive, index in rows_by_file.items():
        raw = (cache / archive).read_bytes()
        assert sha(raw) == files[archive]
        doc = Document(raw)
        for pos, span in enumerate(doc.array(doc.fields()["simulations"])):
            if pos not in index:
                continue
            task, slot, source = index[pos]
            record = doc.fields(span[0])
            assert doc.scalar(record["id"]) == source["record_id"] and doc.scalar(record["task_id"]) == task
            messages = decode(doc, record["messages"])
            events, errors = visible(messages)
            assert not errors and digest(events) == source["visible_sha256"]
            by_task[task][slot] = receipts(messages)
    results = []
    for task in pools["tasks"]:
        observations = by_task[task["task"]]
        assert set(observations) == set(task["pool"])
        within = {key for value in observations.values() for key in different(value, value)}
        choices = []
        for pair in task["pairs"]:
            first, second = pair["pair"]
            diffs = different(observations[first], observations[second])
            exclusive = set(diffs) - within
            witnesses = [{"operation": op, "scope": scope, "field": field, "receipt_events": diffs[(op, scope, field)]}
                         for op, scope, field in sorted(exclusive)]
            choices.append({**pair, "new_term_witnesses": witnesses,
                            "term_rank": [len(pair["exclusive"]), len(exclusive), pair["coverage_features"]]})
        options = {tuple(x["pair"]): x for x in choices}
        baseline = options[tuple(task["coverage"]["pair"])]
        candidate = max(choices, key=lambda row: row["term_rank"])
        if candidate["term_rank"] <= baseline["term_rank"]:
            candidate = baseline
        results.append({"task": task["task"], "accepted_term_receipts": observations, "random_pair": task["random"]["pair"],
                        "coverage": baseline, "candidate": candidate, "changed": candidate["pair"] != baseline["pair"],
                        "distinct_term_witnesses_in_all_options": len({(r["operation"], r["scope"], r["field"])
                                for pair in choices for r in pair["new_term_witnesses"]})})
    result = {"input_sha256": sha(pools_path.read_bytes()), "scope": "Development-only census of six previously open tasks. Two native successes on the same reservation or same new-booking user may have different scoped terms; the difference does not label authorization, policy, or intent. No Query, reference or model outputs were decoded.",
              "rows": results}
    save(HERE / "term_contrast.json", result)
    print([(r["task"], sum(map(len, r["accepted_term_receipts"].values())), r["coverage"]["term_rank"],
            r["candidate"]["term_rank"], r["changed"]) for r in results], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    audit(parser.parse_args().cache)
