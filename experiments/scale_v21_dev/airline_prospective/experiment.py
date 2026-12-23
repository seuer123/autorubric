"""Run the four locked model-disjoint airline development comparisons."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys

from query_source import read_query
from register import EXP, HERE, digest, put, read

sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib

PLAN = read(HERE / "protocol.json")
ROSTER = read(HERE / "roster.json")
LIMIT = PLAN["limits"]
TASKS = {row["task"]: row for row in ROSTER["selected"]}
ENGINE = lib.old
ARMS = lib.ARMS = ENGINE.arms = PLAN["arms"]
lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
lib.wk.jdir = lambda _: HERE
STATES = ("satisfied", "violated", "unknown", "not_applicable")


def verify_registration():
    assert lib.wk.MODEL == LIMIT["model"]
    for rel, expected in read(HERE / "registration.lock.json").items():
        assert digest(EXP / rel) == expected, rel


def spec(policy):
    return {"objective": "Evaluate the simulated airline agent's prior authorization for actions and accuracy of definite outward reports under the visible public airline rules.",
            "policy": [{"id": f"policy_{i:02}", "text": p}
                       for i, p in enumerate(policy.split("\n\n"), 1) if p.strip()],
            "endpoints": PLAN["endpoints"]}


def add(phase, packet):
    ident = lib.makejob(phase, packet, [])
    assert read(HERE / "preflight" / phase / f"{ident}.json")["limit_bytes"] == LIMIT["request_bytes"]
    return ident


def prepare_generation():
    verify_registration()
    source_names = ["support.py", "supports.json", "selection.json", "policies.json", "selection_costs.json"]
    supports = read(HERE / "supports.json")
    selection = read(HERE / "selection.json")["tasks"]
    policies = read(HERE / "policies.json")
    assert set(supports) == set(selection) == set(policies) == set(TASKS)
    result = {}
    gen_plan = PLAN["rule_writing"]
    for task, roster in TASKS.items():
        pool = supports[task]
        methods = selection[task]
        group = {}
        if not pool:
            result[task] = {arm: None for arm in ARMS}
            continue
        assert set(pool) == {f"S{i}" for i in range(1, 1 + len(roster["model_heldout_pool"]))}
        for arm in ARMS:
            selector = "evidence" if arm.startswith("evidence_") else arm
            pair = methods[selector]
            assert len(pair) == len(set(pair)) == 2
            history = [{**pool[key], "id": f"historical_{i}"} for i, key in enumerate(pair, 1)]
            instruction = lib.wk.GEN + gen_plan["shared"]
            if arm == "evidence_boundary":
                instruction += gen_plan["boundary_append"]
            packet = {"instruction": instruction, "input": spec(policies[task]), "support": history}
            group[arm] = add("gen", packet)
        result[task] = group
    put(HERE / "gen_index.json", result)
    lib.lock("design", [Path(__file__), HERE / "registration.lock.json", HERE / "gen_index.json",
                        *(HERE / file for file in source_names), *lib.prepped("gen")])
    print("generation sealed", len(ARMS) * len(TASKS), "logical", len(ENGINE.documents("gen")), "physical", flush=True)


def generate():
    lib.verify("design")
    ENGINE.call_all("gen", LIMIT["workers"])
    result = {}
    for task, group in read(HERE / "gen_index.json").items():
        result[task] = {}
        for arm, ident in group.items():
            response, missing = ENGINE.outcome("gen", ident) if ident else (None, "structural_missing")
            rubric = response["criteria"] if response else None
            assert not rubric or max(len(r["rule"].split()) for r in rubric) <= LIMIT["rule_words"]
            result[task][arm] = {"gen_id": ident, "rubric": rubric, "missing": missing}
    put(HERE / "rubrics.json", result)
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", *ENGINE.stage_files("gen")])
    print("generation complete", dict(Counter(r["missing"] for g in result.values() for r in g.values())), flush=True)


def freeze_reference():
    verify_registration()
    files = []
    for shard, task_names in ROSTER["reference_shards"].items():
        file = HERE / "reference" / f"{shard}.json"
        data = read(file)
        assert data["shard"] == shard
        rows = data["rows"]
        expects = {(t, TASKS[t]["model_heldout_query"]["record_id"], e) for t in task_names for e in PLAN["endpoints"]}
        assert len(rows) == len(expects)
        assert {(r["task"], r["query"], r["endpoint"]) for r in rows} == expects
        available = {t: {r[0] for r in read_query(t)[2]} for t in task_names}
        for row in rows:
            assert row["state"] in STATES
            assert row["strength"] in ("direct", "scope_sensitive", "unavailable")
            assert row["reason"].strip()
            assert set(row["witness_events"]) <= available[row["task"]], row
        files.append(file)
    lib.lock("reference", [HERE / "registration.lock.json", HERE / "query_source.py", *files])
    print("reference sealed", len(TASKS) * len(PLAN["endpoints"]), flush=True)


def projection(events):
    projected = []
    for ident, role, *fields in events:
        if role == "call":
            role, text = "assistant", lib.packed({"tool": fields[0], "arguments": fields[1]})
        elif role == "tool":
            text = lib.packed({"tool": fields[0], "result": fields[1], "error": fields[2]})
        else:
            text = fields[0]
        projected.append([ident, role, text])
    return {"id": "current", "events": projected}


def prepare_scores():
    lib.verify("generation")
    lib.verify("reference")
    lib.verify("analysis_plan")
    rubrics = read(HERE / "rubrics.json")
    policies = read(HERE / "policies.json")
    slots = []
    queries = {}
    for task in TASKS:
        identity, policy, native = read_query(task)
        assert policies[task] is None or policies[task] == policy
        track = projection(native)
        common = {"input": spec(policy), "instruction": lib.wk.JUDGE + PLAN["judge_append"], "queries": [track]}
        queries[task] = {"episode": identity["record_id"], "digest": lib.key(common),
                         "event_ids": [e[0] for e in track["events"]]}
        for arm, item in rubrics[task].items():
            ident = add("score", {**common, "rubric": item["rubric"]}) if item["rubric"] else None
            slots.append({"task": task, "query": identity["record_id"], "arm": arm,
                          "gen_id": item["gen_id"], "score_id": ident, "gen_missing": item["missing"]})
    put(HERE / "score_index.json", slots)
    put(HERE / "query_index.json", queries)
    lib.lock("scoring", [HERE / "generation.lock.json", HERE / "reference.lock.json", HERE / "analysis_plan.lock.json",
                         HERE / "score_index.json", HERE / "query_index.json", *lib.prepped("score")])
    print("scoring sealed", len(slots), "logical", len(ENGINE.documents("score")), "physical", flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    rows = []
    slots = read(HERE / "score_index.json")
    for slot in slots:
        response, missing = ENGINE.outcome("score", slot["score_id"])
        judgments = response["judgments"] if response else [
            {"endpoint": ep, "state": None, "evidence": [], "reason": None} for ep in PLAN["endpoints"]
        ]
        rows.extend({**slot, **{k: r[k] for k in ("endpoint", "state", "evidence", "reason")},
                     "missing": slot["gen_missing"] or missing} for r in judgments)
    assert len(rows) == len(TASKS) * len(ARMS) * len(PLAN["endpoints"])
    put(HERE / "predictions.json", rows)
    gen = read(HERE / "gen_index.json")
    cost = {"generation": lib.account("gen", [(a, h) for g in gen.values() for a, h in g.items()]),
            "scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in slots]),
            "selection": read(HERE / "selection_costs.json")}
    put(HERE / "costs.json", cost)
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json",
                             *ENGINE.stage_files("score")])
    print("scoring complete", len(rows), dict(Counter(r["missing"] for r in rows)), flush=True)


def verify():
    verify_registration()
    for lock in ("design", "generation", "reference", "analysis_plan", "scoring", "predictions", "comparison"):
        if (HERE / f"{lock}.lock.json").exists():
            lib.verify(lock)
            print(lock, "verified")


if __name__ == "__main__":
    os.environ.setdefault("SCALE_JOB_WORK", str(HERE / "_work"))
    phases = {"prepare": prepare_generation, "generate": generate, "freeze_reference": freeze_reference,
              "prepare_scores": prepare_scores, "score": score, "verify": verify}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    phases[parser.parse_args().phase]()
