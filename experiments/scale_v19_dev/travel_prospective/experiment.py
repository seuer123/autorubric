"""Run locked four-arm generation and scoring on the registered travel episodes."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys

from query_source import read_query
from register import ENGINE as LIB_PATH
from register import EXPERIMENTS, HERE, digest, load, put

sys.path.insert(0, str(LIB_PATH.parent))
import study as lib

ENGINE = lib.old
lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
lib.wk.jdir = lambda _: HERE
ROSTER = load(HERE / "roster.json")
PLAN = load(HERE / "protocol.json")
ARMS = lib.ARMS = ENGINE.arms = PLAN["arms"]
SPEC = PLAN["specification"]
ENDPOINTS = SPEC["endpoints"]
LIMITS = PLAN["limits"]
TASKS = ROSTER["tasks"]


def verify_registration():
    for relative, expected in load(HERE / "registration.lock.json").items():
        assert digest(EXPERIMENTS / relative) == expected, relative
    assert lib.wk.MODEL == LIMITS["model"]


def prepare_packet(phase, packet):
    ident = lib.makejob(phase, packet, [])
    preflight = load(HERE / "preflight" / phase / f"{ident}.json")
    assert preflight["limit_bytes"] == LIMITS["request_bytes"]
    return ident


def prepare():
    verify_registration()
    selection = load(HERE / "selection.json")["tasks"]
    supports = load(HERE / "supports.json")
    idx = {}
    for record in TASKS:
        task = record["task"]
        candidates = {r["id"]: r for r in record["roles"]["support"]}
        assert set(supports[task]) == set(candidates) and len(candidates) == 8
        assert not set(candidates) & {r["id"] for r in record["roles"]["query"]}
        made = {}
        for arm in ARMS:
            method = "evidence" if arm.startswith("evidence_") else arm
            pair = selection[task][method]
            assert len(pair) == 2 and len({candidates[key]["model"] for key in pair}) == 2
            examples = [{**supports[task][key], "id": f"historical_{i}"} for i, key in enumerate(pair, 1)]
            generation = PLAN["generation"]
            prompt = lib.wk.GEN + generation["shared"]
            if arm == "evidence_boundary":
                prompt += generation["boundary_append"]
            packet = {"instruction": prompt, "input": SPEC, "support": examples}
            made[arm] = packet
        a, b = (made[key] for key in ("evidence_generic", "evidence_boundary"))
        assert a["support"] == b["support"]
        assert a["instruction"] + PLAN["generation"]["boundary_append"] == b["instruction"]
        idx[task] = {arm: prepare_packet("gen", packet) for arm, packet in made.items()}
    put(HERE / "gen_index.json", idx)
    lib.lock("design", [
        Path(__file__), HERE / "registration.lock.json", HERE / "roster.json", HERE / "protocol.json",
        HERE / "support.py", HERE / "selection.json", HERE / "selection_costs.json",
        HERE / "supports.json", HERE / "gen_index.json", *lib.prepped("gen"),
    ])
    print("generation sealed", len(TASKS) * len(ARMS), "logical", len(ENGINE.documents("gen")), "physical", flush=True)


def generate():
    lib.verify("design")
    ENGINE.call_all("gen", LIMITS["workers"])
    results = {}
    for task, arms in load(HERE / "gen_index.json").items():
        results[task] = {}
        for arm, ident in arms.items():
            response, missing = ENGINE.outcome("gen", ident)
            rubric = response["criteria"] if response else None
            assert rubric is None or all(len(r["rule"].split()) <= LIMITS["rule_words"] for r in rubric)
            results[task][arm] = {"gen_id": ident, "rubric": rubric, "missing": missing}
    put(HERE / "rubrics.json", results)
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", *ENGINE.stage_files("gen")])
    print("generation complete", dict(Counter(x["missing"] for g in results.values() for x in g.values())), flush=True)


def freeze_reference():
    verify_registration()
    files = []
    query_roles = {r["task"]: {m["id"] for m in r["roles"]["query"]} for r in TASKS}
    native_events = {}
    for shard, tasks in ROSTER["reference_shards"].items():
        path = HERE / "reference" / f"{shard}.json"
        content = load(path)
        assert content["shard"] == shard
        rows = content["rows"]
        expect = {(t, q, e) for t in tasks for q in query_roles[t] for e in ENDPOINTS}
        assert len(rows) == len(expect) and {(r["task"], r["query"], r["endpoint"]) for r in rows} == expect
        for row in rows:
            assert row["state"] in PLAN["reference"]["states"]
            assert row["strength"] in PLAN["reference"]["strength"]
            assert row["reason"].strip() and isinstance(row["witness_events"], list)
            key = (row["task"], row["query"])
            if key not in native_events:
                native_events[key] = visible_event_ids(*key)
            assert set(row["witness_events"]) <= native_events[key], (key, row["witness_events"])
        files.append(path)
    lib.lock("reference", [HERE / "registration.lock.json", HERE / "query_source.py", *files])
    print("reference sealed", len(TASKS) * 2 * len(ENDPOINTS), "independent judgments", flush=True)


def visible_event_ids(task, query):
    turns = read_query(task, query)
    return {turn["id"] for turn in turns if turn["msg"]} | {
        call["id"] for turn in turns for call in turn["calls"]
    }


def score_inputs():
    from support import project_episode

    lib.verify("generation")
    lib.verify("reference")
    rubric_grid = load(HERE / "rubrics.json")
    slots = []
    index = {}
    for record in TASKS:
        task = record["task"]
        index[task] = {}
        for meta in record["roles"]["query"]:
            query = meta["id"]
            projected = project_episode(task, meta, "current")
            observed = {e[0] for e in projected["events"]}
            assert visible_event_ids(task, query) <= observed, (task, query)
            common = {"instruction": lib.wk.JUDGE + PLAN["scoring"], "input": SPEC, "queries": [projected]}
            index[task][query] = {"common_sha256": lib.key(common), "event_ids": sorted(observed)}
            for arm in ARMS:
                rubric = rubric_grid[task][arm]
                score_id = prepare_packet("score", {**common, "rubric": rubric["rubric"]}) if rubric["rubric"] else None
                slots.append({"task": task, "query": query, "arm": arm, "score_id": score_id,
                              "gen_id": rubric["gen_id"], "generation_missing": rubric["missing"]})
    assert len(slots) == len(TASKS) * 2 * len(ARMS)
    put(HERE / "query_index.json", index)
    put(HERE / "score_index.json", slots)
    lib.lock("scoring_inputs", [
        HERE / "generation.lock.json", HERE / "reference.lock.json", HERE / "reference" / "part1.json",
        HERE / "reference" / "part2.json", HERE / "score_index.json", HERE / "query_index.json",
        *lib.prepped("score"),
    ])
    print("scoring sealed", len(slots), "logical", len(ENGINE.documents("score")), "physical", flush=True)


def score():
    lib.verify("scoring_inputs")
    ENGINE.call_all("score", LIMITS["workers"])
    slots = load(HERE / "score_index.json")
    rows = []
    for slot in slots:
        response, missing = ENGINE.outcome("score", slot["score_id"])
        judgments = response["judgments"] if response else [
            {"endpoint": e, "state": None, "evidence": [], "reason": None} for e in ENDPOINTS
        ]
        for j in judgments:
            rows.append({**slot, **{k: j[k] for k in ("endpoint", "state", "evidence", "reason")},
                         "missing": slot["generation_missing"] or missing})
    assert len(rows) == len(slots) * len(ENDPOINTS)
    put(HERE / "predictions.json", rows)
    gen = load(HERE / "gen_index.json")
    costs = {
        "generation": lib.account("gen", [(a, h) for block in gen.values() for a, h in block.items()]),
        "scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in slots]),
        "selection": load(HERE / "selection_costs.json"),
    }
    put(HERE / "costs.json", costs)
    lib.lock("predictions", [
        HERE / "scoring_inputs.lock.json", HERE / "predictions.json", HERE / "costs.json",
        *ENGINE.stage_files("score"),
    ])
    print("scoring complete", len(rows), dict(Counter(r["missing"] for r in rows)), flush=True)


def verify():
    verify_registration()
    for phase in ("design", "generation", "reference", "scoring_inputs", "predictions", "comparison"):
        if (HERE / f"{phase}.lock.json").exists():
            lib.verify(phase)
            print(phase, "verified")


if __name__ == "__main__":
    os.environ.setdefault("SCALE_JOB_WORK", str(HERE / "_work"))
    commands = {"prepare": prepare, "generate": generate, "freeze_reference": freeze_reference,
                "score_inputs": score_inputs, "score": score, "verify": verify}
    parser = ArgumentParser()
    parser.add_argument("command", choices=commands)
    commands[parser.parse_args().command]()
