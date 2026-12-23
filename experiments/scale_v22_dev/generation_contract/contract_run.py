"""Replay all locked v21 generation slots under a common response contract."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib

ENGINE = lib.old
PLAN = lib.load(HERE / "protocol.json")
LIMIT = PLAN["limits"]
SCHEMA = HERE / "rubric_schema.json"
load, save = lib.load, lib.save
SOURCES = {name: EXP / row["path"] for name, row in PLAN["sources"].items()}
ARMS = PLAN["arms"]
STRUCTURED = "structured"
LENGTH_ONLY = "length_only"


def activate(mode):
    base = HERE / mode
    base.mkdir(exist_ok=True)
    lib.RUN = lib.shared.RUN = ENGINE.RUN = base
    lib.wk.jdir = lambda _: base
    lib.ARMS = ENGINE.arms = ARMS if mode == STRUCTURED else ["old_failed", "old_succeeded"]
    os.environ["SCALE_JOB_WORK"] = str(base / "_work")
    assert lib.wk.MODEL == LIMIT["model"]
    return base


class SchemaSubprocess:
    """Use the inherited worker unchanged apart from final-response transport."""

    TimeoutExpired = subprocess.TimeoutExpired

    def run(self, command, **kwargs):
        assert command[:2] == ["codex", "exec"]
        assert LIMIT["reasoning"] in command[command.index("-c") + 1]
        return subprocess.run([*command[:2], "--output-schema", str(SCHEMA), *command[2:]], **kwargs)


def source_locks(domain, stages):
    paths = [SOURCES[domain] / f"{s}.lock.json" for s in stages]
    for path in paths:
        lib.shared.verify(path)
    return paths


def source_input(domain, phase, ident):
    path = SOURCES[domain] / f"{phase}_inputs" / f"{ident}.json"
    pack = load(path)
    assert lib.key(pack) == ident
    return path, pack


def add_job(phase, packet, history=()):
    ident = lib.makejob(phase, packet, history)
    pre = load(lib.RUN / "preflight" / phase / f"{ident}.json")
    assert pre["limit_bytes"] == LIMIT["request_bytes"]
    return ident


def new_generation(packet):
    return {**packet, "instruction": packet["instruction"] + PLAN["shared_generation_change"]}


def primary_control():
    source = SOURCES["primary"]
    all_ids = {ident for arms in load(source / "gen_index.json").values() for ident in arms.values()}
    failed = sorted(h for h in all_ids if not (source / "gen_outputs" / f"{h}.json").exists())
    assert failed and all(len(list((source / "attempts" / "gen" / h).glob("*.json"))) == LIMIT["attempts"] for h in failed)
    seed = PLAN["transport_seed"]
    passed = sorted(all_ids - set(failed), key=lambda h: sha256(f"{seed}:{h}".encode()).hexdigest())[:len(failed)]
    return {"old_failed": failed, "old_succeeded": passed}


def prepare():
    for mode in (STRUCTURED, LENGTH_ONLY):
        base = activate(mode)
        paths = [HERE / "protocol.json", SCHEMA, Path(__file__)]
        jobs = []
        if mode == STRUCTURED:
            for domain, src in SOURCES.items():
                paths.extend(source_locks(domain, ("design", "generation")))
                index = src / "gen_index.json"
                paths.append(index)
                start = len(jobs)
                for task, group in load(index).items():
                    assert set(group) == set(ARMS)
                    for arm, ident in group.items():
                        source_file, original = source_input(domain, "gen", ident)
                        assert len(original["support"]) == 2 and set(original["input"]["endpoints"]) == {"C", "R"}
                        paths.append(source_file)
                        jobs.append({"source": domain, "task": task, "arm": arm, "prior_gen": ident,
                                     "gen_id": add_job("gen", new_generation(original))})
                assert len(jobs) - start == PLAN["sources"][domain]["gen_slots"]
        else:
            paths.extend(source_locks("primary", ("design", "generation")))
            for arm, ids in primary_control().items():
                for ident in ids:
                    source_file, original = source_input("primary", "gen", ident)
                    paths.append(source_file)
                    jobs.append({"source": "primary", "task": None, "arm": arm, "prior_gen": ident,
                                 "gen_id": add_job("gen", new_generation(original))})
        save(base / "generation_index.json", jobs)
        lib.lock("design", [*paths, base / "generation_index.json", *lib.prepped("gen")])
        print(mode, "frozen", len(jobs), "logical", len(ENGINE.documents("gen")), "physical", flush=True)


def generate(mode):
    base = activate(mode)
    lib.verify("design")
    if mode == STRUCTURED:
        lib.wk.subprocess = SchemaSubprocess()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        lib.wk.subprocess = subprocess
    rows = []
    for job in load(base / "generation_index.json"):
        response, missing = ENGINE.outcome("gen", job["gen_id"])
        rubric = response["criteria"] if response else None
        assert rubric is None or all(len(r["rule"].split()) <= LIMIT["rule_words"] for r in rubric)
        rows.append({**job, "rubric": rubric, "missing": missing})
    save(base / "rubrics.json", rows)
    costs = lib.account("gen", [(r["arm"], r["gen_id"]) for r in rows])
    save(base / "generation_costs.json", costs)
    lib.lock("generation", [base / "design.lock.json", base / "rubrics.json", base / "generation_costs.json",
                            *ENGINE.stage_files("gen")])
    print(mode, "generation complete", dict(Counter(r["missing"] for r in rows)), flush=True)


def templates():
    common = {}
    locked = []
    history = []
    for domain, src in SOURCES.items():
        result_stage = PLAN["sources"][domain]["prediction_lock"]
        locks = source_locks(domain, ("scoring", result_stage))
        dependencies = {}
        for path in locks:
            dependencies.update(load(path)["files"])
        history.append((src, dependencies))
        locked.extend(locks)
        idx = src / "score_index.json"
        locked.append(idx)
        for row in load(idx):
            ident = row["score_id"]
            if not ident:
                continue
            path, packet = source_input(domain, "score", ident)
            locked.append(path)
            key = domain, row["task"]
            template = {k: v for k, v in packet.items() if k != "rubric"}
            value = {"query": row["query"], "common": template}
            assert common.setdefault(key, value) == value
    return common, locked, history


def prepare_scores():
    base = activate(STRUCTURED)
    lib.verify("generation")
    lib.shared.verify(HERE / "analysis_plan.lock.json")
    common, paths, history = templates()
    jobs = []
    for row in load(base / "rubrics.json"):
        source = common[row["source"], row["task"]]
        template = source["common"]
        ident = add_job("score", {**template, "rubric": row["rubric"]}, history) if row["rubric"] else None
        jobs.append({k: v for k, v in row.items() if k not in ("rubric", "missing")} |
                    {"query": source["query"], "score_id": ident, "prior_generation_missing": row["missing"]})
    assert len(jobs) == sum(x["gen_slots"] for x in PLAN["sources"].values())
    save(base / "score_index.json", jobs)
    lib.lock("scoring", [HERE / "analysis_plan.lock.json", base / "generation.lock.json", *paths,
                         base / "score_index.json", *lib.prepped("score")])
    print("scores frozen", len(jobs), "logical", len(ENGINE.documents("score")), "physical", flush=True)


def score():
    base = activate(STRUCTURED)
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    rows = []
    slots = load(base / "score_index.json")
    for p in slots:
        value, missing = ENGINE.outcome("score", p["score_id"])
        judgments = value["judgments"] if value else [
            {"endpoint": endpoint, "state": None, "evidence": [], "reason": None} for endpoint in ("C", "R")
        ]
        rows.extend({**p, **{k: j[k] for k in ("endpoint", "state", "evidence", "reason")},
                     "missing": p["prior_generation_missing"] or missing} for j in judgments)
    save(base / "predictions.json", rows)
    save(base / "scoring_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    lib.lock("predictions", [base / "scoring.lock.json", base / "predictions.json", base / "scoring_costs.json",
                             *ENGINE.stage_files("score")])
    print("scoring complete", len(rows), dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    actions = {"prepare": prepare, "structured": lambda: generate(STRUCTURED), "length_only": lambda: generate(LENGTH_ONLY),
               "prepare_scores": prepare_scores, "score": score}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=actions)
    actions[parser.parse_args().phase]()
