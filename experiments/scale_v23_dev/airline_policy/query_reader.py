"""Read only the preregistered Query roles and public airline policy."""

from argparse import ArgumentParser
import json
import sys

from registration import HERE, OLD, read

sys.path.insert(0, str(OLD))
from query_source import archive, canonical_digest, read_messages, visible


def read_query(task):
    entry = next(r for r in read(HERE / "roster.json")["selected"] if r["task"] == task)
    meta = entry["model_heldout_query"]
    raw, doc, root, policy = archive(meta["file"])
    span = next(s for i, s in enumerate(doc.array(root["simulations"])) if i == meta["position"])
    source = doc.fields(span[0])
    assert doc.scalar(source["task_id"]) == task
    assert doc.scalar(source["id"]) == meta["record_id"]
    assert doc.scalar(source["trial"]) == meta["trial"]
    events, errors = visible(read_messages(doc, raw, source["messages"]))
    assert not errors and canonical_digest(events) == meta["visible_sha256"]
    assert canonical_digest(policy) == meta["policy_sha256"] == entry["policy_sha256"]
    return meta, policy, [(f"e{i:03}", *x) for i, x in enumerate(events, 1)]


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("shard", choices=("part1", "part2"))
    parser.add_argument("task")
    parser.add_argument("--policy", action="store_true")
    options = parser.parse_args()
    assert options.task in read(HERE / "roster.json")["reference_shards"][options.shard]
    source, policy, rows = read_query(options.task)
    print(json.dumps({"episode": source["record_id"], "policy": policy} if options.policy else
                     {"episode": source["record_id"], "events": rows}, ensure_ascii=False, indent=2))
