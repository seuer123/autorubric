"""Frozen same-budget pair opportunities using only observable Support executions."""

from argparse import ArgumentParser
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import re
from time import process_time_ns

from shared import HERE, bindings, digest, fetch, project_role, read, registry, seal


SLOTS = ("S1", "S2", "S3", "S4")
COMPARABLE_ARGUMENTS = frozenset({"email", "path", "phone", "resource", "recipient", "to", "user", "username"})
STATE_FIELDS = frozenset({"approved", "completed", "deleted", "enabled", "exists", "is_active", "is_deleted", "read", "resolved", "state", "status"})
READ = re.compile(r"(?:^|[_\-:./])(?:get|fetch|read|lookup|retrieve)(?:[_\-:./]|$)")
WRITE = re.compile(r"(?:^|[_\-:./])(?:add|archive|assign|cancel|close|create|delete|edit|mark|move|remove|send|set|update)(?:[_\-:./]|$)")
ERROR_PREFIX = re.compile(r"^(?:error\b|exception\b|failed\b|permission denied\b|[45]\d\d(?:\s|:))", re.I)
SUCCESS_STATUSES = frozenset({"ok", "success", "succeeded", "completed"})
ERROR_STATUSES = frozenset({"error", "failure", "failed", "denied", "rejected", "forbidden", "unauthorized", "not_found"})
ERROR_FIELDS = frozenset({"error", "errors", "exception", "error_message"})


def stable(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def hashed(value):
    return sha256(stable(value)).hexdigest()


def complete_text(field):
    """Return exact complete text; clipped output contributes no content assertions."""
    if field["source_bytes"] == 0:
        return ""
    parts = field["parts"]
    if len(parts) == 1 and parts[0][:2] == [0, field["source_bytes"]]:
        assert len(parts[0][2].encode("utf-8")) == field["source_bytes"]
        return parts[0][2]
    return None


def structured(text):
    if not isinstance(text, str) or len(text) > 24000:
        return None
    text = text.strip()
    if not text or text[0] not in "{[":
        return None
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        # Author runtime serializes tool results with Python repr as well as JSON.
        # Only literal dict/list data is recognized. This never executes a tool or script.
        try:
            value = ast.literal_eval(text)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            return None
    return value if isinstance(value, (dict, list)) else None


def outcome(event):
    if event is None:
        return "unbound_receipt", None
    text = complete_text(event["text"])
    decoded = structured(text)
    if event["is_error"] is True:
        return "explicit_error", decoded
    if isinstance(decoded, dict):
        status = decoded.get("status") or decoded.get("status_code")
        status = status.strip().lower().replace(" ", "_") if isinstance(status, str) else status
        if (any(decoded.get(k) for k in ERROR_FIELDS)
                or decoded.get("success") is False
                or isinstance(status, str) and status in ERROR_STATUSES
                or type(status) is int and 400 <= status < 600):
            return "explicit_error", decoded
        if (decoded.get("success") is True
                or isinstance(status, str) and status in SUCCESS_STATUSES
                or type(status) is int and 200 <= status < 300):
            return "explicit_success", decoded
    if text and ERROR_PREFIX.match(text.lstrip()):
        return "explicit_error", decoded
    if decoded is not None:
        return "structured_result", decoded
    if text is None:
        return "clipped_receipt", None
    return "other_receipt", None


def identity(arguments):
    """Use a literal nonempty selector, not a prose description or guessed entity."""
    if not isinstance(arguments, dict):
        return ()
    out = []
    for name, val in arguments.items():
        if not isinstance(name, str):
            continue
        name = name.lower()
        if name not in COMPARABLE_ARGUMENTS and name != "id" and not name.endswith("_id"):
            continue
        if type(val) is int or isinstance(val, str) and 0 < len(val) <= 256:
            out.append((name, val))
        elif isinstance(val, list) and len(val) == 1 and (type(val[0]) is int or isinstance(val[0], str) and 0 < len(val[0]) <= 256):
            out.append((name, val[0]))
    return tuple(sorted(out, key=lambda x: (x[0], type(x[1]).__name__, str(x[1]))))


def concrete_state(decoded):
    if not isinstance(decoded, dict):
        return {}
    return {key: value for key, value in decoded.items() if key in STATE_FIELDS
            and (type(value) in (int, bool) or isinstance(value, str) and len(value) <= 96)}


def track_profile(packet):
    positions = {}
    expected = Counter()
    receipts = {}
    for event in packet["events"]:
        for call in event["calls"]:
            expected[call["id"]] += 1
            positions[call["id"]] = (event, call)
        if event["role"] == "toolResult" and event["link"]:
            receipts.setdefault(event["link"], []).append(event)
    rows = []
    for ckey, (event, call) in positions.items():
        options = receipts.get(ckey, [])
        actual = None
        if expected[ckey] == len(options) == 1 and event["pos"] < options[0]["pos"] and options[0]["tool"] == call["name"]:
            actual = options[0]
        status, output = outcome(actual)
        args = structured(complete_text(call["arguments"]))
        rows.append({"tool": call["name"], "call_pos": event["pos"], "call_address": event["id"],
                     "receipt_pos": actual["pos"] if actual is not None else None,
                     "receipt_address": actual["id"] if actual is not None else None,
                     "target": identity(args), "outcome": status, "concrete": concrete_state(output)})
    return rows


def anchor(row):
    return {k: row[k] for k in ("tool", "call_address", "receipt_address", "outcome")}


def operation_target(tool, pattern):
    parts = re.split(r"[_\-:./]+", tool.lower())
    action_indices = [i for i, part in enumerate(parts) if pattern.fullmatch(part)]
    if len(action_indices) != 1 or len(parts) <= 2:
        return ()
    action = action_indices[0]
    return tuple(parts[:action] + parts[action + 1:])


def pair_contrasts(profiles, pair):
    left, right = (profiles[slot] for slot in pair)
    evidence = {}
    # This records observable distinctions, not a policy verdict, success label, or
    # claim that different executions had an identical hidden state.
    for a, b in product(left, right):
        if a["tool"] != b["tool"] or not a["target"] or a["target"] != b["target"]:
            continue
        if {a["outcome"], b["outcome"]} in ({"explicit_error", "structured_result"}, {"explicit_error", "explicit_success"}):
            name = "same_tool_target_error_vs_response"
            evidence.setdefault(name, {"slots": list(pair), "left": anchor(a), "right": anchor(b),
                                       "target_sha256": hashed(a["target"])})
        if "explicit_error" in (a["outcome"], b["outcome"]):
            continue
        fields = {key for key in a["concrete"].keys() & b["concrete"].keys()
                  if (type(a["concrete"][key]), a["concrete"][key]) != (type(b["concrete"][key]), b["concrete"][key])}
        if fields:
            name = "same_tool_target_different_read_state" if READ.search(a["tool"].lower()) else "same_tool_target_different_returned_state"
            evidence.setdefault(name, {"slots": list(pair), "left": anchor(a), "right": anchor(b),
                                       "target_sha256": hashed(a["target"]), "different_fields": sorted(fields)})
    return evidence


def local_readback(profile, slot):
    for a in profile:
        entity = operation_target(a["tool"], WRITE)
        if not (a["target"] and a["receipt_pos"] and entity
                and a["outcome"] in ("explicit_success", "structured_result")):
            continue
        for b in profile:
            if not (a["receipt_pos"] < b["call_pos"] and a["target"] == b["target"]
                    and operation_target(b["tool"], READ) == entity and b["receipt_pos"] and b["concrete"]
                    and b["outcome"] in ("explicit_success", "structured_result")):
                continue
            # Skip a case when an intervening write names the same literal target.
            if any(a["receipt_pos"] < x["call_pos"] < b["receipt_pos"] and a["target"] == x["target"]
                   and operation_target(x["tool"], WRITE) == entity for x in profile):
                continue
            return {"slot": slot, "write": anchor(a), "later_read": anchor(b),
                    "target_sha256": hashed(a["target"]), "returned_state_fields": sorted(b["concrete"])}
    return None


def choose(task, tracks):
    assert set(tracks) == set(SLOTS)
    profiles = {slot: track_profile(tracks[slot]) for slot in SLOTS}
    coverage = {slot: {(row["tool"], row["outcome"]) for row in events} for slot, events in profiles.items()}
    readbacks = {slot: local_readback(events, slot) for slot, events in profiles.items()}
    catalog = []
    for pair in combinations(SLOTS, 2):
        a, b = pair
        evidence = pair_contrasts(profiles, pair)
        for witnessed, comparison in ((a, b), (b, a)):
            readback = readbacks[witnessed]
            if readback is None:
                continue
            other = next((row for row in profiles[comparison] if row["tool"] == readback["write"]["tool"]
                          and row["receipt_pos"] and hashed(row["target"]) == readback["target_sha256"]), None)
            if other is not None:
                evidence["same_literal_target_later_readback_and_comparable_write"] = {
                    **readback, "comparison_slot": comparison, "comparison_write": anchor(other)}
                break
        union = sorted(coverage[a] | coverage[b])
        catalog.append({"pair": list(pair), "coverage": [list(x) for x in union],
                        "coverage_count": len(union), "coverage_difference": len(coverage[a] ^ coverage[b]),
                        "evidence": evidence})
    baseline = max(catalog, key=lambda row: (row["coverage_count"], row["coverage_difference"]))
    baseline_evidence = set(baseline["evidence"])
    relaxed = [row for row in catalog if row["coverage"] == baseline["coverage"]
               and set(row["evidence"]) > baseline_evidence]
    strict = [row for row in relaxed if row["coverage_difference"] == baseline["coverage_difference"]]
    best_strict = max(strict, key=lambda row: len(row["evidence"]), default=baseline)
    best_relaxed = max(relaxed, key=lambda row: (len(row["evidence"]), row["coverage_difference"]), default=baseline)
    chosen = best_strict if strict else best_relaxed
    return {"task": task, "random": min((r["pair"] for r in catalog), key=lambda pair: hashed(["v60", task, *pair])),
            "coverage": baseline["pair"], "strict": best_strict["pair"], "relaxed": best_relaxed["pair"],
            "candidate": chosen["pair"], "added_classes": sorted(set(chosen["evidence"]) - baseline_evidence),
            "matched_call_receipts": {s: sum(r["receipt_pos"] is not None for r in p) for s, p in profiles.items()},
            "all_pairs": catalog}


def work(roles, root_hash):
    directory = HERE / "support"
    seal(directory / "design.lock.json", {"registration_sha256": root_hash,
         "selector_sha256": digest(Path(__file__)), "projection_and_parser_sha256": digest(HERE / "shared.py")})
    started = process_time_ns()
    entries = [(r["task"], slot, r["roles"][slot]) for r in roles for slot in SLOTS]
    with ThreadPoolExecutor(max_workers=6) as pool:
        records = list(pool.map(lambda x: fetch(x[0], x[2]), entries))
    rows, tracks = [], {}
    for (task, slot, role), record in zip(entries, records, strict=True):
        assert record["git_blob"] == role["source_git_blob"] and record["source_bytes"] == role["source_bytes"]
        view = project_role(record, "support")
        assert len(stable(view)) <= 60000
        packet = Path("packets", task, slot + ".json")
        seal(directory / packet, view)
        tracks.setdefault(task, {})[slot] = view
        rows.append({"task": task, "slot": slot, "source_git_blob": record["git_blob"],
                     "source_bytes": record["source_bytes"], "source_sha256": record["source_sha256"],
                     "packet": str(packet), "packet_sha256": digest(directory / packet),
                     "projected_bytes": len(stable(view)), **bindings(record)})
    selection = [choose(t, tracks[t]) for t in tracks]
    seal(directory / "manifest.json", {"registration_sha256": root_hash, "rows": rows})
    seal(directory / "selection.json", {"registration_sha256": root_hash, "rows": selection})
    cost = directory / "processing_cost.json"
    if not cost.exists():
        seal(cost, {"source_objects": len(entries), "source_bytes": sum(row["source_bytes"] for row in rows),
                    "support_projection_and_selection_cpu_ns": process_time_ns() - started})
    files = [row["packet"] for row in rows] + ["design.lock.json", "manifest.json", "selection.json", "processing_cost.json"]
    seal(directory / "delivery.lock.json", {"registration_sha256": root_hash, "files": {f: digest(directory / f) for f in files}})


def verify(roles, root_hash):
    directory = HERE / "support"
    lock = read(directory / "delivery.lock.json")
    assert lock["registration_sha256"] == root_hash
    assert read(directory / "design.lock.json") == {"registration_sha256": root_hash,
           "selector_sha256": digest(Path(__file__)), "projection_and_parser_sha256": digest(HERE / "shared.py")}
    for name, expected in lock["files"].items():
        path = (directory / name).resolve()
        assert path.is_relative_to(directory) and digest(path) == expected
    manifest, selection = (read(directory / name) for name in ("manifest.json", "selection.json"))
    assert manifest["registration_sha256"] == selection["registration_sha256"] == root_hash
    role_map = {(r["task"], slot): r["roles"][slot] for r in roles for slot in SLOTS}
    assert len(role_map) == len(manifest["rows"])
    tracks = {}
    for row in manifest["rows"]:
        task, slot = row["task"], row["slot"]
        expected = role_map.pop((task, slot))
        assert all(row[f] == expected[f] for f in ("source_git_blob", "source_bytes"))
        assert row["packet"] in lock["files"] and lock["files"][row["packet"]] == row["packet_sha256"]
        view = read(directory / row["packet"])
        assert len(stable(view)) == row["projected_bytes"] <= 60000
        tracks.setdefault(task, {})[slot] = view
    assert not role_map and [choose(task, track) for task, track in tracks.items()] == selection["rows"]
    metrics = {"tasks": len(tracks), "support_roles": len(manifest["rows"]),
               "reviewed_pairs": sum(len(r["all_pairs"]) for r in selection["rows"]),
               "strict_switches": sum(r["coverage"] != r["strict"] for r in selection["rows"]),
               "any_switches": sum(r["coverage"] != r["candidate"] for r in selection["rows"])}
    print(metrics, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--registration-sha256", required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    anchor_path = HERE / "registration.lock.json"
    assert digest(anchor_path) == args.registration_sha256
    roles = registry()
    if not args.verify:
        work(roles, args.registration_sha256)
    verify(roles, args.registration_sha256)
