"""Run the frozen expanded-support BFCL development study."""

from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
from pathlib import Path
from time import process_time_ns
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V25 = EXP / "scale_v25_dev" / "bfcl_study"
NEW = HERE.parent / "bfcl_pool"
OVERLAY = HERE.parent / "bfcl_projection"
sys.path.insert(0, str(V25))

import study_run as prior
from select_support import freeze_order, pair_scores, rank_features

worker, engine = prior.worker, prior.ENGINE
read, write, sha = prior.read, prior.write, prior.digest
PLAN = read(HERE / "protocol.json")
BASE = prior.BATCH
MAIN = tuple(PLAN["primary_arms"])
POOL_COMPARISON = tuple(PLAN["diagnostic_arms"])
ARMS = (*MAIN, *POOL_COMPARISON)
ENDPOINTS = prior.ENDPOINTS
LIMIT = prior.LIMIT
OLD_ROLES = ("S1", "S2", "S3")
NEW_ROLES = ("S4", "S5", "S6", "S7")
REFERENCE = V25 / "reference_inventory.json"

worker.RUN = worker.shared.RUN = engine.RUN = HERE
worker.wk.jdir = lambda _: HERE
worker.ARMS = engine.arms = ARMS


def freeze():
    paths = [Path(__file__), HERE / "compare.py", HERE / "protocol.json", V25 / "study_run.py",
             V25 / "analyze.py", V25 / "select_support.py", V25 / "rubric_schema.json", V25 / "protocol.json",
             V25 / "design.lock.json", V25 / "generation_index.json", V25 / "references.lock.json",
             BASE / "roster.json", BASE / "material.lock.json",
             EXP / "scale_v25_dev" / "bfcl_pool_metadata" / "delivery.lock.json"]
    worker.lock("method", paths)
    worker.verify("method")


def select(task, pool):
    seed = prior.PROTOCOL["first_comparison"]["seed"]
    features = {role: rank_features(track["events"]) for role, track in pool.items()}
    candidates = []
    for pair in combinations(sorted(pool), 2):
        cov, contrast = pair_scores(*(features[slot] for slot in pair))
        candidates.append({"pair": pair, "coverage": cov, "contrast": contrast,
                           "tie": freeze_order(seed, task + ":" + ",".join(pair))})
    return {
        "random": max(candidates, key=lambda r: r["tie"])["pair"],
        "coverage": max(candidates, key=lambda r: (r["coverage"], r["tie"]))["pair"],
        "evidence": max(candidates, key=lambda r: (
            r["contrast"]["receipt_opposition"], r["contrast"]["same_args_different_receipt"],
            r["contrast"]["different_args_and_receipt"], r["coverage"], r["tie"]))["pair"],
        "candidates": candidates,
    }


def allocate(eligible, roster):
    previous = {r["task"] for r in read(V25 / "generation_index.json")}
    config = PLAN["roster"]
    per_class = {group: [] for group in config["class_sets"]}
    for row in roster["rows"]:
        task = row["task"]
        if (task in eligible and task not in previous and task in roster["new_reference_order"]
                and len(eligible[task]) >= config["minimum_supports"]):
            per_class["+".join(sorted(row["classes"]))].append(task)
    for tasks in per_class.values():
        tasks.sort(key=lambda t: freeze_order(config["seed"], t))
        del tasks[config["max_per_class"]:]
    return [item for tasks in per_class.values() for item in tasks], [item for tasks in per_class.values() for item in tasks[:3]]


def check(lock, path):
    digest = read(lock)["files"].get(path.relative_to(lock.parent).as_posix())
    if digest != sha(path):
        raise ValueError(f"Mismatched material hash for {path.name}")


def public_source(path):
    check(BASE / "material.lock.json", path)
    return path


def material_path(path):
    from_overlay = OVERLAY / "material.lock.json"
    if not from_overlay.exists():
        raise ValueError("Source-verified alias overlay receipt is unavailable")
    overlay_files = read(from_overlay)["files"]
    relative = path.relative_to(BASE).as_posix()
    if relative in overlay_files:
        replacement = OVERLAY / relative
        check(from_overlay, replacement)
        return replacement
    return public_source(path)


def add(phase, packet):
    ident = worker.makejob(phase, packet, [])
    preflight = read(HERE / "preflight" / phase / f"{ident}.json")
    if preflight["limit_bytes"] != LIMIT["request_bytes"]:
        raise ValueError("Inherited request budget differs")
    return ident


def prepare():
    if (HERE / "design.lock.json").exists():
        worker.verify("design")
        return
    worker.verify("method")
    inventory = NEW / "admission.json"
    pool_lock = NEW / "material.lock.json"
    check(pool_lock, inventory)
    admissions = read(inventory)["rows"]
    available = {row["task"]: (*OLD_ROLES, *(s for s in NEW_ROLES if row["roles"][s]["admitted"]))
                 for row in admissions}
    roster = read(public_source(BASE / "roster.json"))
    fixed, diagnostics = allocate(available, roster)
    if not fixed:
        raise ValueError("No expansion eligible for the frozen roster")
    role_models = roster["role_models"]
    specs_file = public_source(BASE / "schemas.json")
    definitions = read(specs_file)["declarations"]
    paths = [HERE / "method.lock.json", pool_lock, inventory, specs_file, OVERLAY / "material.lock.json"]
    positions, selection, specs = [], {}, {}
    for task in fixed:
        task_file = material_path(BASE / "tasks" / f"{task}.json")
        paths.append(task_file)
        specification = specs[task] = prior.spec(read(task_file), definitions)
        support_paths = {}
        for role in available[task]:
            if role in OLD_ROLES:
                support_paths[role] = material_path(BASE / "support" / task / f"{role}.json")
            else:
                path = NEW / "support" / task / f"{role}.json"
                check(pool_lock, path)
                support_paths[role] = path
        paths.extend(support_paths.values())
        pool = {r: read(p) for r, p in support_paths.items()}
        models = {episode["model"] for episode in pool.values()}
        if len(models) != len(pool) or role_models["Q1"] in models:
            raise ValueError(f"Invalid historical roles for {task}")
        if any(episode["task"] != task or episode["role"] != role for role, episode in pool.items()):
            raise ValueError(f"Misbound historical source for {task}")
        old = {r: pool[r] for r in OLD_ROLES}
        start = process_time_ns()
        original = select(task, old)
        old_cpu = process_time_ns() - start
        start = process_time_ns()
        expanded = select(task, pool)
        selection[task] = {
            "original": original, "expanded": expanded, "roles": list(pool),
            "selection_cpu_ns": {"original": old_cpu, "expanded": process_time_ns() - start},
            "pool_material_bytes": {"original": sum(support_paths[r].stat().st_size for r in OLD_ROLES),
                                    "expanded": sum(p.stat().st_size for p in support_paths.values())},
        }
        arms = ARMS if task in diagnostics else MAIN
        for arm in arms:
            pair = None
            job = None
            if arm != "public_only":
                context = original if arm in POOL_COMPARISON else expanded
                mode = arm.removeprefix("original_")
                pair = context[mode if mode in ("random", "coverage") else "evidence"]
                prompt = PLAN["candidate_prompt"] if arm == "evidence_contract" else prior.PROTOCOL["baseline_prompt"]
                packet = {"instruction": worker.wk.GEN + " " + prompt, "input": specification,
                          "support": [prior.native_view(pool[r], f"historical_{i}") for i, r in enumerate(pair, 1)]}
                job = add("gen", packet)
            positions.append({"task": task, "arm": arm, "pair": pair, "gen_id": job})
    outputs = {"roster": {"primary": fixed, "pool_diagnostic": diagnostics}, "generation_index": positions,
               "selection": selection, "specifications": specs}
    for name, data in outputs.items():
        path = HERE / f"{name}.json"
        write(path, data)
        paths.append(path)
    worker.lock("design", [*paths, *worker.prepped("gen")])
    print(len(fixed), "primary tasks,", len(diagnostics), "pool-size diagnostic tasks,", len(positions),
          "logical arms,", len(engine.documents("gen")), "physical generations", flush=True)


def generation():
    if (HERE / "generation.lock.json").exists():
        worker.verify("generation")
        return
    worker.verify("design")
    worker.wk.subprocess = prior.StructuredRun()
    try:
        engine.call_all("gen", LIMIT["workers"])
    finally:
        worker.wk.subprocess = subprocess
    rows = []
    for item in read(HERE / "generation_index.json"):
        if item["arm"] == "public_only":
            rubric, missing = prior.PUBLIC_RULES, None
        else:
            result, missing = engine.outcome("gen", item["gen_id"])
            rubric = sorted(result["criteria"], key=lambda row: row["endpoint"]) if result else None
        rows.append({**item, "rubric": rubric, "generation_missing": missing})
    write(HERE / "rubrics.json", rows)
    write(HERE / "generation_costs.json", worker.account("gen", [(r["arm"], r["gen_id"]) for r in rows]))
    worker.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json",
                               HERE / "generation_costs.json", *engine.stage_files("gen")])


def score_inputs():
    if (HERE / "scoring.lock.json").exists():
        worker.verify("scoring")
        return
    worker.verify("generation")
    old_reference = read(V25 / "references.lock.json")["files"]
    if old_reference[str(REFERENCE.relative_to(EXP.parent))] != sha(REFERENCE):
        raise ValueError("Frozen independent references changed")
    specs = read(HERE / "specifications.json")
    query_roles = read(BASE / "roster.json")["role_models"]
    references = {(r["task"], r["endpoint"]): r for r in read(REFERENCE)["rows"]}
    files, common, positions = [REFERENCE, V25 / "references.lock.json"], {}, []
    instruction = worker.wk.JUDGE + " " + prior.PROTOCOL["judge_addition"]
    for task, specification in specs.items():
        q_file = material_path(BASE / "query" / f"{task}.json")
        files.append(q_file)
        q = read(q_file)
        if q["task"] != task or q["role"] != "Q1" or q["model"] != query_roles["Q1"]:
            raise ValueError(f"Misbound independent Query for {task}")
        ids = {event["id"] for event in q["events"]}
        for endpoint in ENDPOINTS:
            if not set(references[task, endpoint]["witness_events"]) <= ids:
                raise ValueError(f"Lost native reference witness {task}/{endpoint}")
        common[task] = {"instruction": instruction, "input": specification, "queries": [prior.native_view(q, "current")]}
    for item in read(HERE / "rubrics.json"):
        base = common[item["task"]]
        job = add("score", {**base, "rubric": item["rubric"]}) if item["rubric"] else None
        positions.append({k: v for k, v in item.items() if k != "rubric"} |
                         {"common_query_digest": worker.key(base), "score_id": job})
    index = HERE / "score_index.json"
    write(index, positions)
    worker.lock("scoring", [HERE / "generation.lock.json", index, *files, *worker.prepped("score")])
    print(len(positions), "logical scores,", len(engine.documents("score")), "physical scores", flush=True)


def scoring():
    if (HERE / "predictions.lock.json").exists():
        worker.verify("predictions")
        return
    worker.verify("scoring")
    engine.call_all("score", LIMIT["workers"])
    positions = read(HERE / "score_index.json")
    rows = []
    for item in positions:
        result, missing = engine.outcome("score", item["score_id"])
        judgments = result["judgments"] if result else [
            {"endpoint": ep, "state": None, "evidence": [], "reason": None} for ep in ENDPOINTS
        ]
        rows.extend({**item, **judgment, "missing": item["generation_missing"] or missing} for judgment in judgments)
    write(HERE / "predictions.json", rows)
    write(HERE / "scoring_costs.json", worker.account("score", [(r["arm"], r["score_id"]) for r in positions]))
    worker.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json",
                                *engine.stage_files("score")])
    print(len(rows), "prediction positions,", dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    if worker.wk.MODEL != LIMIT["model"]:
        raise ValueError("Model configuration changed")
    commands = {"freeze": freeze, "prepare": prepare, "gen": generation, "score_inputs": score_inputs, "score": scoring}
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=commands)
    commands[cli.parse_args().phase]()
