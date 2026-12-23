"""Verify the predefined cross-reader sample without replacing primary labels."""

from pathlib import Path

from registration import HERE, put, read
from run_study_v24 import activate, lib


def key(r):
    return r["task"], r["query"], r["endpoint"]


def main():
    path = activate("shopping")
    lib.verify("reference")
    repeat = path / "reference" / "repeat_part2.json"
    primary = path / "reference" / "part2.json"
    expected = set(read(path / "roster.json")["reference_shards"]["part2"][:2])
    endpoints = read(path / "protocol.json")["endpoints"]
    source = read(repeat)
    assert source["shard"] == "repeat_part2"
    assert {r["task"] for r in source["rows"]} == expected
    assert len({key(r) for r in source["rows"]}) == len(source["rows"]) == len(expected) * len(endpoints)
    lookup = {key(r): r for r in read(primary)["rows"]}
    indices = read(path / "query_index.json")
    compared = []
    for row in source["rows"]:
        locked = lookup[key(row)]
        assert set(row["witness_events"]) <= set(indices[row["task"]]["native_events"])
        compared.append({k: row[k] for k in ("task", "query", "endpoint")} |
                        {"primary": locked["state"], "repeat": row["state"],
                         "repeat_strength": row["strength"], "repeat_alternate": row.get("alternate")})
    target = path / "reader_agreement.json"
    put(target, {"fixed_tasks": sorted(expected), "cells": len(compared),
                 "agreements": sum(r["primary"] == r["repeat"] for r in compared),
                 "primary_replaced": False, "rows": compared})
    lib.lock("reader_agreement", [Path(__file__), target, repeat, primary, path / "reference.lock.json",
                                  path / "scoring.lock.json"])
    print(read(target)["agreements"], "/", len(compared), flush=True)


if __name__ == "__main__":
    main()
