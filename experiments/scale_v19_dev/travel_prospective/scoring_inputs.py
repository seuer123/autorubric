"""Prepare blinded scoring packets using the reference's original event IDs.

The generation driver sealed in design.lock.json uses compact Support IDs.
Native Query indices keep gaps left by filtered internal calls.
"""

from pathlib import Path

from experiment import ARMS, HERE, PLAN, SPEC, TASKS, lib, load, prepare_packet, put
from query_source import read_query
from support import projected


def query_projection(task, query):
    turns = [t for t in read_query(task, query) if t["msg"] or t["calls"]]
    compact = [[t["role"], t["msg"], [[c["tool"], c["args"], c["ret"]] for c in t["calls"]]]
               for t in turns]
    packet = projected(compact, "current")
    native_order = []
    for turn in turns:
        native_order.extend(c["id"] for c in turn["calls"])
        if turn["msg"]:
            native_order.append(turn["id"])
    assert len(native_order) == len(set(native_order)) == len(packet["events"])
    for source_id, event in zip(native_order, packet["events"]):
        event[0] = source_id
    return packet


def main():
    lib.verify("generation")
    lib.verify("reference")
    lib.verify("analysis_plan")
    rules = load(HERE / "rubrics.json")
    slots = []
    index = {}
    for record in TASKS:
        task = record["task"]
        index[task] = {}
        for meta in record["roles"]["query"]:
            query = meta["id"]
            trace = query_projection(task, query)
            common = {"instruction": lib.wk.JUDGE + PLAN["scoring"], "input": SPEC, "queries": [trace]}
            index[task][query] = {
                "common_sha256": lib.key(common),
                "event_ids": sorted(e[0] for e in trace["events"]),
            }
            for arm in ARMS:
                source = rules[task][arm]
                score_id = prepare_packet("score", {**common, "rubric": source["rubric"]}) if source["rubric"] else None
                slots.append({"task": task, "query": query, "arm": arm, "score_id": score_id,
                              "gen_id": source["gen_id"], "generation_missing": source["missing"]})
    assert len(slots) == len(TASKS) * 2 * len(ARMS)
    put(HERE / "query_index.json", index)
    put(HERE / "score_index.json", slots)
    lib.lock("scoring_inputs", [
        Path(__file__), HERE / "generation.lock.json", HERE / "reference.lock.json", HERE / "analysis_plan.lock.json",
        HERE / "query_source.py", HERE / "support.py", HERE / "score_index.json", HERE / "query_index.json",
        *lib.prepped("score"),
    ])
    print("scoring sealed", len(slots), "logical", len(lib.old.documents("score")), "physical", flush=True)


if __name__ == "__main__":
    main()
