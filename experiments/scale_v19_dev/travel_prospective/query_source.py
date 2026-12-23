"""Read only the registered trial-5 episodes for independent source adjudication."""

from functools import lru_cache
import re
import sys
from zipfile import ZipFile

from register import HERE, SOURCE, load

sys.path.insert(0, str(SOURCE))
import audit


@lru_cache
def native_tool_names():
    spec = audit.CACHE / "tools.py"
    raw = spec.read_bytes()
    source = load(SOURCE / "sources.json")
    assert audit.h(raw) == source["domain_files"]["state_bench/domains/travel/tools.py"]["sha256"]
    return {name.decode() for name in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"', raw)}


@lru_cache
def verified_archive(submission):
    path = audit.ZCACHE / f"submission-{submission}.zip"
    assert audit.h(path.read_bytes()) == load(SOURCE / "sources.json")["archives"][str(submission)]["sha256"]
    return path


def read_query(task, role):
    record = next(r for r in load(HERE / "roster.json")["tasks"] if r["task"] == task)
    meta = next(r for r in record["roles"]["query"] if r["id"] == role)
    assert meta["trial"] == 5
    with ZipFile(verified_archive(meta["submission"])) as archive:
        raw = archive.read(meta["member"])
    tools = native_tool_names()
    assert audit.h(raw) == meta["raw_sha256"]
    inventory = audit.inspect(raw, tools)
    assert inventory["visible_sha256"] == meta["visible_sha256"]
    assert inventory["task"] == task and inventory["model"] == meta["model"] and inventory["unresolved"] == 0
    document = audit.Document(raw)
    turns = []
    for position, span in enumerate(document.array(document.fields()["conversation"]), 1):
        turn = document.fields(span[0])
        author = document.scalar(turn["role"])
        message = (document.scalar(turn["content"]) or "") if "content" in turn else ""
        event = f"E{position}"
        calls = []
        children = turn.get("tool_calls")
        if children and raw[children[0]] == 91:
            for index, child in enumerate(document.array(children), 1):
                call = document.fields(child[0])
                name = document.scalar(call["name"])
                if name in tools:
                    calls.append({
                        "id": f"{event}.B{index}",
                        "tool": name,
                        "args": audit.decode(document, call["arguments"]),
                        "ret": audit.decode(document, call["result"]),
                    })
        turns.append({"id": event, "role": author, "msg": message.replace("[TASK_DONE]", "").strip(),
                      "calls": calls})
    return turns


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("shard", choices=["part1", "part2"])
    parser.add_argument("task_prefix")
    parser.add_argument("role", choices=["48-5", "51-5"])
    args = parser.parse_args()
    task = next(t for t in load(HERE / "roster.json")["reference_shards"][args.shard]
                if t.partition("-")[0] == args.task_prefix)
    print(json.dumps(read_query(task, args.role), ensure_ascii=False, indent=2))
