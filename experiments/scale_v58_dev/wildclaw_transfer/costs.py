"""Recover source and model cost separately for logical arms and physical calls."""

from argparse import ArgumentParser
from collections import Counter
from time import process_time_ns

from run import ARMS, HERE, independent_lock, locked_plan, materials, read, seal
from route import choose


def costs_by_phase(phase, rows):
    group_keys = {a: set() for a in ARMS}
    wire = {}
    for row in rows:
        if row.get("key"):
            group_keys[row["arm"]].add(row["key"])
            wire[row["key"]] = row["wire_bytes"]

    attempts = {h: [read(p) for p in sorted((HERE / "attempts" / phase / h).glob("[12].json"))] for h in wire}

    def for_keys(keys):
        usage = Counter()
        failure = missing_usage = attempted_wire = count = 0
        for key in sorted(keys):
            for attempt in attempts[key]:
                count += 1
                failure += attempt["status"] != "ok"
                missing_usage += not bool(attempt.get("usage"))
                usage.update(attempt.get("usage", {}))
                attempted_wire += wire[key]
        return {"unique_keys": len(keys), "attempts": count, "failed_attempts": failure,
                "attempts_without_usage": missing_usage, "attempted_prompt_utf8_bytes": attempted_wire,
                "observed_usage": dict(usage)}

    return {"logical_requests": len(rows), "per_arm_pool": {a: for_keys(keys) for a, keys in group_keys.items()},
            "physical_union": for_keys(set(wire))}


def build(record_timing):
    design = locked_plan()
    gate = read(HERE / "admission.json")
    supports, queries, selections = materials()
    plans = HERE / "scoring_design.json"
    timings = HERE / "selection_profile.json"
    if record_timing and not timings.exists():
        time_by_task = {}
        for task, persisted in selections.items():
            started = process_time_ns()
            calculated = choose(task, {s: packet for (t, s), (_, packet) in supports.items() if t == task})
            time_by_task[task] = process_time_ns() - started
            assert all(calculated[k] == persisted[k] for k in ("coverage", "candidate", "strict", "random", "all_pairs"))
        seal(timings, {"scope": "Existing capped-packet selection CPU measured by a single deterministic local replay.",
                       "full_pool_cpu_ns_by_task": time_by_task})
    gen = design["requests"] if gate["scoring_eligible"] else []
    score = read(plans)["requests"] if plans.exists() else []
    support_rows = [r for r, _ in supports.values()]
    query_rows = [r for r, _ in queries.values()]
    return {"source": {"unique_support_objects": len(support_rows), "unique_query_objects": len(query_rows),
                       "support_source_bytes": sum(r["source_bytes"] for r in support_rows),
                       "query_source_bytes": sum(r["source_bytes"] for r in query_rows),
                       "support_observed_gets": sum(r.get("network_gets", 0) for r in support_rows),
                       "scope": "Role-object source sizes are unique source bytes. Reader inspection and auxiliary artifacts are outside the model usage table."},
            "selection_local_profile": read(timings), "generation": costs_by_phase("gen", gen),
            "scoring": costs_by_phase("score", score)}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    path = HERE / "costs.json"
    data = build(args.write)
    if args.write:
        seal(path, data)
    assert read(path) == data
    for phase in ("generation", "scoring"):
        print(phase, data[phase]["physical_union"])
