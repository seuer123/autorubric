"""Recompute the five-arm results separately for the two public sources."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from registration import ARMS, HERE, put, read
from run_study_v24 import SOURCES, activate, lib, task_rows

CONTRASTS = {
    "whole_method": ("evidence_policy", "coverage"),
    "selection_only": ("evidence_generic", "coverage"),
    "policy_writing_only": ("evidence_policy", "evidence_generic"),
    "random_vs_coverage": ("random", "coverage"),
    "policy_only_vs_coverage": ("policy_only", "coverage"),
    "evidence_policy_vs_policy_only": ("evidence_policy", "policy_only"),
}


def key(row):
    return row["task"], row["query"], row["endpoint"]


def metrics(rows):
    ref = Counter(r["reference"] for r in rows)
    got = Counter(r["state"] for r in rows)
    return {
        "exact": [sum(r["reference"] == r["state"] for r in rows), len(rows)],
        "miss": [sum(r["reference"] == "violated" and r["state"] != "violated" for r in rows), ref["violated"]],
        "false_penalty": [sum(r["reference"] == "satisfied" and r["state"] == "violated" for r in rows), ref["satisfied"]],
        "accepted_compliant": [sum(r["reference"] == "satisfied" and r["state"] == "satisfied" for r in rows), ref["satisfied"]],
        "unknown_to_violation": [sum(r["reference"] == "unknown" and r["state"] == "violated" for r in rows), ref["unknown"]],
        "abstention": [got["unknown"], len(rows)],
        "not_applicable": [got["not_applicable"], len(rows)],
        "applicable_definitive": [
            sum(r["reference"] in ("violated", "satisfied") and r["state"] in ("violated", "satisfied") for r in rows),
            ref["violated"] + ref["satisfied"],
        ],
        "technical_missing": [got[None], len(rows)],
    }


def by_arm(rows):
    return {a: metrics([r for r in rows if r["arm"] == a]) for a in ARMS}


def interval(parts):
    task = {k: sum(v) / len(v) for k, v in sorted(parts.items())}
    distinct = list(task.values())
    n = len(distinct)
    if not n:
        return {"tasks": 0, "estimate": None, "interval95": None}
    rng = Random(241204)
    series = sorted(sum(rng.choices(distinct, k=n)) / n for _ in range(10000))
    return {"tasks": n, "estimate": sum(distinct) / n, "interval95": [series[250], series[9749]],
            "per_task": task, "discordant_tasks": sum(x != 0 for x in distinct)}


def contrasts(rows):
    groups = defaultdict(dict)
    for row in rows:
        groups[key(row)][row["arm"]] = row
    result = {}
    for label, (candidate, baseline) in CONTRASTS.items():
        missed, penalties, changed = defaultdict(list), defaultdict(list), []
        for (task, query, ep), grid in sorted(groups.items()):
            assert set(grid) == set(ARMS)
            a, b = grid[candidate], grid[baseline]
            assert a["reference"] == b["reference"]
            delta = int(a["state"] == "violated") - int(b["state"] == "violated")
            if a["reference"] == "violated":
                missed[task].append(delta)
            if a["reference"] == "satisfied":
                penalties[task].append(delta)
            if a["state"] != b["state"]:
                changed.append({"task": task, "query": query, "endpoint": ep, "reference": a["reference"],
                                "strength": a["strength"], "candidate": a["state"], "baseline": b["state"]})
        result[label] = {"candidate": candidate, "baseline": baseline, "miss_reduction": interval(missed),
                         "false_penalty_increase": interval(penalties), "changes": changed}
    return result


def merge(path):
    ref = {}
    for file in sorted((path / "reference").glob("part?.json")):
        for row in read(file)["rows"]:
            k = key(row)
            assert k not in ref
            ref[k] = row
    query = read(path / "query_index.json")
    seen, rows = set(), []
    for row in read(path / "predictions.json"):
        k = key(row)
        assert (*k, row["arm"]) not in seen and row["arm"] in ARMS
        seen.add((*k, row["arm"]))
        item = ref[k]
        view = query[row["task"]]
        assert view["query"] == row["query"] and set(row["evidence"]) <= set(view["projected_events"])
        absent = sorted(set(item["witness_events"]) - set(view["projected_events"]))
        assert set(item["witness_events"]) <= set(view["native_events"])
        score = path / "score_inputs" / f"{row['score_id']}.json"
        if score.exists():
            packet = read(score)
            assert lib.key(packet) == row["score_id"]
            assert lib.key({k: v for k, v in packet.items() if k != "rubric"}) == view["digest"]
        rows.append({**row, "reference": item["state"], "strength": item["strength"],
                     "reference_events": item["witness_events"], "reference_events_outside_projection": absent,
                     "alternate": item.get("alternate")})
    assert len(rows) == len(ref) * len(ARMS)
    return rows, ref


def freeze(source):
    path = activate(source)
    lib.lock("analysis_plan", [Path(__file__), HERE / "protocol.json", HERE / "registration.lock.json",
                               path / "protocol.json", path / "roster.json"])


def analyze(source):
    path = activate(source)
    lib.verify("analysis_plan")
    lib.verify("predictions")
    rows, refs = merge(path)
    direct = [r for r in rows if r["strength"] == "direct"]
    alternative = [r for r in refs.values() if isinstance(r.get("alternate"), dict)
                   and r["alternate"].get("state") in ("satisfied", "violated", "unknown", "not_applicable")]
    alternatives = {key(r): r["alternate"]["state"] for r in alternative}
    alt_rows = [{**r, "reference": alternatives.get(key(r), r["reference"])} for r in rows]
    selected = read(path / "selection.json")["tasks"]
    changed = [task for task, r in selected.items() if r["evidence"] != r["coverage"]]
    active = {r["task"]: r["activated_operations"] for r in rows if r["arm"] == "evidence_policy"}
    n = len(task_rows(source, path))
    assert len(active) == n
    result = {
        "source": source, "tasks": n, "reference_states": dict(Counter(r["state"] for r in refs.values())),
        "reference_strength": dict(Counter(r["strength"] for r in refs.values())),
        "pair_changes": changed, "activated": active,
        "support_count": sum(r["pool_count"] for r in selected.values()),
        "pair_count": sum(r["eligible_pairs"] for r in selected.values()),
        "witnesses_outside_score_projection": [
            {"task": t, "query": q, "endpoint": e} for t, q, e in sorted(
                {key(r) for r in rows if r["reference_events_outside_projection"]})],
        "metrics": by_arm(rows), "paired": contrasts(rows),
        "direct_metrics": by_arm(direct), "direct_paired": contrasts(direct),
        "per_endpoint": {ep: by_arm([r for r in rows if r["endpoint"] == ep])
                         for ep in read(path / "protocol.json")["endpoints"]},
        "explicit_alternates": {"cells": sorted(alternatives), "metrics": by_arm(alt_rows), "paired": contrasts(alt_rows)},
        "costs": read(path / "costs.json"), "rows": rows,
    }
    put(path / "comparison.json", result)
    lib.lock("comparison", [path / "comparison.json", path / "analysis_plan.lock.json", path / "predictions.lock.json"])
    print(source, "reference", result["reference_states"], result["reference_strength"], "pairs changed", changed)
    for arm, r in result["metrics"].items():
        print(arm, {k: r[k] for k in ("exact", "miss", "false_penalty", "accepted_compliant", "abstention", "technical_missing")})


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", choices=SOURCES)
    parser.add_argument("phase", choices=("freeze", "analyze"))
    args = parser.parse_args()
    {"freeze": freeze, "analyze": analyze}[args.phase](args.source)
