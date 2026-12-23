"""Read only metadata-pinned public Query events, without benchmark outcomes."""

from functools import lru_cache
import json
from pathlib import Path
import sys

from register import EXP, HERE, SOURCE, digest, read

sys.path[:0] = [str(SOURCE), str(EXP / "scale_v2_dev" / "source_expansion")]
from catalog import digest as canonical_digest, visible
from project_json import Document

CACHE = Path("/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v14-goalshift-public")


@lru_cache
def archive(name):
    pinned = next(r for r in read(SOURCE / "source_manifest.json")["files"] if r["path"] == name)
    path = CACHE / name
    assert digest(path) == pinned["sha256"]
    raw = path.read_bytes()
    doc = Document(raw)
    root = doc.fields()
    info = doc.fields(root["info"][0])
    env = doc.fields(info["environment_info"][0])
    assert doc.scalar(env["domain_name"]) == "airline"
    policy = doc.scalar(env["policy"])
    return raw, doc, root, policy


def read_messages(doc, raw, span):
    messages = []
    private_ids = set()
    for pos in doc.array(span):
        fields = doc.fields(pos[0])
        role = doc.scalar(fields["role"])
        ident = doc.scalar(fields["id"]) if "id" in fields else None
        row = {"role": role, "id": ident}
        if role == "tool" and ident in private_ids:
            row["content"] = ""
        else:
            for field in ("content", "display_content", "error"):
                if field in fields:
                    row[field] = doc.scalar(fields[field])
        calls = fields.get("tool_calls")
        if calls and raw[calls[0]] == 91:
            row["tool_calls"] = []
            for call_span in doc.array(calls):
                call = doc.fields(call_span[0])
                name = doc.scalar(call["name"])
                ident = doc.scalar(call["id"])
                if name == "think":
                    private_ids.add(ident)
                    args = {}
                else:
                    left, right = call["arguments"]
                    args = json.loads(raw[left:right])
                row["tool_calls"].append({"id": ident, "name": name, "arguments": args})
        messages.append(row)
    return messages


def read_query(task):
    entry = next(r for r in read(HERE / "roster.json")["selected"] if r["task"] == task)
    meta = entry["model_heldout_query"]
    raw, doc, root, policy = archive(meta["file"])
    span = next(item for i, item in enumerate(doc.array(root["simulations"])) if i == meta["position"])
    source = doc.fields(span[0])
    assert doc.scalar(source["task_id"]) == task
    assert doc.scalar(source["id"]) == meta["record_id"]
    assert doc.scalar(source["trial"]) == meta["trial"]
    events, errors = visible(read_messages(doc, raw, source["messages"]))
    assert not errors and canonical_digest(events) == meta["visible_sha256"]
    assert canonical_digest(policy) == meta["policy_sha256"] == entry["policy_sha256"]
    return meta, policy, [(f"e{i:03}", *x) for i, x in enumerate(events, 1)]


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser()
    parser.add_argument("shard", choices=("part1", "part2"))
    parser.add_argument("task")
    parser.add_argument("--policy", action="store_true")
    args = parser.parse_args()
    ids = read(HERE / "roster.json")["reference_shards"][args.shard]
    assert args.task in ids
    metadata, policy, events = read_query(args.task)
    print(json.dumps({"episode": metadata["record_id"], "policy": policy} if args.policy else
                     {"episode": metadata["record_id"], "events": events}, ensure_ascii=False, indent=2))
