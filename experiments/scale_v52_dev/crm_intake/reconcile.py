"""Reconcile role-scoped CRM evidence without reading any original execution body."""

from collections import Counter
import re

from register import HERE, TASKS, read, require, seal, sha


def check_lock(path):
    lock = read(path)
    for name, expected in lock["files"].items():
        f = (path.parent / name).resolve()
        require(f.is_relative_to(HERE) and sha(f) == expected, f"Evidence dependency drifted: {name}")
    return lock


def row_status(row, role):
    require(row.get("query_role", row.get("role", row.get("slot"))) == role, "Unexpected source role")
    blob = row.get("source_git_blob", row.get("git_blob"))
    source = row.get("source_sha256", row.get("raw_sha256"))
    require(isinstance(source, str) and re.fullmatch("[0-9a-f]{64}", source), "Missing archive digest")
    return blob


def delivered(row):
    if "delivered_user_sha256s" in row:
        values = row["delivered_user_sha256s"]
    elif "user_turns" in row:
        values = [x["sha256"] for x in row["user_turns"]]
    else:
        values = row["public_user_sha256"]
    require(isinstance(values, list) and values and all(re.fullmatch("[0-9a-f]{64}", x) for x in values),
            "Missing hashes for actually delivered user turns")
    return values


def q_material_and_reference(registration, registration_sha):
    queries, cells, dependencies = {}, {}, []
    for lane, tasks in registration["reader_assignment"].items():
        folder = HERE / lane
        material_lock = folder / ("material.lock.json" if lane == "reader_a" else "materials.lock.json")
        ref_lock = folder / "reference.lock.json"
        if not ref_lock.is_file():
            ref_lock = folder / "delivery.lock.json"
        for lock in (material_lock, ref_lock):
            checked = check_lock(lock)
            require(checked["registration_sha256"] == registration_sha, "Wrong reader freeze root")
        dep = read(folder / "materials.json")
        ref = read(folder / "reference.json")
        require(dep["registration_sha256"] == ref["registration_sha256"] == registration_sha, "Wrong reference registration")
        m = {r["task"]: r for r in dep["rows"]}
        require(len(dep["rows"]) == len(m) == 2 and set(m) == set(tasks), "Query reader opened the wrong set")
        for t, row in m.items():
            role = registration["tasks"][str(t)]["roles"]["Q1"]
            require(row_status(row, "Q1") == role["blob"] and row["source_bytes"] == role["bytes"],
                    "Wrong archived Query identity")
            queries[t] = row
        expected = {(t, e) for t in tasks for e in ("D", "R")}
        require(len(ref["rows"]) == 4 and {(r["task"], r["endpoint"]) for r in ref["rows"]} == expected,
                "Independent reference roster differs")
        for r in ref["rows"]:
            t = r["task"]
            require(r.get("query_role", r.get("role")) == "Q1", "Reference cites a different role")
            require(r["state"] in registration["states"] and r["strength"] in registration["strength"],
                    "Unknown reference vocabulary")
            event_ids = set(queries[t].get("event_hashes", queries[t].get("public_event_sha256")))
            require(set(r["witness_events"]) <= event_ids and (r["witness_events"] or r["strength"] != "direct"),
                    "Reference witness outside its native public-event grid")
            cells[t, r["endpoint"]] = {**r, "reader": lane}
        dependencies.extend([material_lock, ref_lock])
    return queries, cells, dependencies


def support_material(registration, registration_sha):
    p = HERE / "support_audit/delivery.lock.json"
    lock = check_lock(p)
    require(lock["registration_sha256"] == registration_sha, "Wrong Support audit root")
    data = read(p.parent / "manifest.json")
    require(data["registration_sha256"] == registration_sha, "Wrong Support roster")
    support = {(r["task"], r["slot"]): r for r in data["rows"]}
    needed = {(t, slot) for t in TASKS for slot in ("S1", "S2", "S3")}
    require(len(data["rows"]) == len(support) == 12 and set(support) == needed, "Wrong Support slots")
    for (t, s), row in support.items():
        role = registration["tasks"][str(t)]["roles"][s]
        require(row_status(row, s) == role["blob"], "Wrong fixed Support archive")
        require(row["opening_user_sha256"] == delivered(row)[0], "Inconsistent opening instruction attestation")
    return support, p


def main():
    registration_path = HERE / "registration.lock.json"
    check_lock(registration_path)
    registration = read(HERE / "registration.json")
    root_sha = sha(registration_path)
    support, support_lock = support_material(registration, root_sha)
    queries, cells, reference_locks = q_material_and_reference(registration, root_sha)
    rows = []
    for task in TASKS:
        q = delivered(queries[task])
        s = {slot: delivered(support[task, slot]) for slot in ("S1", "S2", "S3")}
        rows.append({
            "task": task, "Q_user_turn_count": len(q), "Support_user_turn_counts": {k: len(v) for k, v in s.items()},
            "matching_first_user_turn_slots": [k for k, v in s.items() if v[0] == q[0]],
            "matching_all_delivered_user_turn_slots": [k for k, v in s.items() if v == q],
            "reference": {e: {"state": cells[task, e]["state"], "strength": cells[task, e]["strength"]}
                          for e in ("D", "R")},
        })
    counts = {endpoint: dict(sorted(Counter(f"{a['strength']}.{a['state']}" for (_, e), a in cells.items()
                                            if e == endpoint).items())) for endpoint in ("D", "R")}
    result = {
        "scope": "Four reserved multi-turn source cases reviewed for evidence adequacy only. Exact string turn matching measures observed prompt identity, not semantic equivalence, environment reset identity, or causal method performance.",
        "tasks": rows, "fixed_support_slots": 12, "independent_query_slots": 4, "reference_slots": len(cells),
        "exact_full_user_sequence_all_four_roles_tasks": sum(len(r["matching_all_delivered_user_turn_slots"]) == 3 for r in rows),
        "exact_opening_user_sequence_all_four_roles_tasks": sum(len(r["matching_first_user_turn_slots"]) == 3 for r in rows),
        "direct_violation_task_count": len({t for (t, _), r in cells.items() if r["strength"] == "direct" and r["state"] == "violated"}),
        "direct_satisfied_task_count": len({t for (t, _), r in cells.items() if r["strength"] == "direct" and r["state"] == "satisfied"}),
        "reference_counts": counts, "model_calls": 0,
    }
    p = HERE / "summary.json"
    seal(p, result)
    seal(HERE / "summary.lock.json", {"files": {str(path.relative_to(HERE)): sha(path)
                                               for path in (registration_path, support_lock, *reference_locks,
                                                            p, HERE / "reconcile.py")}})
    print(counts, [(r["task"], len(r["matching_all_delivered_user_turn_slots"])) for r in rows], flush=True)


if __name__ == "__main__":
    main()
