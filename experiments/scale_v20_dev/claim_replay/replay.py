"""Prepare and run the locked, already-seen claim-checking contrasts."""

from argparse import ArgumentParser
from collections import Counter
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib

ENGINE = lib.old
PLAN = json.loads((HERE / "protocol.json").read_bytes())
LIMIT = PLAN["limits"]
SOURCES = {name: EXP / entry["source"] for name, entry in PLAN["corpora"].items()}
SPECS = PLAN["scorer_experiment"]
LEDGER_SUFFIX = SPECS["instruction_addition"]
RUBRIC_SUFFIX = PLAN["rubric_experiment"]["rule_addition"]
RUBRIC = "rubric_replay"
AUDIT = "scorer_replay"
STATES = tuple(SPECS["reducer_priority"])
BASE_VALIDATION = lib.shared.checked
load, save = lib.load, lib.save


def activate(component):
    path = HERE / component
    path.mkdir(exist_ok=True)
    lib.RUN = lib.shared.RUN = ENGINE.RUN = path
    lib.wk.jdir = lambda _: path
    lib.ARMS = ENGINE.arms = ["claim_rule"] if component == RUBRIC else [
        f"{domain}:{arm}" for domain in SOURCES for arm in SPECS[f"{domain}_arms"]
    ]
    lib.wk.checked_obj = lib.shared.checked = validated
    os.environ["SCALE_JOB_WORK"] = str(path / "_work")
    assert lib.wk.MODEL == LIMIT["model"]
    return path


def validated(raw, phase, packet):
    response = BASE_VALIDATION(raw, phase, packet)
    if phase != "score" or not packet["instruction"].endswith(LEDGER_SUFFIX):
        return response
    checks = response.get("checks")
    if not isinstance(checks, list) or not 1 <= len(checks) <= LIMIT["max_checks"]:
        raise ValueError("require bounded list of checks")
    endpoints = set(packet["input"]["endpoints"])
    events = {event[0] for event in packet["queries"][0]["events"]}
    for c in checks:
        if c["endpoint"] not in endpoints or c["state"] not in STATES:
            raise ValueError("invalid check endpoint or state")
        ids = c["evidence"]
        if not isinstance(ids, list) or not set(ids) <= events:
            raise ValueError("check cites nonexistent source event")
        if not isinstance(c["detail"], str) or not 4 <= len(c["detail"]) <= 600:
            raise ValueError("missing or oversized check detail")
        if c["state"] == "violated" and len(set(ids)) < 2:
            raise ValueError("require both a claim or obligation and contrary evidence for violated")
    if {c["endpoint"] for c in checks} != endpoints:
        raise ValueError("missing endpoint checks")
    return response


def source_locks(domain):
    base = SOURCES[domain]
    paths = [base / f"{stage}.lock.json" for stage in ("generation", "predictions", "comparison")]
    for path in paths:
        lib.shared.verify(path)
    return paths


def source_packet(domain, phase, ident):
    path = SOURCES[domain] / f"{phase}_inputs" / f"{ident}.json"
    packet = load(path)
    assert lib.key(packet) == ident
    return path, packet


def add_job(phase, packet):
    ident = lib.makejob(phase, packet, [])
    pre = load(lib.RUN / "preflight" / phase / f"{ident}.json")
    assert pre["limit_bytes"] == LIMIT["input_bytes"] and pre["status"] == "eligible"
    return ident


def common_design():
    return [Path(__file__), HERE / "protocol.json"]


def prepare_rubrics():
    base = activate(RUBRIC)
    paths = source_locks("travel") + common_design()
    index = SOURCES["travel"] / "gen_index.json"
    jobs = []
    for task, group in load(index).items():
        source_id = group["evidence_generic"]
        path, original = source_packet("travel", "gen", source_id)
        old_path, older = source_packet("travel", "gen", group["evidence_boundary"])
        assert older["support"] == original["support"] and older["input"] == original["input"]
        packet = {**original, "instruction": original["instruction"] + RUBRIC_SUFFIX}
        jobs.append({"task": task, "arm": "claim_rule", "prior_id": source_id, "gen_id": add_job("gen", packet)})
        paths.extend([path, old_path])
    assert len(jobs) == PLAN["corpora"]["travel"]["tasks"]
    save(base / "gen_jobs.json", jobs)
    lib.lock("design", [*paths, index, base / "gen_jobs.json", *lib.prepped("gen")])
    print("rubric inputs locked", len(jobs), flush=True)


def generate_rubrics():
    base = activate(RUBRIC)
    lib.verify("design")
    ENGINE.call_all("gen", LIMIT["gen_workers"])
    outputs = {}
    for job in load(base / "gen_jobs.json"):
        result, missing = ENGINE.outcome("gen", job["gen_id"])
        rules = result["criteria"] if result else None
        assert rules is None or all(len(r["rule"].split()) <= LIMIT["rule_words"] for r in rules)
        outputs[job["task"]] = {**job, "rubric": rules, "missing": missing}
    save(base / "rubrics.json", outputs)
    lib.lock("generation", [base / "design.lock.json", base / "rubrics.json", *ENGINE.stage_files("gen")])
    print("rubrics frozen", dict(Counter(x["missing"] for x in outputs.values())), flush=True)


def prepare_rubric_scores():
    base = activate(RUBRIC)
    lib.verify("generation")
    lib.shared.verify(HERE / "analysis_plan.lock.json")
    outputs = load(base / "rubrics.json")
    paths = [base / "generation.lock.json", HERE / "analysis_plan.lock.json"]
    jobs = []
    index = SOURCES["travel"] / "score_index.json"
    for row in load(index):
        if row["arm"] != "evidence_generic":
            continue
        path, prior = source_packet("travel", "score", row["score_id"])
        current = outputs[row["task"]]
        packet = {**prior, "rubric": current["rubric"]}
        ident = add_job("score", packet) if current["rubric"] else None
        jobs.append({"domain": "travel", "task": row["task"], "query": row["query"], "arm": "claim_rule",
                     "source_arm": row["arm"], "prior_id": row["score_id"], "score_id": ident,
                     "generation_missing": current["missing"]})
        paths.append(path)
    assert len(jobs) == PLAN["corpora"]["travel"]["episodes"]
    save(base / "score_jobs.json", jobs)
    lib.lock("scoring", [*paths, index, base / "score_jobs.json", *lib.prepped("score")])
    print("same scorer inputs locked", len(jobs), flush=True)


def prepare_audits():
    base = activate(AUDIT)
    lib.shared.verify(HERE / "analysis_plan.lock.json")
    paths = [*common_design(), HERE / "analysis_plan.lock.json"]
    jobs = []
    for domain, src in SOURCES.items():
        index = src / "score_index.json"
        source_arms = SPECS[f"{domain}_arms"]
        paths.extend([*source_locks(domain), index])
        start = len(jobs)
        for row in load(index):
            if row["arm"] not in source_arms:
                continue
            path, prior = source_packet(domain, "score", row["score_id"])
            packet = {**prior, "instruction": prior["instruction"] + LEDGER_SUFFIX}
            jobs.append({"domain": domain, "task": row["task"], "query": row["query"],
                         "arm": f"{domain}:{row['arm']}", "source_arm": row["arm"],
                         "prior_id": row["score_id"], "score_id": add_job("score", packet),
                         "generation_missing": None})
            paths.append(path)
        assert len(jobs) - start == PLAN["corpora"][domain]["episodes"] * len(source_arms)
    save(base / "score_jobs.json", jobs)
    lib.lock("scoring", [*paths, base / "score_jobs.json", *lib.prepped("score")])
    print("ledger inputs locked", len(jobs), "logical", len(ENGINE.documents("score")), "unique", flush=True)


def aggregate(checks):
    check_list = [c for state in STATES for c in checks if c["state"] == state]
    first = check_list[0]
    return {"state": first["state"], "evidence": first["evidence"], "reason": first["detail"]}


def run_scores(component):
    base = activate(component)
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["score_workers"])
    jobs = load(base / "score_jobs.json")
    outputs = []
    for slot in jobs:
        response, missing = ENGINE.outcome("score", slot["score_id"])
        endpoints = PLAN["corpora"][slot["domain"]]["reference_cells"] // PLAN["corpora"][slot["domain"]]["episodes"]
        packet = load(base / "score_inputs" / f"{slot['score_id']}.json") if slot["score_id"] else None
        names = packet["input"]["endpoints"] if packet else ["reports", "constraints"]
        assert len(names) == endpoints
        judgments = response["judgments"] if response else [
            {"endpoint": name, "state": None, "evidence": [], "reason": None} for name in names
        ]
        for row in judgments:
            record = {**slot, **{k: row[k] for k in ("endpoint", "state", "evidence", "reason")},
                      "missing": slot["generation_missing"] or missing}
            if component == AUDIT:
                checks = [c for c in (response or {}).get("checks", []) if c["endpoint"] == row["endpoint"]]
                record.update(checks=checks, reduced=aggregate(checks) if checks else None)
            outputs.append(record)
    save(base / "predictions.json", outputs)
    costs = {"scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in jobs])}
    if component == RUBRIC:
        costs["generation"] = lib.account("gen", [(r["arm"], r["gen_id"]) for r in load(base / "gen_jobs.json")])
    save(base / "costs.json", costs)
    lib.lock("predictions", [
        base / "scoring.lock.json", base / "predictions.json", base / "costs.json", *ENGINE.stage_files("score")
    ])
    print("scores frozen", len(outputs), dict(Counter(r["missing"] for r in outputs)), flush=True)


if __name__ == "__main__":
    commands = {
        "prepare_rubrics": prepare_rubrics, "generate_rubrics": generate_rubrics,
        "prepare_rubric_scores": prepare_rubric_scores, "score_rubrics": lambda: run_scores(RUBRIC),
        "prepare_audits": prepare_audits, "score_audits": lambda: run_scores(AUDIT),
    }
    parser = ArgumentParser()
    parser.add_argument("phase", choices=commands)
    commands[parser.parse_args().phase]()
