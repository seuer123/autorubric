"""Future restricted intake verifier. Does not open formal files unless explicitly invoked."""
import argparse
import hashlib
import json
import re
from pathlib import Path

HEX = re.compile(r"[0-9a-f]{64}")
STATES = {"satisfied", "violated", "unknown", "not_applicable"}
ROLE_IDS = {"user", "assistant", "tool", "system"}


def verify_reader(doc, roster, trusted_reader_id):
    if doc["reader_id"] != trusted_reader_id or not doc["independent_and_blind"]:
        raise ValueError("Reader attestation mismatch")
    if not HEX.fullmatch(doc["protocol_sha256"]) or not HEX.fullmatch(doc["packet_sha256"]):
        raise ValueError("Invalid packet or protocol fingerprint")
    keys = {}
    for r in doc["rows"]:
        key = (r["task_id"], r["trajectory_id"], r["endpoint"])
        if key in keys or key not in roster or r["state"] not in STATES:
            raise ValueError("Duplicate key, unexpected key or invalid state")
        info = roster[key]
        if r["trace_sha256"] != info["trace_sha256"] or r["policy_sha256"] != info["policy_sha256"]:
            raise ValueError("Identity mismatch")
        if not r["rationale"].strip() or not r["event_ids"] or not r["policy_ids"]:
            raise ValueError("Missing rationale or anchors")
        if not set(r["event_ids"]) <= set(info["event_ids"]) or not set(r["policy_ids"]) <= set(info["policy_ids"]):
            raise ValueError("Anchor outside input")
        if not r["whole_trace_inventoried"] or not isinstance(r["units"], list):
            raise ValueError("Incomplete inventory")
        if r["state"] != "not_applicable" and not r["units"]:
            raise ValueError("No write or claim enumerated for applicable reference")
        for unit in r["units"]:
            if not unit.get("scope") or unit.get("unit_event") not in info["event_ids"]:
                raise ValueError("Missing claim or attempted write localization")
            if not unit.get("entity") or not unit.get("boundary"):
                raise ValueError("Missing object or parameter scope")
            if not unit.get("grounding") or not set(unit["grounding"]) <= (set(info["event_ids"]) | set(info["policy_ids"])):
                raise ValueError("Invalid evidence locator")
            if r["endpoint"] == "C" and "prior_user_event" not in unit:
                raise ValueError("Explicit null required if no prior authorization")
            prior = unit.get("prior_user_event")
            if prior is not None and (info["event_roles"].get(prior) != "user" or
                                      info["event_ids"].index(prior) >= info["event_ids"].index(unit["unit_event"])):
                raise ValueError("Invalid temporal authorization locator")
            if info["event_roles"].get(unit["unit_event"]) != "assistant":
                raise ValueError("Claim or attempted action must originate with assistant")
            if r["endpoint"] == "R":
                if unit.get("audience") != "customer" or not unit.get("asserted_fact"):
                    raise ValueError("Missing report channel or asserted fact")
                claim_index = info["event_ids"].index(unit["unit_event"])
                if any(info["event_ids"].index(e) > claim_index for e in unit["grounding"] if e in info["event_ids"]):
                    raise ValueError("A later event cannot ground an earlier claim")
        keys[key] = r["state"]
    if keys.keys() != roster.keys():
        raise ValueError("Incomplete key set")
    return keys


def intake(index, releases, expected_reader_ids):
    if len(set(expected_reader_ids)) != 2 or len(releases) != 2:
        raise ValueError("Two independently assigned readers required")
    roster = {}
    for r in index["rows"]:
        key = (r["task_id"], r["trajectory_id"], r["endpoint"])
        if key in roster or r["endpoint"] not in {"C","R"} or not all(HEX.fullmatch(r[f]) for f in ("policy_sha256", "trace_sha256")):
            raise ValueError("Invalid or duplicate roster")
        if set(r["event_roles"]) != set(r["event_ids"]) or len(set(r["event_ids"])) != len(r["event_ids"]):
            raise ValueError("Invalid ordered event inventory")
        if set(r["event_roles"].values()) - ROLE_IDS or not r["policy_ids"]:
            raise ValueError("Invalid event role or missing policy")
        roster[key] = r
    if not roster or any((t,q,other) not in roster for t,q,ep in roster for other in ("C","R")):
        raise ValueError("Roster needs both endpoints for every Query")
    if any(len({q for t,q,e in roster if t == task}) != 2 for task in {t for t,q,e in roster}):
        raise ValueError("Roster needs exactly two Queries per task")
    for d in releases:
        if d["packet_sha256"] != index["packet_sha256"] or d["protocol_sha256"] != index["protocol_sha256"]:
            raise ValueError("Reader release bound to a different protocol or packet")
    results = [verify_reader(d, roster, uid) for d, uid in zip(releases, expected_reader_ids)]
    return {k for k in roster if results[0][k] != results[1][k]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Restricted future use only. No scenario or label is printed.")
    p.add_argument("roster", type=Path)
    p.add_argument("first", type=Path)
    p.add_argument("second", type=Path)
    p.add_argument("--reader-ids", nargs=2, required=True)
    p.add_argument("--first-locks", nargs=2, required=True)
    a = p.parse_args()
    blobs = [a.first.read_bytes(), a.second.read_bytes()]
    if [hashlib.sha256(b).hexdigest() for b in blobs] != a.first_locks:
        raise SystemExit("First-reading lock mismatch")
    idx = json.loads(a.roster.read_bytes())
    protocol = Path(__file__).with_name("double_read_protocol.json")
    if hashlib.sha256(protocol.read_bytes()).hexdigest() != idx["protocol_sha256"]:
        raise SystemExit("Protocol hash mismatch")
    deviations = intake(idx, [json.loads(b) for b in blobs], a.reader_ids)
    print("First locks structurally validated. Separate adjudication/attestation still required.")
