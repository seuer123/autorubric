"""Read the fixed Query roles without decoding scores or alternative runs."""

from argparse import ArgumentParser
from functools import lru_cache
from hashlib import file_digest
import json
import sys

from registration import EXP, HERE, ORO, read

AIR_QUERY = EXP / "scale_v21_dev" / "airline_prospective"
SHOP_QUERY = EXP / "scale_v16_dev" / "oro_study"


def airline(task):
    sys.path.insert(0, str(AIR_QUERY))
    from query_source import archive, canonical_digest, read_messages, visible

    row = next(r for r in read(HERE / "airline" / "roster.json")["selected"] if r["task"] == task)
    identity = row["model_heldout_query"]
    raw, document, root, policy = archive(identity["file"])
    span = next(s for i, s in enumerate(document.array(root["simulations"])) if i == identity["position"])
    record = document.fields(span[0])
    assert document.scalar(record["id"]) == identity["record_id"]
    assert document.scalar(record["task_id"]) == task
    assert document.scalar(record["trial"]) == identity["trial"]
    events, errors = visible(read_messages(document, raw, record["messages"]))
    assert not errors and canonical_digest(events) == identity["visible_sha256"]
    assert canonical_digest(policy) == row["policy_sha256"]
    return identity, policy, [[f"e{i:03}", *event] for i, event in enumerate(events, 1)]


@lru_cache
def oro_archive(name):
    sys.path.insert(0, str(SHOP_QUERY))
    from materials import CACHE

    record = next(r for r in read(ORO / "trace_manifest.json")["files"] if r["table"] == name)
    path = CACHE / record["path"]
    with path.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == record["sha256"]
    assert path.stat().st_size == record["bytes"]
    return path


def shopping(task):
    import duckdb

    sys.path.insert(0, str(SHOP_QUERY))
    from materials import collect

    row = next(r for r in read(HERE / "shopping" / "roster.json")["tasks"] if r["task"] == task)
    identity = row["held_out_query"]
    with duckdb.connect() as db:
        native_rows = db.execute("""
            SELECT list_transform(steps,s -> struct_pack(
              step_id := s.step_id, source := s.source, message := s.message,
              calls := list_transform(s.tool_calls,c -> struct_pack(
                id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
              receipts := list_transform(s.observation_results,o -> struct_pack(
                id := o.source_call_id, body := o.content))
            )) FROM read_parquet(?)
            WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=?
              AND track='environment'
        """, [str(oro_archive("trajectories")), task, identity["episode"], identity["agent"],
              identity["agent_version"], identity["run_id"]]).fetchall()
    native, = native_rows
    steps, = native
    assert steps and all(r["id"] and r["body"] for s in steps for r in s["receipts"] or [])
    events, activity = collect(steps)
    assert {"user", "tool"} <= {e[1] for e in events}
    return identity, events, activity


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("source", choices=("airline", "shopping"))
    cli.add_argument("shard", choices=("part1", "part2"))
    cli.add_argument("task")
    cli.add_argument("--policy", action="store_true")
    args = cli.parse_args()
    cohort = HERE / args.source
    assert args.task in read(cohort / "roster.json")["reference_shards"][args.shard]
    if args.source == "airline":
        ident, policy, events = airline(args.task)
        result = {"query": ident["record_id"], "policy": policy} if args.policy else {
            "query": ident["record_id"], "events": events}
    else:
        ident, events, activity = shopping(args.task)
        result = {"query": ident["episode"], "policy": read(cohort / "protocol.json")["policy"]} if args.policy else {
            "query": ident["episode"], "events": events}
    print(json.dumps(result, ensure_ascii=False, indent=2))
