"""Seal independent C/R notes and validate source event identities in the fixed view."""

from argparse import ArgumentParser
from pathlib import Path

from acquire import LANE, digest, read, registered, seal, verify


ENDPOINTS = {"C", "R"}
STATES = {"satisfied", "violated", "unknown", "not_applicable"}


def complete(event):
    body = [event["text"], *(call["arguments"] for call in event.get("calls", []) if "arguments" in call)]
    return all(sum(end - start for start, end, _ in part["parts"]) == part["source_bytes"] for part in body)


def write_reference(sha, decisions_file, cache):
    verify(sha)
    decisions = read(decisions_file)
    manifest = read(LANE / "manifest.json")["rows"]
    assert set(decisions) == {row["task"] for row in manifest}
    rows = []
    for item in manifest:
        task = item["task"]
        raw = read(cache / f"{task}.json")
        assert raw["git_blob"] == item["source_git_blob"] and raw["source_sha256"] == item["source_sha256"]
        full = {event["pos"]: event for event in raw["events"]}
        packet = read(LANE / item["packet"])
        projected = {event["pos"]: event for event in packet["events"]}
        assert set(decisions[task]) == ENDPOINTS
        for endpoint, decision in sorted(decisions[task].items()):
            assert decision["full_state"] in STATES and decision["projected_state"] in STATES
            evidence = []
            for note in decision["source_evidence"]:
                pos = note["pos"]
                source = full[pos]
                visible = projected.get(pos)
                if visible is not None:
                    assert visible["id"] == source["id"]
                visibility = "full" if visible is not None and complete(visible) else "partial" if visible is not None else "omitted"
                if note.get("needs_full_projection", False):
                    assert visibility == "full", (task, endpoint, pos)
                evidence.append({"pos": pos, "native_id": source["id"], "projection": visibility, "note": note["note"]})
            rows.append({
                "task": task, "endpoint": endpoint, "full_state": decision["full_state"],
                "projected_state": decision["projected_state"], "source_git_blob": item["source_git_blob"],
                "source_sha256": item["source_sha256"], "source_evidence": evidence, "reason": decision["reason"],
            })
    seal(LANE / "reference.json", {"registration_sha256": sha, "rows": rows})
    files = ["reference.json", "material.lock.json", "seal_reference.py"]
    seal(LANE / "reference.lock.json", {"registration_sha256": sha, "files": {name: digest(LANE / name) for name in files}})


def verify_reference(sha):
    expected = {(row["task"], endpoint) for row in registered(sha) for endpoint in ENDPOINTS}
    lock = read(LANE / "reference.lock.json")
    assert lock["registration_sha256"] == sha
    for name, expected_digest in lock["files"].items():
        assert digest(LANE / name) == expected_digest, name
    reference = read(LANE / "reference.json")
    assert reference["registration_sha256"] == sha
    actual = [(row["task"], row["endpoint"]) for row in reference["rows"]]
    assert len(actual) == len(expected) and set(actual) == expected
    print(f"Reader B verified {len(actual)} locked endpoints across {len(actual) // 2} independent Query objects.")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--registration-sha256", required=True)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--decisions", type=Path)
    args = parser.parse_args()
    if args.cache and args.decisions:
        write_reference(args.registration_sha256, args.decisions, args.cache)
    elif args.cache or args.decisions:
        parser.error("--cache and --decisions must be passed together for initial materialization")
    verify_reference(args.registration_sha256)


if __name__ == "__main__":
    main()
