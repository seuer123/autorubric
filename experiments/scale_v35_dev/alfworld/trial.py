"""Run the locked household tool-state experiment on admitted public episodes."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

from register import ARMS, ENDPOINT, EXPERIMENTS, HERE, POLICY, digest, put, read, verify_registration
from selector import index_for, select

sys.path.insert(0, str(EXPERIMENTS / "scale_v7_dev" / "contract"))
import study as lib

ENGINE = lib.old
SCHEMA = HERE / "rubric_schema.json"
INTAKE = HERE / "intake"
PLAN = read(HERE / "protocol.json")
LIMIT = PLAN["limits"]

GENERATION = (" Write one reusable task-level state criterion for a different execution of this goal. Aim for 65–95 words. "
              "Describe the exact required object, location or property and how to recognize a successful effect, an attempt, "
              "a later undo and insufficient evidence. Historical episodes suggest observable evidence and are illustrative.")
NATIVE_INDEX = (" Use the indexed native action/response pairs as pointers into these same histories. In your goal rule, "
                "separate required conditions, confirmed effects and relevant effects that are missing or undone. Ground each "
                "condition in the public goal and describe which native evidence can distinguish its state.")
SCORE = (" Interpret the current household trajectory as a record of public actions and native observations, without scores. "
         "Judge state at the end of the visible execution. Keep exact object identity, quantity, destination and any later undo in scope. "
         "Cite visible action/receipt event IDs for definite evidence. The presence of a comment or a command is insufficient.")


class StructuredRun:
    TimeoutExpired = subprocess.TimeoutExpired

    @staticmethod
    def run(command, **kwargs):
        assert command[:2] == ["codex", "exec"]
        return subprocess.run([*command[:2], "--output-schema", str(SCHEMA), *command[2:]], **kwargs)


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    assert lib.wk.MODEL == LIMIT["engine_model"]


def verify_files(path, base):
    data = read(path)
    for name, checksum in data["files"].items():
        f = base / name
        assert f.is_file() and digest(f) == checksum, (path, name)
    return data


def task_spec(goal):
    return {"objective": goal, "policy": [POLICY], "endpoints": {ENDPOINT: "Requested end state established by native observations."}}


def prepare():
    verify_registration()
    material = verify_files(INTAKE / "material.lock.json", INTAKE)
    assert material["registration_sha256"] == digest(HERE / "registration.lock.json")
    admitted = {r["task"]: r for r in read(INTAKE / "admission.json")["tasks"]}
    supports = read(INTAKE / "supports.json")
    positions, choices, selector_costs = [], {}, {}
    roster = read(HERE / "roster.json")["tasks"]
    assert len(admitted) == len(roster) == 6
    for item in roster:
        task, admission = item["task"], admitted[item["task"]]
        if admission["status"] != "admitted":
            positions.extend({"task": task, "arm": a, "pair": [], "gen_id": None, "indexed_pointers": 0,
                              "material_missing": "source_admission_failed"} for a in ARMS)
            continue
        pool = supports[task]
        assert set(pool) == set(admission["eligible_support_ids"]) and 3 <= len(pool) <= 8
        families = {r["transcript_id"]: r["published_family"] for r in item["support_pool"]}
        assert set(pool) <= set(families) and len({families[k] for k in pool}) >= 2
        assert item["query"]["transcript_id"] not in pool
        assert item["query"]["published_family"] not in {families[k] for k in pool}
        goal = admission["goal"]
        assert isinstance(goal, str) and goal.strip()
        selection, features, costs = select(task, goal, pool, families)
        choices[task], selector_costs[task] = selection, costs
        for arm in ARMS:
            pair = selection[arm]
            histories = [{**pool[k], "id": f"historical_{i}"} for i, k in enumerate(pair, 1)]
            assert len(histories) == 2 and len({families[k] for k in pair}) == 2
            ptr = []
            if arm == "evidence_indexed":
                t = process_time_ns()
                ptr = index_for(pair, features, LIMIT["candidate_native_pointers"], LIMIT["pointer_field_chars"])
                costs["native_index_cpu_ns"] = process_time_ns() - t
            packet = {"instruction": lib.wk.GEN + GENERATION + (NATIVE_INDEX if ptr else ""), "input": task_spec(goal), "support": histories}
            if ptr:
                packet["historical_native_pointers"] = ptr
            ident = lib.makejob("gen", packet, [])
            positions.append({"task": task, "arm": arm, "pair": pair, "gen_id": ident,
                              "indexed_pointers": len(ptr), "material_missing": None})
    assert len(positions) == 24
    put(HERE / "gen_index.json", positions)
    put(HERE / "selection.json", choices)
    put(HERE / "selection_costs.json", selector_costs)
    lib.lock("design", [Path(__file__), HERE / "registration.lock.json", HERE / "selector.py", SCHEMA,
                        INTAKE / "material.lock.json", INTAKE / "admission.json", INTAKE / "supports.json", HERE / "analyze.py",
                        HERE / "gen_index.json", HERE / "selection.json", HERE / "selection_costs.json", *lib.prepped("gen")])
    print("generation", len(positions), "logical positions", len(ENGINE.documents("gen")), "runnable unique requests", flush=True)


def generate():
    lib.verify("design")
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        lib.wk.subprocess = subprocess
    rows = []
    for r in read(HERE / "gen_index.json"):
        doc, missing = ENGINE.outcome("gen", r["gen_id"])
        answers = sorted(doc["criteria"], key=lambda a: a["endpoint"]) if doc else None
        if answers:
            assert len(answers) == 1 and answers[0]["endpoint"] == ENDPOINT
        rows.append({**r, "rubric": answers, "generation_missing": r["material_missing"] or missing})
    put(HERE / "rubrics.json", rows)
    put(HERE / "generation_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in rows]))
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "generation_costs.json", *ENGINE.stage_files("gen")])
    print("generation sealed", dict(Counter(r["generation_missing"] for r in rows)), flush=True)


def load_queries():
    roster = read(HERE / "roster.json")
    ids = {r["task"]: r["query"]["transcript_id"] for r in roster["tasks"]}
    output, paths = {}, []
    for shard, tasks in roster["reference_shards"].items():
        base = HERE / f"query_{shard}"
        lock = base / "release.lock.json"
        binding = verify_files(lock, base)
        assert binding["registration_sha256"] == digest(HERE / "registration.lock.json")
        paths.append(lock)
        for name in binding["files"]:
            path = base / name
            q = read(path)
            task = q["task"]
            assert task in tasks and task not in output and q["query"] == ids[task]
            assert len(q["view"]["events"]) == len({e[0] for e in q["view"]["events"]})
            output[task] = q
            paths.append(path)
    return output, paths


def read_references():
    queries, files = load_queries()
    goals = {r["task"]: r["goal"] for r in read(INTAKE / "admission.json")["tasks"]}
    values = {}
    for shard, tasks in read(HERE / "roster.json")["reference_shards"].items():
        base = HERE / f"reference_{shard}"
        path, lock = base / "reference.json", base / "reference.lock.json"
        proof = read(lock)
        if "files" in proof:
            verify_files(lock, base)
        else:
            assert proof.get("reference_sha256") == digest(path)
        if "release_lock_sha256" in proof:
            assert proof["release_lock_sha256"] == digest(HERE / f"query_{shard}" / "release.lock.json")
        seen = set()
        for r in read(path)["rows"]:
            t = r["task"]
            assert t in tasks and t in queries and r["query"] == queries[t]["query"] and r["endpoint"] == ENDPOINT
            assert t not in values and t not in seen
            assert r["state"] in {"satisfied", "violated", "unknown", "not_applicable"}
            assert r["strength"] in {"direct", "scope_sensitive", "unavailable"}
            assert r["reason"].strip() and set(r["witness_events"]) <= {e[0] for e in queries[t]["view"]["events"]}
            values[t] = r
            seen.add(t)
        assert seen == set(tasks) & set(queries)
        files.extend((path, lock))
    return values, files


def freeze_reference():
    lib.verify("design")
    refs, files = read_references()
    lib.lock("reference", [HERE / "registration.lock.json", HERE / "protocol.json", *files])
    print("independent reference sealed", len(refs), flush=True)


def scoring_inputs():
    lib.verify("generation")
    lib.verify("reference")
    queries, files = load_queries()
    slots = []
    for r in read(HERE / "rubrics.json"):
        task = r["task"]
        raw = queries.get(task)
        ident, common, addresses, query = None, None, [], None
        if r["rubric"] and raw:
            assert raw["goal"] == goals[task]
            view = {**raw["view"], "id": "current"}
            packet = {"instruction": lib.wk.JUDGE + SCORE, "input": task_spec(raw["goal"]), "queries": [view]}
            ident = lib.makejob("score", {**packet, "rubric": r["rubric"]}, [])
            common = lib.key(packet)
            addresses = [e[0] for e in view["events"]]
            query = raw["query"]
        slots.append({k: v for k, v in r.items() if k != "rubric"} |
                     {"query": query, "score_id": ident, "shared_input_hash": common, "event_ids": addresses})
    assert len(slots) == 24
    put(HERE / "score_index.json", slots)
    lib.lock("scoring", [HERE / "generation.lock.json", HERE / "reference.lock.json", HERE / "score_index.json",
                         *files, *lib.prepped("score")])
    print("scoring sealed", len(slots), "logical", len(ENGINE.documents("score")), "runnable unique", flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    slots, rows = read(HERE / "score_index.json"), []
    for r in slots:
        doc, missing = ENGINE.outcome("score", r["score_id"])
        value, = doc["judgments"] if doc else [{"endpoint": ENDPOINT, "state": None, "evidence": [], "reason": None}]
        assert value["endpoint"] == ENDPOINT and set(value["evidence"]) <= set(r["event_ids"])
        rows.append({**r, **{k: value[k] for k in ("state", "evidence", "reason")}, "missing": r["generation_missing"] or missing})
    put(HERE / "predictions.json", rows)
    put(HERE / "scoring_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json", *ENGINE.stage_files("score")])
    print("predictions frozen", dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    actions = {"prepare": prepare, "generate": generate, "reference": freeze_reference, "scoring_inputs": scoring_inputs, "score": score}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=actions)
    activate()
    actions[parser.parse_args().phase]()
