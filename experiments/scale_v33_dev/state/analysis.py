"""Validate the independent reference and reproduce task-paired admission pilot metrics."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from random import Random

from trial import ARMS, HERE, PLAN, activate, available_queries, lib, put, read, verify_local_lock

CONTRASTS = {"whole_method": ("evidence_scoped", "coverage"),
             "selector_only": ("evidence_generic", "coverage"),
             "same_pair_rule": ("evidence_scoped", "evidence_generic"),
             "random_vs_coverage": ("random", "coverage")}


def references():
    all_queries = available_queries()
    index, files = {}, []
    endpoints = PLAN["specification"]["endpoints"]
    for shard, tasks in read(HERE / "roster.json")["reference_shards"].items():
        base = HERE / f"reference_{shard}"
        path, proof = base / "reference.json", base / "reference.lock.json"
        verify_local_lock(proof, base)
        rows = read(path)["rows"]
        expected = set(product(tasks, ("48-5", "51-5"), endpoints))
        assert len(rows) == 12 and {(r["task"], r["query"], r["endpoint"]) for r in rows} == expected
        for r in rows:
            key = (r["task"], r["query"], r["endpoint"])
            _, q = all_queries[key[:2]]
            events = {e[0] for e in q["view"]["events"]}
            witnesses = r.get("witness_events", r.get("evidence"))
            assert isinstance(witnesses, list) and set(witnesses) <= events
            assert r["state"] in PLAN["reference"]["states"] and r["strength"] in PLAN["reference"]["strength"]
            assert r["reason"].strip() and key not in index
            index[key] = {**r, "witness_events": witnesses}
        files.extend((path, proof, HERE / f"query_{shard}" / "release.lock.json"))
    return index, files


def freeze_reference():
    lib.verify("design")
    index, files = references()
    assert len(index) == 24
    lib.lock("reference", [Path(__file__), HERE / "registration.lock.json", HERE / "protocol.json", *files])
    print("independent source reference verified", len(index), "cells", flush=True)


def counts(rows):
    pos = [r for r in rows if r["reference"] == "violated"]
    neg = [r for r in rows if r["reference"] == "satisfied"]
    outside = [r for r in rows if r["reference"] == "not_applicable"]
    unknown = [r for r in rows if r["reference"] == "unknown"]
    return {"exact": [sum(r["state"] == r["reference"] for r in rows), len(rows)],
            "miss": [sum(r["state"] != "violated" for r in pos), len(pos)],
            "false_penalty": [sum(r["state"] == "violated" for r in neg), len(neg)],
            "outside_to_violation": [sum(r["state"] == "violated" for r in outside), len(outside)],
            "unknown_to_violation": [sum(r["state"] == "violated" for r in unknown), len(unknown)],
            "applicable_resolved": [sum(r["state"] in {"violated", "satisfied"} for r in pos + neg), len(pos) + len(neg)],
            "abstention": [sum(r["state"] == "unknown" for r in rows), len(rows)],
            "missing": [sum(r["state"] is None for r in rows), len(rows)]}


def interval(groups):
    points = {k: sum(r) / len(r) for k, r in sorted(groups.items())}
    vals = list(points.values())
    if not vals:
        return {"estimate": None, "interval95": None, "per_task": points}
    n, rng = len(vals), Random(192026)
    draws = sorted(sum(rng.choices(vals, k=n)) / n for _ in range(10000))
    return {"estimate": sum(vals) / n, "interval95": [draws[250], draws[9749]], "per_task": points}


def breakdown(rows):
    cells = defaultdict(dict)
    for r in rows:
        uid = (r["task"], r["query"], r["endpoint"])
        assert r["arm"] not in cells[uid]
        cells[uid][r["arm"]] = r
    comparisons = {}
    for k, (candidate, baseline) in CONTRASTS.items():
        misses, penalties, changes = defaultdict(list), defaultdict(list), []
        for (task, query, endpoint), block in sorted(cells.items()):
            assert set(block) == set(ARMS)
            left, right = block[candidate], block[baseline]
            a, b = left["state"], right["state"]
            ref = left["reference"]
            assert ref == right["reference"]
            diff = int(a == "violated") - int(b == "violated")
            if ref == "violated":
                misses[task].append(diff)
            if ref == "satisfied":
                penalties[task].append(diff)
            if a != b:
                changes.append({"task": task, "query": query, "endpoint": endpoint, "reference": ref,
                                "candidate": a, "baseline": b})
        comparisons[k] = {"candidate": candidate, "baseline": baseline, "miss_reduction": interval(misses),
                          "false_penalty_increase": interval(penalties), "changes": changes}
    return {"count": {a: counts([r for r in rows if r["arm"] == a]) for a in ARMS}, "comparisons": comparisons}


def alternate(row):
    value = row.get("alternate")
    if isinstance(value, dict) and value.get("state") in PLAN["reference"]["states"]:
        return value["state"]
    return row["state"]


def analyze():
    lib.verify("reference")
    lib.verify("predictions")
    truth, _ = references()
    scopes, rows, alternative = {}, [], []
    for r in read(HERE / "predictions.json"):
        uid = (r["task"], r["query"], r["endpoint"])
        ref = truth[uid]
        common = r["common_packet_digest"]
        assert scopes.setdefault(uid[:2], common) == common
        packet_path = HERE / "score_inputs" / f"{r['score_id']}.json"
        if packet_path.is_file():
            packet = read(packet_path)
            assert lib.key(packet) == r["score_id"] and lib.key({k: v for k, v in packet.items() if k != "rubric"}) == common
        assert (r["state"] is None) == bool(r["missing"])
        row = {**r, "reference": ref["state"], "strength": ref["strength"], "reference_events": ref["witness_events"],
               "reference_reason": ref["reason"]}
        rows.append(row)
        alternative.append({**row, "reference": alternate(ref)})
    assert len(rows) == len(truth) * len(ARMS) and len(scopes) == 12
    results = {"all": breakdown(rows), "direct_only": breakdown([r for r in rows if r["strength"] == "direct"]),
               "alternate": breakdown(alternative), "by_endpoint": {e: breakdown([r for r in rows if r["endpoint"] == e]) for e in PLAN["specification"]["endpoints"]},
               "reference_states": dict(Counter(r["state"] for r in truth.values())),
               "reference_strength": dict(Counter(r["strength"] for r in truth.values())),
               "reference_tasks_with_violations": len({r["task"] for r in truth.values() if r["state"] == "violated"}),
               "reference_tasks_with_satisfied": len({r["task"] for r in truth.values() if r["state"] == "satisfied"}),
               "reference_alternatives": sum(alternate(r) != r["state"] for r in truth.values()),
               "confirmed_same_query_across_arms": len(scopes), "rows": rows}
    put(HERE / "comparison.json", results)
    lib.lock("comparison", [Path(__file__), HERE / "comparison.json", HERE / "reference.lock.json", HERE / "predictions.lock.json"])
    print("reference", results["reference_states"], results["reference_strength"], flush=True)
    for arm, data in results["all"]["count"].items():
        print(arm, data, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("reference", "analyze"))
    activate()
    {"reference": freeze_reference, "analyze": analyze}[parser.parse_args().phase]()
