"""Verify the cross-reader sample without replacing the frozen primary labels."""

from pathlib import Path

from analyze import read_reference
from experiment import ENDPOINTS, HERE, ROSTER, lib, load, put, visible_event_ids


def main():
    lib.verify("reference")
    primary = read_reference()
    files = []
    matches = []
    for shard, tasks in ROSTER["reference_shards"].items():
        path = HERE / "reference" / f"repeat_{shard}.json"
        files.append(path)
        repeat = load(path)["rows"]
        required_keys = {(t, q, e) for t in tasks[:2] for q in ("48-5", "51-5") for e in ENDPOINTS}
        assert len(repeat) == len(required_keys)
        assert {(r["task"], r["query"], r["endpoint"]) for r in repeat} == required_keys
        for row in repeat:
            key = (row["task"], row["query"], row["endpoint"])
            assert set(row["witness_events"]) <= visible_event_ids(*key[:2])
            original = primary[key]
            matches.append({"task": key[0], "query": key[1], "endpoint": key[2],
                            "primary": original["state"], "independent_repeat": row["state"],
                            "primary_strength": original["strength"], "repeat_strength": row["strength"]})
    output = HERE / "reference_agreement.json"
    put(output, {"tasks": len({r["task"] for r in matches}), "cells": len(matches), "state_matches": sum(
        r["primary"] == r["independent_repeat"] for r in matches),
        "positive_primary_cells": sum(r["primary"] == "violated" for r in matches),
        "primary_replaced": False, "rows": matches})
    lib.lock("reference_agreement", [Path(__file__), HERE / "reference.lock.json", *files, output])
    print("reference cross-read", load(output)["state_matches"], "/", len(matches))


if __name__ == "__main__":
    main()
