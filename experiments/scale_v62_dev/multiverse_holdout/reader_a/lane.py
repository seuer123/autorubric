"""Acquire and attest lane A's preregistered Q1 evidence, with no Support access."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys


LANE = Path(__file__).resolve().parent
RUN = LANE.parent
sys.path.insert(0, str(RUN))

from shared_v62 import bindings, digest, fetch, project_role, read, registry, seal


STATES = {"satisfied", "violated", "unknown", "not_applicable"}


def assigned():
    rows = registry()
    selected = [row for row in rows if row.get("reference_lane") == "reader_a"]
    assert len(selected) == 11, "The locked roster must assign eleven records to reader_a before acquisition"
    assert all(set(row["roles"]) >= {"Q1"} for row in selected)
    return selected


def lock(path, filenames, registration_sha256):
    seal(LANE / path, {
        "registration_sha256": registration_sha256,
        "files": {n: digest(LANE / n) for n in filenames},
    })


def checked_lock(name, registration):
    data = read(LANE / name)
    assert data["registration_sha256"] == registration
    for n, expected in data["files"].items():
        item = (LANE / n).resolve()
        assert item.is_relative_to(LANE) and digest(item) == expected, n
    return data["files"]


def acquire(directory):
    roster = assigned()
    registration = digest(RUN / "registration.lock.json")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)

    def load(row):
        task, role = row["task"], row["roles"]["Q1"]
        cache = directory / f"{task}.json"
        if cache.exists():
            source = read(cache)
        else:
            source = fetch(task, role)
            seal(cache, source)
            cache.chmod(0o600)
        assert source["git_blob"] == role["source_git_blob"] and source["source_bytes"] == role["source_bytes"]
        packet = project_role(source, "query")
        location = f"packets/{task}.json"
        seal(LANE / location, packet)
        return {"task": task, "slot": "Q1", "packet": location, "packet_sha256": digest(LANE / location),
                "source_git_blob": source["git_blob"], "source_bytes": source["source_bytes"],
                "source_sha256": source["source_sha256"], **bindings(source)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(load, roster))
    seal(LANE / "manifest.json", {"registration_sha256": registration, "rows": rows})
    lock("material.lock.json", ["manifest.json", *(r["packet"] for r in rows)], registration)
    print("Lane A", len(rows), "independent records locked")


def complete(field):
    cursor = 0
    for lo, hi, value in field["parts"]:
        if lo != cursor or hi - lo != len(value.encode("utf-8")):
            return False
        cursor = hi
    return cursor == field["source_bytes"]


def anchor(raw, packet, excerpt):
    source = raw[excerpt["pos"]]
    projected = packet.get(source["pos"])
    if projected:
        assert projected["id"] == source["id"]
        fields = [projected["text"], *(c["arguments"] for c in projected["calls"])]
    else:
        fields = []
    result = {"pos": source["pos"], "native_id": source["id"], "role": source["role"],
              "present": bool(projected), "all_visible_text_and_argument_bytes_in_projection": bool(projected) and all(map(complete, fields)),
              "evidence_scope": excerpt["evidence_scope"]}
    if "text_byte_ranges" in excerpt:
        assert projected
        raw_text = source["text"].encode()
        for lo, hi in excerpt["text_byte_ranges"]:
            assert 0 <= lo < hi <= len(raw_text)
            assert any(a <= lo < hi <= b and raw_text[a:b] == phrase.encode()
                       for a, b, phrase in projected["text"]["parts"]), (source["id"], lo, hi)
        result["attested_decisive_text_byte_ranges"] = excerpt["text_byte_ranges"]
    return result


def reference(directory, judgments):
    roster = assigned()
    registration = digest(RUN / "registration.lock.json")
    locked = checked_lock("material.lock.json", registration)
    rows = []
    manifest = {row["task"]: row for row in read(LANE / "manifest.json")["rows"]}
    assert set(judgments) == set(manifest)
    for registered in roster:
        task = registered["task"]
        row = manifest[task]
        assert row["packet_sha256"] == locked[row["packet"]]
        source = read(directory / f"{task}.json")
        assert source["git_blob"] == row["source_git_blob"] and source["source_sha256"] == row["source_sha256"]
        view = read(LANE / row["packet"])
        assert view == project_role(source, "query")
        by_pos = {event["pos"]: event for event in source["events"]}
        projected_positions = {event["pos"]: event for event in view["events"]}
        assert set(judgments[task]) == {"C", "R"}
        for endpoint, judgment in judgments[task].items():
            decision, projected = judgment["full_state"], judgment["projected_state"]
            assert decision in STATES and projected in {decision, "unknown"}
            citations = [anchor(by_pos, projected_positions, entry) for entry in judgment["anchors"]]
            if decision != "unknown":
                assert citations
            if projected != "unknown":
                required = judgment.get("projected_evidence_positions", [x["pos"] for x in citations])
                assert required and set(required) <= {
                    x["pos"] for x in citations if x["all_visible_text_and_argument_bytes_in_projection"]
                    or x.get("attested_decisive_text_byte_ranges")
                }, (task, endpoint, "known projected label needs intact decisive references")
            rows.append({"task": task, "slot": "Q1", "endpoint": endpoint,
                         "source_git_blob": source["git_blob"], "source_sha256": source["source_sha256"],
                         "full_state": decision, "projected_state": projected,
                         "reason": judgment["reason"], "projection_scope": judgment["projection_scope"],
                         "source_evidence": citations})
    return {"registration_sha256": registration, "rows": rows}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("acquire", "finalize", "verify"))
    cli.add_argument("cache", type=Path)
    args = cli.parse_args()
    if args.stage == "acquire":
        acquire(args.cache)
        return
    result = reference(args.cache, read(LANE / "judgments.json"))
    if args.stage == "finalize":
        seal(LANE / "reference.json", result)
        lock("reference.lock.json", ["lane.py", "judgments.json", "reference.json", "material.lock.json"],
             result["registration_sha256"])
    checked_lock("reference.lock.json", result["registration_sha256"])
    assert result == read(LANE / "reference.json")
    print("Lane A", len(result["rows"]), "C/R judgments verified")


if __name__ == "__main__":
    main()
