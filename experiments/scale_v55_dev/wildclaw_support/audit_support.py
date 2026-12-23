"""Probe only the 16 registered WildClawBench development Support objects."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
REGISTRATION_SHA = "5ae12b5a2d3e1ad36dfb747bbe4ca1fa403ab2b9255b3139bde7fa3abcf1bd2f"
SOURCE = (
    "https://huggingface.co/datasets/internlm/WildClawBench-Trajectories/resolve/"
    "f2cafb4e53d0f5ae8edd2097c3b60276ecf2d04f/"
)
SUPPORT_ROLES = ("S1", "S2", "S3", "S4")
FILE_READ = {"read", "read_file"}
FILE_WRITE = {"write", "write_file", "edit", "edit_file"}
EXPECTED_DIRECTORY = re.compile(r"(?<![\w.-])(?:\./)?gt/")
RUNTIME_CLOCK = re.compile(r"^\[((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC)\] ")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def support_objects():
    content = (HERE / "registration.json").read_bytes()
    assert sha(content) == REGISTRATION_SHA
    registration = json.loads(content)
    assert sha((HERE / registration["source_index"]).read_bytes()) == registration["source_index_sha256"]
    assert len(registration["roles"]) == 4
    for row in registration["roles"]:
        for slot in SUPPORT_ROLES:
            source = row["roles"][slot]
            assert source["rfilename"] == f"traces/{source['model']}/{row['task_id']}.jsonl"
            yield row["task_id"], slot, source


def record_bytes(source):
    with urlopen(SOURCE + quote(source["rfilename"]), timeout=35) as response:
        whole = response.read(source["size"] + 1)
    assert len(whole) == source["size"], source["rfilename"]
    header = f"blob {len(whole)}\0".encode("ascii")
    assert hashlib.sha1(header + whole).hexdigest() == source["blobId"], source["rfilename"]
    # The dropped initial record can contain benchmark scores. The code never parses it.
    _, sep, public_records = whole.partition(b"\n")
    assert sep and public_records
    return public_records


def file_path(args):
    if not isinstance(args, dict):
        return None
    value = args.get("file_path") or args.get("path")
    if not isinstance(value, str) or not value.strip() or ".." in PurePosixPath(value).parts:
        return None
    return str(PurePosixPath(value))


def records(public_records):
    projected = []
    root_users, user_without_clock, clocks, assistant_texts = [], [], [], []
    calls = defaultdict(list)
    returns = defaultdict(list)
    referenced_expected = []
    kinds = Counter()
    models = []

    for line in public_records.splitlines():
        record = json.loads(line)
        kinds[record["type"]] += 1
        if record["type"] == "model_change":
            models.append((record.get("provider"), record.get("modelId")))
        if record["type"] != "message":
            continue
        message = record["message"]
        role = message.get("role")
        if role not in {"user", "assistant", "toolResult"}:
            continue
        event_ix = len(projected) + 1
        event = {"record_id": record["id"], "role": role, "content": []}
        if role == "toolResult":
            event.update({k: message.get(k) for k in ("toolCallId", "toolName", "isError")})
            returns[message.get("toolCallId")].append((event_ix, event))
        content = message.get("content", [])
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for block in content:
            if block["type"] == "text":
                event["content"].append({"type": "text", "text": block["text"]})
            elif role == "assistant" and block["type"] == "toolCall":
                call = {k: block[k] for k in ("type", "id", "name", "arguments")}
                event["content"].append(call)
                calls[call["id"]].append((event_ix, call))
                if EXPECTED_DIRECTORY.search(canonical(call["arguments"]).decode()):
                    referenced_expected.append(event_ix)
            elif role != "assistant" and block["type"] not in {"thinking", "thinkingSignature"}:
                event["content"].append({"type": block["type"], "body_preserved": False})
        if role == "user":
            root_users.append(sha(canonical(event["content"])))
            without_clock = event["content"][:]
            if without_clock and without_clock[0]["type"] == "text":
                text = without_clock[0]["text"]
                found = RUNTIME_CLOCK.match(text)
                if found:
                    clocks.append(found.group(1))
                    without_clock[0] = {"type": "text", "text": text[found.end():]}
            user_without_clock.append(sha(canonical(without_clock)))
        if role == "assistant" and any(b["type"] == "text" and b["text"].strip() for b in event["content"]):
            assistant_texts.append(event_ix)
        projected.append(event)

    matched = []
    for call_id, call_events in calls.items():
        result_events = returns.get(call_id, [])
        if not call_id or len(call_events) != 1 or len(result_events) != 1:
            continue
        (call_ix, call), (result_ix, response) = call_events[0], result_events[0]
        if call_ix < result_ix and call["name"] == response["toolName"]:
            matched.append((call_ix, call, result_ix, response))

    successful_writes = {}
    file_reads = []
    features = set()
    for call_ix, call, result_ix, response in sorted(matched, key=lambda row: row[2]):
        tool = call["name"]
        status = {True: "error", False: "nonerror"}.get(response["isError"], "unknown")
        features.add((tool, status))
        target = file_path(call["arguments"])
        if target and status == "nonerror" and tool in FILE_WRITE:
            successful_writes[target] = (tool, result_ix)
        if target and status == "nonerror" and tool in FILE_READ and target in successful_writes:
            write_tool, write_return_ix = successful_writes[target]
            has_text = any(b["type"] == "text" and b["text"].strip() for b in response["content"])
            if write_return_ix < call_ix and has_text:
                file_reads.append({"write_tool": write_tool, "read_tool": tool,
                                   "write_receipt_event": write_return_ix, "read_receipt_event": result_ix})

    return {
        "record_types": kinds,
        "model_change_records": models,
        "user_message_hashes": root_users,
        "delivered_user_without_runtime_clock_hashes": user_without_clock,
        "runtime_clock_prefixes": clocks,
        "public_event_count": len(projected),
        "public_projection_bytes": len(canonical(projected)),
        "native_tool_call_count": sum(map(len, calls.values())),
        "native_tool_receipt_count": sum(map(len, returns.values())),
        "matched_call_receipt_count": len(matched),
        "matched_tool_and_receipt_states": [list(t) for t in sorted(features)],
        "direct_file_read_after_write": file_reads,
        "expected_directory_argument_event_mentions": sorted(set(referenced_expected)),
        "last_assistant_text_event": assistant_texts[-1] if assistant_texts else None,
        "last_event_role": projected[-1]["role"] if projected else None,
    }


def inspect(item):
    task, slot, source = item
    return {"task": task, "support": slot, "source_git_blob": source["blobId"],
            "source_bytes": source["size"], **records(record_bytes(source))}


def pairs(rows):
    result = []
    for a, b in itertools.combinations(rows, 2):
        left = {tuple(f) for f in a["matched_tool_and_receipt_states"]}
        right = {tuple(f) for f in b["matched_tool_and_receipt_states"]}
        readback_a = {(r["write_tool"], r["read_tool"]) for r in a["direct_file_read_after_write"]}
        readback_b = {(r["write_tool"], r["read_tool"]) for r in b["direct_file_read_after_write"]}
        result.append({
            "supports": [a["support"], b["support"]],
            "tool_receipt_feature_union": [list(f) for f in sorted(left | right)],
            "tool_receipt_difference_count": len(left ^ right),
            "readback_tool_pair_types": [list(f) for f in sorted(readback_a | readback_b)],
        })
    return result


def summary(input_rows):
    per_task = defaultdict(list)
    for row in input_rows:
        per_task[row["task"]].append(row)
    tasks = {}
    for name, rows in per_task.items():
        possible_pairs = pairs(rows)
        def rank(pair):
            return len(pair["tool_receipt_feature_union"]), pair["tool_receipt_difference_count"]

        baseline = max(possible_pairs, key=rank)
        same_coverage_set = [p for p in possible_pairs if p["tool_receipt_feature_union"] == baseline["tool_receipt_feature_union"]]
        newer = [p for p in same_coverage_set if len(p["readback_tool_pair_types"]) > len(baseline["readback_tool_pair_types"])]
        first = [r["user_message_hashes"][:1] for r in rows]
        without_clock = [r["delivered_user_without_runtime_clock_hashes"] for r in rows]
        tasks[name] = {
            "matching_first_user_across_four": len(first[0]) == 1 and all(x == first[0] for x in first),
            "matching_delivered_user_sequence_across_four": bool(first[0]) and all(r["user_message_hashes"] == rows[0]["user_message_hashes"] for r in rows),
            "matching_delivered_user_sequence_without_clock_prefix": bool(without_clock[0]) and all(x == without_clock[0] for x in without_clock),
            "tool_coverage_probe_pair": baseline["supports"],
            "strict_candidates_with_more_native_readback_at_same_feature_set_and_ranks": [p["supports"] for p in newer if rank(p) == rank(baseline)],
            "candidates_with_more_native_readback_at_same_feature_set": [p["supports"] for p in newer],
            "pairs": possible_pairs,
        }
    return {
        "registration_sha256": REGISTRATION_SHA,
        "support_objects_only": len(input_rows),
        "published_query_objects_opened": 0,
        "initial_metadata_records_parsed": 0,
        "scope": "Development source probe only. A matched nonerror transport receipt is not independently verified task success. No equivalence of underlying state, final file recovery, prior authority or scoring effect is established.",
        "rows": input_rows,
        "tasks": tasks,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="read only the four fixed Support slots for each development task")
    args = parser.parse_args()
    allowed = list(support_objects())
    path = HERE / "support_audit.json"
    if args.fetch:
        with ThreadPoolExecutor(max_workers=6) as pool:
            rows = list(pool.map(inspect, allowed))
        with path.open("x") as output:
            output.write(json.dumps(summary(rows), ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    archived = json.loads(path.read_bytes())
    assert [(r["task"], r["support"], r["source_git_blob"], r["source_bytes"]) for r in archived["rows"]] == [
        (task, slot, source["blobId"], source["size"]) for task, slot, source in allowed
    ]
    assert summary(archived["rows"]) == archived
    print(f"verified {len(allowed)} registered Support objects and {len(archived['tasks'])} task diagnostics")


if __name__ == "__main__":
    main()
