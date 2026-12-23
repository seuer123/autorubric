"""Run the preregistered same-task Support experiment on the four old cases."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys
from time import process_time_ns

from packets import build_generation


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
DATA = EXP / "scale_v6_dev" / "prospective"
BASELINE = EXP / "scale_v6_dev" / "validation"
REGISTRATION = EXP / "scale_v37_dev" / "selection_capacity" / "specificity_registration.lock.json"
sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib


ENGINE = lib.old
read, save = lib.load, lib.save
NEW_ARMS = ("same_plain", "swap_plain", "same_indexed", "swap_indexed")
OLD_ARMS = ("coverage", "random")
ENDPOINTS = ("C", "R")


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(NEW_ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")


def registration():
    plan = read(REGISTRATION)
    for name, expected in plan["files"].items():
        path = (EXP / name).resolve()
        assert path.is_relative_to(EXP) and lib.sha(path) == expected, name
    return plan


def verify_archive(name):
    path = BASELINE / f"{name}.lock.json"
    lib.shared.verify(path)
    return path


def prepare():
    plan = registration()
    archive_design = verify_archive("design")
    archive_generation = verify_archive("generation")
    archive_scoring = verify_archive("evaluation_inputs")
    archive_scores = verify_archive("predictions")
    started = process_time_ns()
    slots, files = build_generation()
    elapsed = process_time_ns() - started
    targets = {r["task"] for r in plan["tasks"]}
    assert len(slots) == len(targets) * len(NEW_ARMS) == plan["limits"]["new_generations_max"]
    assert {(r["task"], r["arm"]) for r in slots} == {(q, a) for q in targets for a in NEW_ARMS}
    compiled = []
    for row in slots:
        packet = row["packet"]
        job = lib.makejob("gen", packet, [])
        assert lib.key(packet) == job
        compiled.append({**{k: v for k, v in row.items() if k != "packet"}, "gen_id": job})
    prep_cost = HERE / "preparation_cost.json"
    if not prep_cost.exists():
        docs = {Path(path) for path in files}
        save(prep_cost, {"generation_preparation_cpu_ns": elapsed,
                         "generation_source_artifacts": len(docs),
                         "generation_source_artifact_bytes": sum(p.stat().st_size for p in docs),
                         "fresh_archive_download_bytes": 0,
                         "scope": "Compiler and cited local artifacts including roles and branch manifests; acquired bytes are zero this round. Previously acquired content and v37 selection audit are shared development inputs."})
    config = {"engine_model": lib.wk.MODEL, "reasoning": "medium", "workers": 5,
              "limits": plan["limits"], "new_arms": list(NEW_ARMS), "archived_arms": list(OLD_ARMS),
              "reference": "Read the registered prior blind reference labels only after prediction lock.",
              "costs": "Charge each logical slot its measured attempts. Separately report union of exact fresh packets and historical baseline cost for these four targets.",
              "endpoint_scope": list(ENDPOINTS)}
    save(HERE / "plan.json", config)
    save(HERE / "gen_index.json", {"rows": compiled})
    bindings = [REGISTRATION, Path(__file__), HERE / "packets.py", HERE / "analyze.py", HERE / "plan.json",
                HERE / "gen_index.json", prep_cost, archive_design, archive_generation, archive_scoring, archive_scores,
                EXP / "scale_v7_dev" / "contract" / "study.py", EXP / "scale_v1" / "run_study.py",
                EXP / "scale_v2_dev" / "run.py", EXP / "scale_v3_dev" / "next_cohort" / "study" / "execute.py",
                EXP / "scale_v3_dev" / "fresh" / "method.py", *files, *lib.prepped("gen")]
    lib.lock("plan", bindings)
    print("Locked generation", len(compiled), "positions", len(ENGINE.documents("gen")), "unique jobs", flush=True)


def generate():
    lib.verify("plan")
    ENGINE.call_all("gen", read(HERE / "plan.json")["workers"])
    statuses, rubrics = [], {}
    for row in read(HERE / "gen_index.json")["rows"]:
        result, failure = ENGINE.outcome("gen", row["gen_id"])
        if result:
            criteria = result["criteria"]
            assert {r["endpoint"] for r in criteria} == set(ENDPOINTS)
            assert all(len(r["rule"].split()) <= 120 for r in criteria)
            rubrics[row["gen_id"]] = criteria
        statuses.append({"task": row["task"], "arm": row["arm"], "gen_id": row["gen_id"], "missing_reason": failure})
    save(HERE / "generation_status.json", {"rows": statuses})
    save(HERE / "rubrics.json", rubrics)
    lib.lock("generation", [HERE / "plan.lock.json", HERE / "generation_status.json", HERE / "rubrics.json",
                            *ENGINE.stage_files("gen")])
    print("Generation frozen", dict(Counter(r["missing_reason"] for r in statuses)), flush=True)


def prepared_queries():
    old_slots = {(r["task"], r["query"], r["arm"]): r for r in read(BASELINE / "score_index.json")}
    plan = registration()
    material = read(DATA / "materials.lock.json")["files"]
    for target in plan["tasks"]:
        task = target["task"]
        generation_path = DATA / "generation" / f"{task}.json"
        assert lib.sha(generation_path) == material[str(generation_path.relative_to(DATA))]
        info = lib.info(read(generation_path))
        for role in target["reference_roles"]:
            path = DATA / role["path"]
            assert lib.sha(path) == role["sha256"] == material[role["path"]]
            data = read(path)
            query = role["blind_query_alias"]
            assert data["query"]["trajectory_id"] == query and all(data[k] == info[k] for k in ("policy", "endpoints"))
            trace, lookup = ENGINE.frozen.evidence(data["query"], "current")
            shared = {"instruction": lib.wk.JUDGE, "input": info, "queries": [trace]}
            archived = {arm: old_slots[task, query, arm] for arm in OLD_ARMS}
            for old in archived.values():
                assert old["event_lookup"] == lookup
                if old["score_id"]:
                    old_path = BASELINE / "score_inputs" / f"{old['score_id']}.json"
                    old_packet = read(old_path)
                    assert lib.key(old_packet) == old["score_id"]
                    assert {k: v for k, v in old_packet.items() if k != "rubric"} == shared
            yield task, query, path, shared, lookup, archived


def prepare_scoring():
    lib.verify("generation")
    rubrics = read(HERE / "rubrics.json")
    per_arm = {(r["task"], r["arm"]): r for r in read(HERE / "generation_status.json")["rows"]}
    started = process_time_ns()
    slots, query_paths = [], []
    for task, query, path, shared, lookup, archived in prepared_queries():
        query_paths.append(path)
        common_sha = lib.key(shared)
        for arm in NEW_ARMS:
            gen = per_arm[task, arm]
            rubric = rubrics.get(gen["gen_id"])
            score_id = None
            if rubric:
                packet = {"instruction": shared["instruction"], "input": shared["input"], "rubric": rubric,
                          "queries": shared["queries"]}
                assert lib.key({k: v for k, v in packet.items() if k != "rubric"}) == common_sha
                score_id = lib.makejob("score", packet, [])
            slots.append({"task": task, "query": query, "arm": arm, "gen_id": gen["gen_id"], "score_id": score_id,
                          "event_lookup": lookup, "generation_missing_reason": gen["missing_reason"],
                          "common_input_sha256": common_sha, "origin": "new"})
        for old in archived.values():
            slots.append({**old, "common_input_sha256": common_sha, "origin": "archived"})
    assert len(slots) == 48 and len({(r["task"], r["query"], r["arm"]) for r in slots}) == 48
    score_cost = HERE / "score_preparation_cost.json"
    if not score_cost.exists():
        save(score_cost, {"score_preparation_cpu_ns": process_time_ns() - started, "local_query_artifacts": len(query_paths),
                          "local_query_artifact_bytes": sum(p.stat().st_size for p in query_paths)})
    save(HERE / "score_index.json", slots)
    lib.lock("scoring", [HERE / "generation.lock.json", HERE / "score_index.json", score_cost,
                         BASELINE / "evaluation_inputs.lock.json", *query_paths, *lib.prepped("score")])
    print("Locked scores", len(slots), "positions", len(ENGINE.documents("score")), "unique new jobs", flush=True)


def archive_account(phase, positions):
    result = {}
    for arm in OLD_ARMS:
        ids = [ident for alias, ident in positions if alias == arm]
        counts, usage = Counter(), Counter()
        for ident in ids:
            if not ident:
                counts["missing_input"] += 1
                continue
            receipt = read(BASELINE / "preflight" / phase / f"{ident}.json")
            assert receipt["packet_sha256"] == ident
            nbytes = receipt["prompt_utf8_bytes"]
            counts["preflight_oversize"] += receipt["status"] == "oversize"
            for p in sorted((BASELINE / "attempts" / phase / ident).glob("*.json")):
                attempt = read(p)
                counts["attempts"] += 1
                counts["failures"] += attempt["status"] != "ok"
                counts["no_usage"] += not attempt.get("usage")
                counts["prompt_bytes"] += nbytes
                usage.update(attempt.get("usage", {}))
        result[arm] = {"logical_slots": len(ids), "counts": dict(counts), "usage": dict(usage)}
    return result


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", read(HERE / "plan.json")["workers"])
    archive = verify_archive("predictions")
    originals = {(r["task"], r["query"], r["arm"], r["endpoint"]): r for r in read(BASELINE / "predictions.json")["rows"]}
    slots = read(HERE / "score_index.json")
    rows = []
    for slot in slots:
        header = {k: slot[k] for k in ("task", "query", "arm", "gen_id", "score_id")}
        if slot["origin"] == "archived":
            for ep in ENDPOINTS:
                original = originals[slot["task"], slot["query"], slot["arm"], ep]
                assert all(original[k] == v for k, v in header.items())
                assert set(original["source_event_ids"]) <= set(slot["event_lookup"].values())
                rows.append(original)
            continue
        result, failure = ENGINE.outcome("score", slot["score_id"])
        if result:
            for judgment in result["judgments"]:
                rows.append({**header, "endpoint": judgment["endpoint"], "state": judgment["state"],
                             "reason": judgment["reason"], "missing_reason": None,
                             "source_event_ids": [slot["event_lookup"][e] for e in judgment["evidence"]]})
        else:
            rows.extend({**header, "endpoint": ep, "state": None, "reason": None, "source_event_ids": [],
                         "missing_reason": slot["generation_missing_reason"] or failure} for ep in ENDPOINTS)
    assert len(rows) == len({(r["task"], r["query"], r["arm"], r["endpoint"]) for r in rows}) == 96
    new_gens = [(r["arm"], r["gen_id"]) for r in read(HERE / "gen_index.json")["rows"]]
    new_scores = [(r["arm"], r["score_id"]) for r in slots if r["origin"] == "new"]
    old_gen_index = read(BASELINE / "gen_index.json")
    archived_gens = [(arm, old_gen_index[r["task"]][arm]) for r in registration()["tasks"] for arm in OLD_ARMS]
    archived_scores = [(r["arm"], r["score_id"]) for r in slots if r["origin"] == "archived"]
    costs = {"gen": lib.account("gen", new_gens), "score": lib.account("score", new_scores),
             "archived": {"gen": archive_account("gen", archived_gens), "score": archive_account("score", archived_scores)},
             "preparation": {**read(HERE / "preparation_cost.json"), **read(HERE / "score_preparation_cost.json")}}
    save(HERE / "predictions.json", {"rows": rows})
    save(HERE / "costs.json", costs)
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json", archive,
                             *ENGINE.stage_files("score")])
    print("Prediction lock", lib.sha(HERE / "predictions.lock.json"), dict(Counter(r["missing_reason"] for r in rows)), flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run"))
    options = parser.parse_args()
    activate()
    stages = [("plan", prepare)]
    if options.stage == "run":
        stages.extend((("generation", generate), ("scoring", prepare_scoring), ("predictions", score)))
    for stage, operation in stages:
        if (HERE / f"{stage}.lock.json").exists():
            lib.verify(stage)
        else:
            operation()


if __name__ == "__main__":
    main()
