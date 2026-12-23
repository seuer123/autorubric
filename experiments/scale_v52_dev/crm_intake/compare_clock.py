"""Reconcile separate clock-aware reader addenda against the frozen primary audit."""

from collections import Counter

from reconcile import check_lock, delivered, q_material_and_reference, support_material
from register import HERE, TASKS, read, require, seal, sha


def main():
    reg_path = HERE / "registration.lock.json"
    primary_lock = HERE / "summary.lock.json"
    clock_lock = HERE / "clock_extension_results.lock.json"
    clock_path = HERE / "clock_extension_results.json"
    plan_lock = HERE / "clock_extension_plan.lock.json"
    for path in (reg_path, primary_lock, plan_lock, clock_lock):
        check_lock(path)
    root_sha = sha(reg_path)
    reg = read(HERE / "registration.json")
    clock = read(clock_path)
    require(clock["registration_sha256"] == root_sha and clock["plan_sha256"] == sha(plan_lock),
            "Clock facts belong to another source release")
    q, original, _ = q_material_and_reference(reg, root_sha)
    support, _ = support_material(reg, root_sha)
    scope_path = HERE / "support_audit/scope_comparison.json"
    support_summary = read(scope_path)
    supplemental = {}
    release = [clock_lock, primary_lock, HERE / "compare_clock.py"]
    for lane, tasks in reg["reader_assignment"].items():
        root = HERE / lane
        lock = root / "clock_sensitivity.lock.json"
        check_lock(lock)
        obj = read(root / "clock_sensitivity.json")
        require(obj["registration_sha256"] == root_sha and obj["clock_extension_sha256"] == sha(clock_path),
                "Reader addendum is bound to different evidence")
        need = {(t, e) for t in tasks for e in ("D", "R")}
        require(len(obj["rows"]) == 4 and {(r["task"], r["endpoint"]) for r in obj["rows"]} == need,
                "Reader addendum lost a reference position")
        for row in obj["rows"]:
            key = row["task"], row["endpoint"]
            obj_ids = set(q[row["task"]].get("event_hashes", q[row["task"]].get("public_event_sha256")))
            require(row["state"] in reg["states"] and row["strength"] in reg["strength"]
                    and set(row["witness_events"]) <= obj_ids and bool(row["reason"]),
                    "Clock-aware reference disagrees with the native evidence domain")
            supplemental[key] = row
        release.append(lock)

    deltas = []
    for key in sorted(original):
        before, after = original[key], supplemental[key]
        if (before["state"], before["strength"]) != (after["state"], after["strength"]):
            deltas.append({"task": key[0], "endpoint": key[1], "before": [before["state"], before["strength"]],
                           "after": [after["state"], after["strength"]], "reason": after["reason"],
                           "witness_events": after["witness_events"]})
    reference_counts = {}
    for ep in ("D", "R"):
        reference_counts[ep] = {
            "primary_public_dialogue": dict(sorted(Counter(f"{r['strength']}.{r['state']}"
                                                          for (_, e), r in original.items() if e == ep).items())),
            "clock_aware_sensitivity": dict(sorted(Counter(f"{r['strength']}.{r['state']}"
                                                           for (_, e), r in supplemental.items() if e == ep).items())),
        }
    roles = {}
    for task in TASKS:
        q_ids = delivered(q[task])
        s = [delivered(support[task, slot]) for slot in ("S1", "S2", "S3")]
        roles[task] = {"opening_prompt_exact_all_roles": all(x[0] == q_ids[0] for x in s),
                       "support_histories_with_identical_delivered_user_turn_sequence": sum(x == q_ids for x in s)}
    report = {
        "scope": "Append-only reader sensitivity. Primary reference archive unchanged. No rubric generation or grading.",
        "counts": reference_counts, "changes": deltas,
        "role_comparability": roles, "support_scope_annotations": support_summary["tasks"],
        "clock_recovered_count": len(clock["clock_rows"]),
        "distinct_direct_violated_tasks_with_clock": len({t for (t, _), r in supplemental.items()
                                                          if r["strength"] == "direct" and r["state"] == "violated"}),
        "distinct_direct_satisfied_tasks_with_clock": len({t for (t, _), r in supplemental.items()
                                                           if r["strength"] == "direct" and r["state"] == "satisfied"}),
    }
    out = HERE / "clock_comparison.json"
    seal(out, report)
    seal(HERE / "clock_comparison.lock.json", {"files": {str(p.relative_to(HERE)): sha(p) for p in [*release, out]}})
    print(reference_counts, [(r["task"], r["endpoint"], r["before"], r["after"]) for r in deltas], flush=True)


if __name__ == "__main__":
    main()
