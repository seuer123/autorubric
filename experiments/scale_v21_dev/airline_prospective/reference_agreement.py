"""Measure second-reader agreement on the first two roster entries per shard."""

from collections import Counter
from pathlib import Path

from experiment import lib, PLAN, ROSTER, TASKS
from query_source import read_query
from register import HERE, put, read


def cell(row):
    return row["task"], row["query"], row["endpoint"]


def main():
    lib.verify("reference")
    compared, input_paths = [], [HERE / "reference.lock.json"]
    for shard, tasks in ROSTER["reference_shards"].items():
        base = HERE / "reference" / f"{shard}.json"
        repeat = HERE / "reference" / f"repeat_{shard}.json"
        primary = {cell(r): r for r in read(base)["rows"]}
        second = read(repeat)
        assert second["shard"] == f"repeat_{shard}"
        rows = second["rows"]
        expected = {(t, TASKS[t]["model_heldout_query"]["record_id"], e) for t in tasks[:2] for e in PLAN["endpoints"]}
        assert len(rows) == len(expected) and {cell(r) for r in rows} == expected
        ids = {t: {r[0] for r in read_query(t)[2]} for t in tasks[:2]}
        for row in rows:
            assert set(row["witness_events"]) <= ids[row["task"]]
            current = primary[cell(row)]
            compared.append({"task": row["task"], "query": row["query"], "endpoint": row["endpoint"],
                             "primary": current["state"], "second": row["state"],
                             "primary_strength": current["strength"], "second_strength": row["strength"]})
        input_paths.append(repeat)
    output = HERE / "reference_agreement.json"
    put(output, {"checked_tasks": len({r["task"] for r in compared}), "cells": len(compared),
                 "state_matches": sum(r["primary"] == r["second"] for r in compared),
                 "primary_states": dict(Counter(r["primary"] for r in compared)), "rows": compared})
    lib.lock("reference_agreement", [Path(__file__), output, *input_paths])
    print(f"{read(output)['state_matches']}/{len(compared)} second-reader states matched")


if __name__ == "__main__":
    main()
