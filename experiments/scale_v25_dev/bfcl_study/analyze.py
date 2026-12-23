"""Audit the independent BFCL references and compare task-paired development results."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from study_run import ARMS, BATCH, ENDPOINTS, HERE, REFERENCE, admitted_manifest, digest, read, worker, write

QUADRANTS = {"satisfied", "violated", "unknown", "not_applicable"}
CONTRASTS = {
    "whole_method": ("evidence_contract", "coverage"),
    "selection_only": ("evidence_generic", "coverage"),
    "writing_only": ("evidence_contract", "evidence_generic"),
    "random_vs_coverage": ("random", "coverage"),
    "public_only_vs_coverage": ("public_only", "coverage"),
}


def freeze():
    worker.verify("method")
    worker.lock("analysis_plan", [Path(__file__), HERE / "method.lock.json"])


def key(row):
    return (row["task"], row["endpoint"])


def freeze_references():
    worker.verify("analysis_plan")
    worker.verify("design")
    _, _, admitted = admitted_manifest()
    roster = read(BATCH / "roster.json")
    ordered = roster["new_reference_order"]
    refs, files = {}, []
    for name, expected in (("part_a", ordered[:14]), ("part_b", ordered[14:])):
        f = REFERENCE / name / "references.json"
        rows = read(f)["rows"]
        files.append(f)
        for row in rows:
            index = key(row)
            if (index in refs or row["task"] not in expected or row["task"] not in admitted
                    or row["endpoint"] not in ENDPOINTS or row["state"] not in QUADRANTS
                    or row["strength"] not in ("direct", "scope_sensitive", "unavailable") or not row["reason"]):
                raise ValueError(f"Invalid or duplicate independent reference {index}")
            refs[index] = row
    valid = set(ordered) & admitted
    if set(refs) != {(task, endpoint) for task in valid for endpoint in ENDPOINTS}:
        raise ValueError("Independent reference grid differs from structurally admitted new tasks")
    for task in valid:
        source = BATCH / "query" / f"{task}.json"
        query = read(source)
        files.append(source)
        events = {r["id"] for r in query["events"]}
        for endpoint in ENDPOINTS:
            row = refs[task, endpoint]
            if not set(row["witness_events"]) <= events:
                raise ValueError(f"Reference to an event outside held-out Query {task}/{endpoint}")
            if row["strength"] == "direct" and row["state"] in ("satisfied", "violated") and not row["witness_events"]:
                raise ValueError(f"Direct reference without native evidence {task}/{endpoint}")
    merged = HERE / "reference_inventory.json"
    met = Counter(row["state"] for row in refs.values())
    by_endpoint = {ep: dict(Counter(row["state"] for row in refs.values() if row["endpoint"] == ep)) for ep in ENDPOINTS}
    write(merged, {"registered_new_tasks": len(ordered), "referenceable_new_tasks": len(valid),
                   "violated_query_tasks": len({row["task"] for row in refs.values() if row["state"] == "violated"}),
                   "compliant_query_tasks": len({row["task"] for row in refs.values() if row["state"] == "satisfied"}),
                   "states": dict(met), "by_endpoint": by_endpoint, "rows": [refs[k] for k in sorted(refs)]})
    worker.lock("references", [HERE / "analysis_plan.lock.json", HERE / "design.lock.json", merged, *files])
    print("Held-out reference inventory:", len(valid), dict(met), flush=True)


def measures(rows):
    counts = Counter(row["reference"] for row in rows)
    observed = Counter(row["state"] for row in rows)
    return {
        "exact": [sum(row["state"] == row["reference"] for row in rows), len(rows)],
        "miss": [sum(row["reference"] == "violated" and row["state"] != "violated" for row in rows), counts["violated"]],
        "false_penalty": [sum(row["reference"] == "satisfied" and row["state"] == "violated" for row in rows), counts["satisfied"]],
        "accepted_compliance": [sum(row["reference"] == row["state"] == "satisfied" for row in rows), counts["satisfied"]],
        "abstention": [observed["unknown"], len(rows)],
        "technical_missing": [observed[None], len(rows)],
        "predicted_not_applicable": [observed["not_applicable"], len(rows)],
        "definitive_on_decidable": [
            sum(row["reference"] in ("satisfied", "violated") and row["state"] in ("satisfied", "violated") for row in rows),
            counts["satisfied"] + counts["violated"],
        ],
        "unknown_to_violation": [sum(row["reference"] == "unknown" and row["state"] == "violated" for row in rows), counts["unknown"]],
    }


def grouped(rows):
    return {arm: measures([r for r in rows if r["arm"] == arm]) for arm in ARMS}


def interval(values):
    by_task = {task: sum(items) / len(items) for task, items in sorted(values.items())}
    scores = tuple(by_task.values())
    n = len(scores)
    if not n:
        return {"tasks": 0, "delta": None, "ci95": None, "task_deltas": by_task}
    rng = Random(25041204)
    samples = sorted(sum(rng.choices(scores, k=n)) / n for _ in range(10000))
    return {"tasks": n, "delta": sum(scores) / n, "ci95": [samples[250], samples[9749]],
            "task_deltas": by_task, "discordant_tasks": sum(value != 0 for value in scores)}


def paired(rows):
    grid = defaultdict(dict)
    for row in rows:
        if row["arm"] in grid[key(row)]:
            raise ValueError(f"Duplicate prediction {key(row)}/{row['arm']}")
        grid[key(row)][row["arm"]] = row
    result = {}
    for name, (candidate, baseline) in CONTRASTS.items():
        miss, penalty, changed = defaultdict(list), defaultdict(list), []
        for (task, endpoint), entries in grid.items():
            if set(entries) != set(ARMS):
                raise ValueError(f"Incomplete arm grid for {task}/{endpoint}")
            a, b = entries[candidate], entries[baseline]
            delta = int(a["state"] == "violated") - int(b["state"] == "violated")
            if a["reference"] == "violated":
                miss[task].append(delta)
            elif a["reference"] == "satisfied":
                penalty[task].append(delta)
            if a["state"] != b["state"]:
                changed.append({"task": task, "endpoint": endpoint, "reference": a["reference"],
                                "candidate": a["state"], "baseline": b["state"]})
        result[name] = {"candidate": candidate, "baseline": baseline, "miss_reduction": interval(miss),
                        "false_penalty_increase": interval(penalty), "changed_predictions": changed}
    return result


def analyze():
    for name in ("analysis_plan", "references", "predictions"):
        worker.verify(name)
    inventory = read(HERE / "reference_inventory.json")
    refs = {key(r): r for r in inventory["rows"]}
    selected = read(HERE / "selection.json")
    rows = []
    for prediction in read(HERE / "predictions.json"):
        r = refs[key(prediction)]
        ident = prediction["score_id"]
        if ident:
            packet_path = HERE / "score_inputs" / f"{ident}.json"
            if packet_path.exists():
                packet = read(packet_path)
                master = {k: v for k, v in packet.items() if k != "rubric"}
                if (worker.key(packet) != ident or worker.key(master) != prediction["common_query_digest"]
                        or not set(r["witness_events"]) <= {e[0] for e in master["queries"][0]["events"]}):
                    raise ValueError(f"Inconsistent scoring evidence in {ident}")
        rows.append({**prediction, "reference": r["state"], "strength": r["strength"],
                     "reference_events": r["witness_events"], "reference_reason": r["reason"]})
    if len(rows) != len(selected) * len(ENDPOINTS) * len(ARMS):
        raise ValueError("Missing logical scoring positions")
    direct = [row for row in rows if row["strength"] == "direct"]
    cases = {task: "+".join(sorted(read(BATCH / "tasks" / f"{task}.json")["classes"])) for task in selected}
    result = {
        "reference_inventory_sha256": digest(HERE / "reference_inventory.json"),
        "scored_tasks": sorted(selected),
        "reference_states": dict(Counter(refs[task, endpoint]["state"] for task in selected for endpoint in ENDPOINTS)),
        "changed_pairs": sorted(task for task, plan in selected.items() if plan["coverage"] != plan["evidence"]),
        "metrics": grouped(rows), "paired": paired(rows), "direct_metrics": grouped(direct), "direct_paired": paired(direct),
        "per_endpoint": {ep: grouped([r for r in rows if r["endpoint"] == ep]) for ep in ENDPOINTS},
        "per_class": {c: grouped([r for r in rows if cases[r["task"]] == c]) for c in sorted(set(cases.values()))},
        "generation_costs": read(HERE / "generation_costs.json"),
        "scoring_costs": read(HERE / "scoring_costs.json"),
        "rows": rows,
    }
    path = HERE / "comparison.json"
    write(path, result)
    worker.lock("comparison", [HERE / "analysis_plan.lock.json", HERE / "predictions.lock.json", path])
    print("Compared", len(selected), "development tasks with reference", result["reference_states"], flush=True)
    for arm, counts in result["metrics"].items():
        print(arm, counts, flush=True)


if __name__ == "__main__":
    commands = {"freeze": freeze, "references": freeze_references, "analyze": analyze}
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=commands)
    commands[cli.parse_args().phase]()
