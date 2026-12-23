#!/usr/bin/env python3
"""Index identity and structure in the four pinned DynamicMCPBench candidates."""

import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


HERE = Path(__file__).resolve().parent
PIN = HERE.parents[1] / "scale_v69_dev/source_feasibility/dynamic_archive_pin.json"
PIN_SHA256 = "6d3b1272b0b19a73b4f90bdca2602d2e1f190186c8d59145a04f07fce8f4c58f"
REVISION = "7aa8ee663ae4d7a7561cbc97a7fea95bc522dfbc"
CACHE = Path.home() / "Library/Caches/autorubric/dynamic_mcpbench" / REVISION
SOURCE_DIRECTORY = "leaderboard_api/candidate_traces"
MODELS = {
    "S1": ("claude-haiku-4.5", "Anthropic"),
    "S2": ("deepseek-v4-pro", "DeepSeek"),
    "S3": ("kimi-k2.6", "Moonshot"),
    "Q1": ("qwen3.7-max", "Alibaba"),
}
MESSAGE_ROLES = {"system", "developer", "user", "assistant", "tool", "function"}
SERVER_TOKEN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,100}\Z", re.ASCII)
UNATTRIBUTED_SERVER = "__unattributed__"
INVOCATION_KINDS = {"call_tool_agent", "call_tool_server_internal"}
KNOWN_STEP_KINDS = INVOCATION_KINDS | {"list_tools"}
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
MAX_ROW_BYTES = 16 * 1024 * 1024


class CandidateIndexError(ValueError):
    """A pinned source or structural identity did not validate."""


def digest(value):
    return hashlib.sha256(value).hexdigest()


def identifier(value):
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise CandidateIndexError("invalid identifier field")
    return digest(value.encode("utf-8"))


def object_value(value):
    if not isinstance(value, dict):
        raise CandidateIndexError("invalid object field")
    return value


def array_value(value):
    if not isinstance(value, list):
        raise CandidateIndexError("invalid array field")
    return value


def server_token(value):
    if not isinstance(value, str) or not SERVER_TOKEN.fullmatch(value):
        raise CandidateIndexError("invalid server identifier")
    return value.lower()


def optional_identity(row, seed, keys):
    hashes = {identifier(value) for obj in (row, seed) for key in keys
              if (value := obj.get(key)) is not None}
    if len(hashes) > 1:
        raise CandidateIndexError("conflicting explicit identities")
    return next(iter(hashes), None)


def read_pin():
    payload = PIN.read_bytes()
    if digest(payload) != PIN_SHA256:
        raise CandidateIndexError("v69 metadata pin digest mismatch")
    pin = json.loads(payload)
    if pin["revision"] != REVISION or set(pin["rows"]) != set(MODELS):
        raise CandidateIndexError("v69 metadata pin roster mismatch")
    for slot, (model, developer) in MODELS.items():
        item = pin["rows"][slot]
        if ((item["model"], item["developer"]) != (model, developer)
                or item["path"] != f"{SOURCE_DIRECTORY}/{model}.jsonl"
                or type(item["bytes"]) is not int or item["bytes"] <= 0
                or not SHA256.fullmatch(item["lfs_sha256"] or "")):
            raise CandidateIndexError(f"{slot}: invalid candidate pin")
    return pin["rows"]


def open_pinned(slot, pin):
    fd = os.open(CACHE / f"{slot}.jsonl", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    stream = os.fdopen(fd, "rb")
    try:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_size != pin["bytes"]):
            raise CandidateIndexError(f"{slot}: cache is not a private regular file of pinned length")
        if hashlib.file_digest(stream, "sha256").hexdigest() != pin["lfs_sha256"]:
            raise CandidateIndexError(f"{slot}: candidate SHA-256 mismatch")
        stream.seek(0)
        return stream
    except BaseException:
        stream.close()
        raise


def call_namespace(call, servers):
    function = call.get("function")
    name = function.get("name") if isinstance(function, dict) else None
    if not isinstance(name, str):
        return UNATTRIBUTED_SERVER
    prefix = name.removeprefix("mcp__").lower()
    return next((server for server in servers if prefix.startswith(server + "__")), UNATTRIBUTED_SERVER)


def interaction_counts(exploration, servers):
    roles = Counter()
    message_servers = Counter()
    calls = []
    receipts = []
    first_user_sha256 = None
    first_user_seen = False
    longest_first = sorted(servers, key=lambda name: (-len(name), name))
    for position, message in enumerate(array_value(exploration["messages"])):
        msg = object_value(message)
        role = msg.get("role")
        if not isinstance(role, str):
            raise CandidateIndexError("invalid message role")
        roles[role if role in MESSAGE_ROLES else "other"] += 1
        if role == "user" and not first_user_seen:
            first_user_seen = True
            content = msg.get("content")
            if isinstance(content, str):
                first_user_sha256 = digest(content.encode("utf-8"))
        call_list = msg.get("tool_calls")
        for raw_call in array_value([] if call_list is None else call_list):
            call = object_value(raw_call)
            call_id = call.get("id")
            calls.append((call_id if isinstance(call_id, str) and call_id else None, position))
            message_servers[call_namespace(call, longest_first)] += 1
        if role in {"tool", "function"}:
            call_id = msg.get("tool_call_id")
            receipts.append((call_id if isinstance(call_id, str) and call_id else None, position))

    call_counts = Counter(call_id for call_id, _ in calls)
    receipt_counts = Counter(call_id for call_id, _ in receipts)
    positions = {call_id: pos for call_id, pos in calls if call_id and call_counts[call_id] == 1}
    bound = sum(bool(call_id and receipt_counts[call_id] == 1 and positions.get(call_id, pos) < pos)
                for call_id, pos in receipts)
    return {"role_counts": dict(sorted(roles.items())), "calls": len(calls), "receipts": len(receipts),
            "bound_receipts": bound, "first_user_sha256": first_user_sha256,
            "message_servers": sorted(message_servers), "unattributed_message_calls": message_servers[UNATTRIBUTED_SERVER]}


def row_identity(raw, ordinal, offset):
    row = object_value(json.loads(raw))
    seed = object_value(row["seed_metadata"])
    exploration = object_value(seed["exploration"])
    final = exploration.get("final_message")
    if final is not None and not isinstance(final, str):
        raise CandidateIndexError("unsupported final presence field")
    steps = [object_value(step) for step in array_value(row["steps"])]
    kinds = Counter()
    observed = set()
    for step in steps:
        kind = step.get("kind")
        if not isinstance(kind, str):
            raise CandidateIndexError("invalid native step kind")
        kinds[kind if kind in KNOWN_STEP_KINDS else "other"] += 1
        if kind in INVOCATION_KINDS:
            observed.add(server_token(step["server_id"]))
    declared = {server_token(object_value(x)["server_id"]) for x in array_value(row["servers"])}
    declared.update(server_token(x) for x in object_value(row["tool_specs"]))
    replay = object_value(seed.get("replay", {}))
    declared.update(server_token(x) for x in array_value(replay.get("tool_specs_servers", [])))
    interaction = interaction_counts(exploration, declared | observed)
    return {
        "task_sha256": identifier(seed["task_id"]),
        "run_sha256": identifier(row["trace_id"]),
        "row_sha256": digest(raw),
        "ordinal": ordinal,
        "offset": offset,
        "bytes": len(raw),
        "servers": sorted(observed | set(interaction["message_servers"])),
        "declared_servers": sorted(declared),
        "step_servers": sorted(observed),
        **interaction,
        "native_steps": len(steps),
        "native_step_kind_counts": dict(sorted(kinds.items())),
        "calls_without_native_count_coverage": max(0, interaction["calls"] - kinds["call_tool_agent"]),
        "final_present": bool(final and final.strip()),
        "seed_sha256": optional_identity(row, seed, ("seed_id", "seed_trace_id")),
        "world_sha256": optional_identity(row, seed, ("world_id", "snapshot_id", "world_snapshot_id")),
    }


def index_archive(stream, pin, slot):
    rows = []
    offset = 0
    recheck = hashlib.sha256()
    while raw := stream.readline(MAX_ROW_BYTES + 1):
        ordinal = len(rows) + 1
        if len(raw) > MAX_ROW_BYTES:
            raise CandidateIndexError(f"{slot} row {ordinal}: row exceeds structural scan cap")
        try:
            rows.append(row_identity(raw, ordinal, offset))
        except (KeyError, TypeError, ValueError, RecursionError):
            # A decoder or validation error must not print source keys, IDs or text.
            raise CandidateIndexError(f"{slot} row {ordinal}: unsupported candidate structure") from None
        recheck.update(raw)
        offset += len(raw)
    if not rows or offset != pin["bytes"] or recheck.hexdigest() != pin["lfs_sha256"]:
        raise CandidateIndexError(f"{slot}: archive changed during scan")
    return rows


def build_index():
    info = CACHE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise CandidateIndexError("candidate cache is not a private locally owned directory")
    pins = read_pin()
    with ExitStack() as opened:
        streams = {}
        for slot, pin in pins.items():
            try:
                streams[slot] = opened.enter_context(open_pinned(slot, pin))
            except OSError:
                raise CandidateIndexError(f"{slot}: pinned cache file is unavailable") from None
        rows = {slot: index_archive(streams[slot], pins[slot], slot) for slot in MODELS}
    archives = {slot: {"cache_file": f"{slot}.jsonl", "model": pin["model"], "developer": pin["developer"],
                       "bytes": pin["bytes"], "sha256": pin["lfs_sha256"], "rows": len(rows[slot])}
                for slot, pin in pins.items()}
    return {"schema": "dynamic_mcpbench_candidate_identity_v1", "revision": REVISION,
            "archive_pin_sha256": PIN_SHA256, "archives": archives, "rows": rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, help="create an index file rather than writing JSON to stdout")
    args = ap.parse_args()
    try:
        result = build_index()
        data = json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(data)
        else:
            with args.output.open("x", encoding="utf-8") as output:
                output.write(data)
    except CandidateIndexError as error:
        ap.exit(1, f"{error}\n")
    except OSError:
        ap.exit(1, "could not access pinned inputs or create the exclusive index output\n")


if __name__ == "__main__":
    main()
