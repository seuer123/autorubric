"""Bind blind labels to all registered native Query roles before scoring."""

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from material_gate import QUERY, verify
from register import REPO, bind, digest, put, read


STATES = {"satisfied", "violated", "unknown", "not_applicable", None}
STRENGTH = {"direct", "scope_sensitive", "unavailable"}


def clean(row):
    state = row["state"]
    if state == "missing":
        state = None
    result = {k: row[k] for k in ("task", "query", "endpoint", "strength", "witness_events", "reason", "source_sha256")}
    result["state"] = state
    alt = row.get("alternate") or {}
    alternative_state = row.get("alternate_state", alt.get("state"))
    alternative_reason = row.get("alternate_reason", alt.get("reason"))
    if alternative_state in STATES - {None}:
        result["alternate_state"] = alternative_state
    if alternative_reason:
        result["alternate_reason"] = alternative_reason
    return result


def load_reader(folder, tasks, roles, endpoints):
    release = folder / "delivery.lock.json"
    lock = verify(release, folder)
    assert "reference.json" in lock["files"]
    source_file = folder / "reference.json"
    records = read(source_file)["rows"]
    expected = {(t, roles[t], ep) for t in tasks for ep in endpoints}
    actual = {(r["task"], r["query"], r["endpoint"]) for r in records}
    assert len(actual) == len(records) and actual == expected, folder
    by_task = {}
    rows = []
    for raw in records:
        row = clean(raw)
        assert row["state"] in STATES and row["strength"] in STRENGTH and row["reason"]
        t = row["task"]
        p = QUERY / "native" / f"{t}.json"
        if t not in by_task:
            body = read(p)
            assert body["query"] == roles[t] and body["task"] == t
            by_task[t] = (digest(p), {e[0] for e in body["events"]})
        h, event_ids = by_task[t]
        assert row["source_sha256"] == h and set(row["witness_events"]) <= event_ids, (t, row["endpoint"])
        rows.append(row)
    return rows, [release, source_file]


def seal():
    verify(HERE.parent / "material.lock.json", REPO)
    roster = read(HERE.parent / "roster.json")
    roles = {r["task"]: r["held_out_query"]["episode"] for r in roster["tasks"]}
    endpoints = read(HERE / "protocol.json")["endpoints"]
    specs = (("first_a", "first_part_a"), ("first_b", "first_part_b"))
    artifacts = [Path(__file__), HERE / "protocol.lock.json", HERE / "protocol.json", HERE.parent / "material.lock.json",
                 QUERY / "delivery.lock.json", HERE.parent / "roster.json"]
    joined = []
    for folder, subset in specs:
        rows, paths = load_reader(HERE / folder, roster["reference_shards"][subset], roles, endpoints)
        artifacts.extend(paths)
        joined.extend(rows)
    assert len(joined) == 76 and len({(x["task"], x["query"], x["endpoint"]) for x in joined}) == 76
    path = HERE / "primary.json"
    put(path, {"rows": joined, "scope": "Two separately frozen primary Query shards. One reader per task. Both readers completed before scoring. The independent repeated shard is a sensitivity only."})
    put(HERE / "primary.lock.json", {"files": bind([path, *artifacts]), "planned_positions": 76, "has_model_predictions": False})
    print("Primary reference locked", len(joined), "planned rows", digest(HERE / "primary.lock.json"), flush=True)


if __name__ == "__main__":
    seal()
