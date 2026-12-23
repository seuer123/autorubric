"""Remove one independently resolved DOB literal from the two exposed frozen rules."""

from argparse import ArgumentParser
from pathlib import Path
import os
import re
import sys

from replay_165 import ARMS, BASE, ENDPOINTS, HERE, OVERLAY, TASK, engine, read, worker, write
from replay_165 import RUN as PREVIOUS

sys.path.insert(0, str(OVERLAY))
from date_alias import DATE, normalized

RUN = HERE.parent / "bfcl_rule_alias_replay"
worker.RUN = worker.shared.RUN = engine.RUN = RUN
worker.wk.jdir = lambda _: RUN


def prepare():
    positions = read(PREVIOUS / "replay_positions.json")
    original_task = BASE / "tasks" / f"{TASK}.json"
    query_file = OVERLAY / "query" / f"{TASK}.json"
    public_turn = read(original_task)["user_turns"][0]
    matches = {normalized(m.group()) for m in re.finditer(DATE, public_turn, re.I)}
    if len(matches) != 1:
        raise ValueError("Expected exactly one independently resolvable date in first public user turn")
    value, = matches
    if value is None:
        raise ValueError("Source date was not parseable")
    value = value.isoformat()
    query = read(query_file)
    call = next(r for r in query["events"] if r["id"] == "L1.step_0.0.c0")
    user = next(r for r in query["events"] if r["id"] == "L1.user0")
    alias = call["args"]["date_of_birth"]
    if alias not in user["text"] or value in alias or not alias:
        raise ValueError("Native verification event is not linked by a sanitized public alias")
    positions_out, paths = [], [Path(__file__), query_file, OVERLAY / "material.lock.json",
                                PREVIOUS / "design.lock.json", PREVIOUS / "predictions.lock.json"]
    for row in positions:
        path = PREVIOUS / "score_inputs" / f"{row['after']}.json"
        source = read(path)
        edited, changes = [], []
        for criterion in source["rubric"]:
            rule, count = re.subn(rf"(?<!\d){re.escape(value)}(?!\d)", lambda _: alias, criterion["rule"])
            if count:
                changes.append({"endpoint": criterion["endpoint"], "literal_replacements": count})
            edited.append({**criterion, "rule": rule})
        if not changes or any(item["endpoint"] != "L" for item in changes):
            raise ValueError("Expected an exact literal only in the lookup rule")
        job = worker.makejob("score", {**source, "rubric": edited}, [])
        positions_out.append({"arm": row["arm"], "before": row["after"], "after": job, "rule_edits": changes})
        paths.append(path)
    roster = RUN / "positions.json"
    write(roster, positions_out)
    worker.lock("design", [*paths, roster, *worker.prepped("score")])
    print("Two lookup rules contain the old exact source DOB literal.", flush=True)


def score():
    worker.verify("design")
    if not (RUN / "predictions.lock.json").exists():
        engine.call_all("score", 2)
    positions = read(RUN / "positions.json")
    earlier = read(PREVIOUS / "comparison.json")["results"]
    result = {}
    for row in positions:
        out, failure = engine.outcome("score", row["after"])
        states = {judgment["endpoint"]: judgment["state"] for judgment in out["judgments"]} if out else {}
        result[row["arm"]] = {"states_before_after": {k: [earlier[row["arm"]]["changes"][k][1], states.get(k)]
                                                     for k in ENDPOINTS}, "failure": failure}
    path = RUN / "comparison.json"
    write(path, {"task": TASK, "purpose": "Known v25 follow-up changing only two exact rule-level DOB references to the validated alias.",
                 "positions": positions, "results": result,
                 "costs": worker.account("score", [(r["arm"], r["after"]) for r in positions])})
    worker.lock("predictions", [RUN / "design.lock.json", path, *engine.stage_files("score")])
    print(result, flush=True)


if __name__ == "__main__":
    os.environ["SCALE_JOB_WORK"] = str(RUN / "_work")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "score"))
    {"prepare": prepare, "score": score}[parser.parse_args().phase]()
