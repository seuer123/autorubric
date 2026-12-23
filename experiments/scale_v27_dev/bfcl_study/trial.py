"""Run a frozen BFCL pair-selection and operand-semantics comparison."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V26 = EXP / "scale_v26_dev" / "bfcl_study"
PAIR = HERE.parent / "bfcl_pair"
SEMANTIC = HERE.parent / "bfcl_semantics"
sys.path.insert(0, str(V26))
import expanded as old

worker, engine, prior = old.worker, old.engine, old.prior
read, write, sha = old.read, old.write, old.sha
V25, BASE, OVERLAY, NEW, REFERENCE = old.V25, old.BASE, old.OVERLAY, old.NEW, old.REFERENCE
ENDPOINTS, LIMIT = old.ENDPOINTS, old.LIMIT
PLAN = read(HERE / "protocol.json")
ARMS, DIAGNOSTIC_ARMS = tuple(PLAN["arms"]), tuple(PLAN["diagnostic_arms"])
DIAGNOSTIC = tuple(f"multi_turn_base_{n}" for n in PLAN["diagnostic_numbers"])

worker.RUN = worker.shared.RUN = engine.RUN = HERE
worker.wk.jdir = lambda _: HERE
worker.ARMS = engine.arms = ARMS


def roster():
    rows = read(BASE / "roster.json")
    seen = {r["task"] for r in read(V25 / "generation_index.json")} | set(read(V26 / "roster.json")["primary"])
    main = sorted(set(rows["new_reference_order"]) - seen)
    if len(main) != 7 or not set(DIAGNOSTIC) <= seen:
        raise ValueError("The declared primary remainder or diagnostic overlap has changed")
    return {"primary": main, "diagnostic": list(DIAGNOSTIC)}


def freeze():
    files = [Path(__file__), HERE / "protocol.json", HERE / "compare.py", V26 / "expanded.py",
             V26 / "roster.json", V26 / "design.lock.json", V26 / "generation.lock.json",
             V26 / "scoring.lock.json", V26 / "predictions.lock.json", V25 / "design.lock.json",
             V25 / "generation_index.json", V25 / "scoring.lock.json", V25 / "references.lock.json",
             V25 / "analyze.py", V25 / "study_run.py", OVERLAY / "delivery.lock.json",
             NEW / "delivery.lock.json"]
    protocol_roster = HERE / "roster.json"
    write(protocol_roster, roster())
    worker.lock("method", [*files, protocol_roster])
    worker.verify("method")


def assets(lock, relative):
    path = lock.parent / relative
    if read(lock)["files"].get(relative) != sha(path):
        raise ValueError(f"Input asset not matched by {lock.name}: {relative}")
    return path


def matching_history(phase):
    stages = ("design", "generation") if phase == "gen" else ("scoring", "predictions")
    files = {}
    for stage in stages:
        files.update(read(V26 / f"{stage}.lock.json")["files"])
    return [(V26, files)]


def add(phase, packet, archive):
    job = worker.makejob(phase, packet, archive)
    preflight = read(HERE / "preflight" / phase / f"{job}.json")
    if preflight["limit_bytes"] != LIMIT["request_bytes"]:
        raise ValueError("Original hard request budget was changed")
    return job


def support_file(task, role):
    relative = f"support/{task}/{role}.json"
    if role in old.NEW_ROLES:
        return assets(NEW / "material.lock.json", relative)
    original = assets(OVERLAY / "material.lock.json", relative)
    substitutions = read(OVERLAY / "privacy_addendum" / "results.json")["source_rows"]
    for row in substitutions:
        if row["file"] != relative:
            continue
        replacement = assets(OVERLAY / "delivery.lock.json", row["replacement_file"])
        if sha(original) != row["base_sha256"] or sha(replacement) != row["replacement_sha256"]:
            raise ValueError(f"Incorrect supplemental redaction of {task}/{role}")
        return replacement
    return original


def prepare():
    if (HERE / "design.lock.json").exists():
        worker.verify("design")
        return
    worker.verify("method")
    enrolled = read(HERE / "roster.json")
    candidates_file = assets(PAIR / "selection.lock.json", "selection.json")
    candidates = read(candidates_file)
    semantic_lock = SEMANTIC / "delivery.lock.json"
    card_file = assets(semantic_lock, "card.json")
    model_card = read(card_file)["model_context"]
    schemas = assets(BASE / "material.lock.json", "schemas.json")
    definitions = read(schemas)["declarations"]
    eligibility = {row["task"]: tuple((*old.OLD_ROLES, *[s for s in old.NEW_ROLES if row["roles"][s]["admitted"]]))
                   for row in read(assets(NEW / "material.lock.json", "admission.json"))["rows"]}
    model_q = read(BASE / "roster.json")["role_models"]["Q1"]
    archives = matching_history("gen")
    paths = [HERE / "method.lock.json", schemas, candidates_file, PAIR / "selection.lock.json",
             card_file, semantic_lock, OVERLAY / "privacy_addendum" / "results.json"]
    positions, specifications, source_inventory = [], {}, {}
    for stratum, cases in enrolled.items():
        for task in cases:
            task_file = assets(OVERLAY / "material.lock.json", f"tasks/{task}.json")
            paths.append(task_file)
            specification = specifications[task] = prior.spec(read(task_file), definitions)
            support_paths = {r: support_file(task, r) for r in eligibility[task]}
            supports = {r: read(p) for r, p in support_paths.items()}
            paths.extend(support_paths.values())
            if len(supports) < 5 or len({e["model"] for e in supports.values()}) != len(supports):
                raise ValueError(f"Invalid expanded Support pool for {task}")
            if any(e["role"] != r or e["task"] != task or e["model"] == model_q for r, e in supports.items()):
                raise ValueError(f"Support/Query isolation broke for {task}")
            choices = candidates[task]
            for mode in ("random", "coverage", "evidence"):
                chosen = choices[mode]
                if len(chosen) != 2 or len(set(chosen)) != 2 or not set(chosen) <= set(supports):
                    raise ValueError(f"Selector emitted an invalid pair for {task}/{mode}")
            source_inventory[task] = {"roles": list(supports), "files": {r: sha(p) for r, p in support_paths.items()},
                                      "pool_material_bytes": sum(p.stat().st_size for p in support_paths.values()),
                                      "pairs": {k: choices[k] for k in ("random", "coverage", "evidence")}}
            methods = ARMS if stratum == "primary" else DIAGNOSTIC_ARMS
            for arm in methods:
                job, pair = None, None
                if arm != "public_only":
                    mode = arm.split("_")[0]
                    pair = choices["evidence" if mode == "marginal" else mode]
                    semantic = arm.endswith("_semantic")
                    writing = PLAN["writing"] if semantic else prior.PROTOCOL["baseline_prompt"]
                    packet = {"instruction": worker.wk.GEN + " " + writing, "input": specification,
                              "support": [prior.native_view(supports[r], f"historical_{i}") for i, r in enumerate(pair, 1)]}
                    if semantic:
                        packet["field_meanings"] = model_card
                    job = add("gen", packet, archives)
                positions.append({"task": task, "stratum": stratum, "arm": arm, "pair": pair, "gen_id": job})
    for name, data in (("generation_index", positions), ("specifications", specifications), ("source_inventory", source_inventory)):
        p = HERE / f"{name}.json"
        write(p, data)
        paths.append(p)
    worker.lock("design", [*paths, *worker.prepped("gen")])
    print(len(positions), "logical positions,", len(engine.documents("gen")), "distinct generation packets", flush=True)


def generate():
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
    for row in read(HERE / "generation_index.json"):
        if row["arm"] == "public_only":
            rubric, missing = prior.PUBLIC_RULES, None
        else:
            out, missing = engine.outcome("gen", row["gen_id"])
            rubric = sorted(out["criteria"], key=lambda item: item["endpoint"]) if out else None
        rows.append({**row, "rubric": rubric, "generation_missing": missing})
    write(HERE / "rubrics.json", rows)
    write(HERE / "generation_costs.json", worker.account("gen", [(r["arm"], r["gen_id"]) for r in rows]))
    worker.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json",
                               HERE / "generation_costs.json", *engine.stage_files("gen")])


def score_inputs():
    if (HERE / "scoring.lock.json").exists():
        worker.verify("scoring")
        return
    worker.verify("generation")
    locked = read(V25 / "references.lock.json")["files"]
    if locked[str(REFERENCE.relative_to(EXP.parent))] != sha(REFERENCE):
        raise ValueError("The independent references changed")
    expected = {(r["task"], r["endpoint"]): r for r in read(REFERENCE)["rows"]}
    model_q = read(BASE / "roster.json")["role_models"]["Q1"]
    files, common, rows = [REFERENCE, V25 / "references.lock.json"], {}, []
    for task, specification in read(HERE / "specifications.json").items():
        path = assets(OVERLAY / "material.lock.json", f"query/{task}.json")
        files.append(path)
        query = read(path)
        if query["task"] != task or query["role"] != "Q1" or query["model"] != model_q:
            raise ValueError(f"Held-out Query identity changed for {task}")
        ids = {r["id"] for r in query["events"]}
        if any(not set(expected[task, e]["witness_events"]) <= ids for e in ENDPOINTS):
            raise ValueError(f"Independent reference witness is absent for {task}")
        common[task] = {
            "instruction": worker.wk.JUDGE + " " + prior.PROTOCOL["judge_addition"],
            "input": specification, "queries": [prior.native_view(query, "current")],
        }
    archives = matching_history("score")
    for item in read(HERE / "rubrics.json"):
        base = common[item["task"]]
        job = add("score", {**base, "rubric": item["rubric"]}, archives) if item["rubric"] else None
        rows.append({k: v for k, v in item.items() if k != "rubric"} |
                    {"common_query_digest": worker.key(base), "score_id": job})
    path = HERE / "score_index.json"
    write(path, rows)
    worker.lock("scoring", [HERE / "generation.lock.json", path, *files, *worker.prepped("score")])
    print(len(rows), "logical positions,", len(engine.documents("score")), "distinct score packets", flush=True)


def score():
    if (HERE / "predictions.lock.json").exists():
        worker.verify("predictions")
        return
    worker.verify("scoring")
    engine.call_all("score", LIMIT["workers"])
    slots = read(HERE / "score_index.json")
    rows = []
    for row in slots:
        result, missing = engine.outcome("score", row["score_id"])
        judgments = result["judgments"] if result else [
            {"endpoint": end, "state": None, "evidence": [], "reason": None} for end in ENDPOINTS
        ]
        rows.extend({**row, **j, "missing": row["generation_missing"] or missing} for j in judgments)
    write(HERE / "predictions.json", rows)
    write(HERE / "scoring_costs.json", worker.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    worker.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json",
                                *engine.stage_files("score")])
    print(len(rows), "prediction positions", dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    if worker.wk.MODEL != LIMIT["model"]:
        raise ValueError("Active model differs from the frozen baseline model")
    phases = {"freeze": freeze, "prepare": prepare, "gen": generate, "score_inputs": score_inputs, "score": score}
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=list(phases))
    phases[cli.parse_args().phase]()
