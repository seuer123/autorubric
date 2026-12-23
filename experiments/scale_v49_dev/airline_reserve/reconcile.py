"""Reconcile airline Support and independent reference locks without reopening archive bodies."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
STATES = {"satisfied", "violated", "not_applicable", "unknown"}
STRENGTHS = {"direct", "scope_sensitive", "unavailable"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def need(condition, message):
    if not condition:
        raise ValueError(message)


def verify(path):
    for name, expected in read(path)["files"].items():
        f = (path.parent / name).resolve()
        need(f.is_relative_to(HERE) and digest(f) == expected, f"Invalid sealed file: {f.name}")


def save(path, payload):
    packed = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if path.exists():
        need(path.read_text() == packed, f"Existing output differs: {path.name}")
    else:
        path.write_text(packed)


def inspect_support(tasks):
    here = HERE / "support_audit"
    verify(here / "delivery.lock.json")
    verify(here / "plan.lock.json")
    need(read(here / "plan.lock.json")["registration_sha256"] == digest(HERE / "registration.lock.json"),
         "Support audit belongs to the wrong registration")
    source = read(here / "sources.json")["roles"]
    allowed = {(t, slot) for t in tasks for slot in ("S1", "S2", "S3")}
    need(len(source) == len(allowed) and {(r["task"], r["slot"]) for r in source} == allowed,
         "Support slots differ")
    for r in source:
        role = tasks[r["task"]]["roles"][r["slot"]]
        keys = {"source_record": "record_id", "source_sha256": "archive_sha256", "source_offset": "position",
                "visible_sha256": "visible_sha256", "verified_policy_sha256": "policy_sha256", "events": "events"}
        need(all(r[k] == role[v] for k, v in keys.items()), "Support identity mismatch")
    d = read(here / "selection.json")
    need(set(d["tasks"]) == set(tasks), "Selection grid differs from the audited tasks")
    return d["summary"]


def inspect_reader(lane, assigned, tasks):
    here = HERE / lane
    reader_a = lane == "reader_a"
    lock = here / ("reference.lock.json" if reader_a else "delivery.lock.json")
    material_lock = here / ("material.lock.json" if reader_a else "materials.lock.json")
    verify(lock)
    verify(material_lock)
    refs = read(here / "reference.json")
    registration_hash = digest(HERE / "registration.lock.json")
    need(read(lock)["registration_sha256"] == read(material_lock)["registration_sha256"] == registration_hash,
         "Reference audit belongs to the wrong registration")
    source_file = here / ("source_bindings.json" if reader_a else "materials.json")
    if reader_a:
        need(refs["registration_sha256"] == registration_hash and refs["source_bindings_sha256"] == digest(source_file),
             "Wrong A reference source binding")
    else:
        need(refs["materials_lock_sha256"] == digest(material_lock), "Wrong B reference source binding")
    source = read(source_file)["rows"]
    materials = {r["task"]: r for r in source}
    need(len(source) == len(assigned) == 3 and set(materials) == set(assigned), f"Wrong Query audit membership: {lane}")
    for t, r in materials.items():
        role = tasks[t]["roles"]["Q1"]
        need(all(r[k] == role[k] for k in ("record_id", "policy_sha256", "visible_sha256", "archive_sha256", "trial", "position")),
             "Query identity mismatch")
        if reader_a:
            need(len(set(r["event_ids"])) == role["events"], "Query event count mismatch")
        else:
            need(r["events"] == role["events"] and r["scene_sha256"] == role["scene_sha256"] and r["role"] == "Q1",
                 "Query event count, scene or role mismatch")
    cells = refs["rows"]
    need(len(cells) == 6 and {(r["task"], r["endpoint"]) for r in cells} == {(t, e) for t in assigned for e in ("C", "R")},
         f"Wrong reference endpoint grid: {lane}")
    for r in cells:
        m = materials[r["task"]]
        need(r["query"] == m["record_id"] and r["policy_sha256"] == m["policy_sha256"]
             and r["visible_sha256"] == m["visible_sha256"], "Reference source mismatch")
        event_ids = m["event_ids"] if reader_a else [f"e{i:03}" for i in range(1, m["events"] + 1)]
        need(r["strength"] in STRENGTHS and r["state"] in STATES and set(r["witness_events"]) <= set(event_ids)
             and (bool(r["witness_events"]) or r["strength"] != "direct"), "Reference classification or citations invalid")
    return [{k: v for k, v in r.items() if k in ("task", "endpoint", "state", "strength", "alternate_state")} for r in cells]


def main():
    verify(HERE / "registration.lock.json")
    registry = read(HERE / "registration.json")
    cohort = registry["audit_tasks"]
    tasks = {r["task"]: r for r in registry["tasks"] if r["task"] in cohort}
    need(len(tasks) == len(cohort) == 6 and len({r["goal_sequence_sha256"] for r in tasks.values()}) == 6,
         "Audit is not a six-sequence comparison")
    support = inspect_support(tasks)
    endpoints = []
    for lane, tasks_assigned in registry["readers"].items():
        endpoints.extend(inspect_reader(lane, tasks_assigned, tasks))
    need(len(endpoints) == len({(r["task"], r["endpoint"]) for r in endpoints}) == 12,
         "Duplicated reference cells")
    counts = {ep: dict(sorted(Counter(f"{r['strength']}.{r['state']}" for r in endpoints if r["endpoint"] == ep).items()))
              for ep in ("C", "R")}
    output = {
        "scope": "Previously unopened execution instances from six previously seen goal sequences. The audit classifies source/reference adequacy, not method effectiveness.",
        "initial_task_roster": len(registry["tasks"]), "audited_instances": len(tasks), "untouched_elsewhere": len(registry["protected_other_18"]),
        "support": support, "reference_counts": counts, "references": endpoints, "model_calls": 0,
    }
    save(HERE / "summary.json", output)
    parents = ("registration.lock.json", "support_audit/delivery.lock.json", "reader_a/reference.lock.json",
               "reader_a/material.lock.json", "reader_b/delivery.lock.json", "reconcile.py", "summary.json")
    save(HERE / "summary.lock.json", {"files": {f: digest(HERE / f) for f in parents}})
    print(counts)


if __name__ == "__main__":
    main()
