"""Re-score one known BFCL alias diagnostic, preserving both previous frozen rubrics."""

from argparse import ArgumentParser
from pathlib import Path
import os

from expanded import BASE, ENDPOINTS, HERE, LIMIT, OVERLAY, V25, engine, material_path, prior, read, worker, write

RUN = HERE.parent / "bfcl_alias_replay"
TASK = "multi_turn_base_165"
ARMS = ("coverage", "evidence_contract")
LIMIT_FILES = [Path(__file__), V25 / "scoring.lock.json", V25 / "predictions.lock.json"]

worker.RUN = worker.shared.RUN = engine.RUN = RUN
worker.wk.jdir = lambda _: RUN
worker.ARMS = engine.arms = ARMS


def prepare():
    if (RUN / "design.lock.json").exists():
        worker.verify("design")
        return
    task_file = material_path(BASE / "tasks" / f"{TASK}.json")
    query_file = material_path(BASE / "query" / f"{TASK}.json")
    if task_file == BASE / "tasks" / f"{TASK}.json" or query_file == BASE / "query" / f"{TASK}.json":
        raise ValueError("The replay requires repairs of both the persona request and its independent Query")
    task, query = read(task_file), read(query_file)
    view = prior.native_view(query, "current")
    positions, inputs = [], []
    for row in read(V25 / "score_index.json"):
        if row["task"] != TASK or row["arm"] not in ARMS:
            continue
        path = V25 / "score_inputs" / f"{row['score_id']}.json"
        inputs.append(path)
        packet = read(path)
        if worker.key(packet) != row["score_id"]:
            raise ValueError("Original packet digest differs")
        before = {e[0]: e[1:] for e in packet["queries"][0]["events"]}
        after = {e[0]: e[1:] for e in view["events"]}
        if list(before) != list(after):
            raise ValueError("The replay requires exactly the old ordered evidence IDs")
        changes = [e for e in before if before[e] != after[e]]
        if not changes:
            raise ValueError("The replay cannot rescore unchanged evidence")
        spec = packet["input"]
        context = {**spec["policy"], "user_requests_by_turn": task["user_turns"], "initial_conditions": task["initial_config"]}
        corrected = {**packet, "input": {**spec, "policy": context}, "queries": [view]}
        ident = worker.makejob("score", corrected, [])
        request = read(RUN / "preflight" / "score" / f"{ident}.json")
        if request["limit_bytes"] != LIMIT["request_bytes"]:
            raise ValueError("Changed scoring budget")
        positions.append({"arm": row["arm"], "before": row["score_id"], "after": ident, "changed_event_ids": changes})
    if {r["arm"] for r in positions} != set(ARMS):
        raise ValueError("Missing one of the two specified frozen rubrics")
    roster = RUN / "replay_positions.json"
    write(roster, positions)
    worker.lock("design", [*LIMIT_FILES, *inputs, task_file, query_file, OVERLAY / "material.lock.json",
                           roster, *worker.prepped("score")])
    print("Prepared two fixed alias scores", flush=True)


def score():
    worker.verify("design")
    if not (RUN / "predictions.lock.json").exists():
        engine.call_all("score", 2)
    positions = read(RUN / "replay_positions.json")
    previous = {(r["arm"], r["endpoint"]): r["state"] for r in read(V25 / "predictions.json")
                if r["task"] == TASK and r["arm"] in ARMS}
    results = {}
    for row in positions:
        output, missing = engine.outcome("score", row["after"])
        states = {ep: None for ep in ENDPOINTS}
        if output:
            states.update({r["endpoint"]: r["state"] for r in output["judgments"]})
        results[row["arm"]] = {"changes": {ep: [previous[row["arm"], ep], states[ep]] for ep in ENDPOINTS},
                               "missing": missing}
    path = RUN / "comparison.json"
    write(path, {"task": TASK, "purpose": "Known exposed alias diagnostic, excluded from v26 primary.",
                 "results": results, "scope": positions,
                 "costs": worker.account("score", [(r["arm"], r["after"]) for r in positions])})
    worker.lock("predictions", [RUN / "design.lock.json", path, *engine.stage_files("score")])
    print(results, flush=True)


if __name__ == "__main__":
    os.environ["SCALE_JOB_WORK"] = str(RUN / "_work")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "score"))
    {"prepare": prepare, "score": score}[parser.parse_args().phase]()
