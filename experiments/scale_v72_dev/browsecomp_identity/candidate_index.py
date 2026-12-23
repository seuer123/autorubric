#!/usr/bin/env python3
"""Index questions and message structure in four pinned BrowseComp-Plus archives."""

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
PIN = HERE.parents[1] / "scale_v71_dev/browsecomp_report_reserve/manifest.json"
PIN_SHA256 = "2a5046ad224f6d1ffb20e810d3a054a9bdd4cc89357930c08c6d24eee66bf379"
REVISION = "af778a3994cfcb30a8a9ab5abcbcb7c7fcbf645f"
CACHE = Path.home() / "Library/Caches/autorubric/browsecomp_report" / REVISION
SOURCE_SCHEMA_COMMIT = "51ceadc6572ffe48a1f766a1f4547a060d45750f"
SLOTS = ("S1", "S2", "S3", "Q1")
ROLES = {"assistant", "developer", "system", "tool", "user"}
TERMINATIONS = {"answer", "incomplete"}
CANONICAL_QUERY_ID = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)
SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
MAX_ROW_BYTES = 32 * 1024 * 1024


class CandidateIndexError(ValueError):
    """An input could not be safely indexed."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_pin():
    raw = PIN.read_bytes()
    if sha256(raw) != PIN_SHA256:
        raise CandidateIndexError("v71 role manifest digest mismatch")
    pin = json.loads(raw)
    if pin["revision"] != REVISION or set(pin["roles"]) != set(SLOTS):
        raise CandidateIndexError("v71 role manifest roster mismatch")
    for slot, entry in pin["roles"].items():
        if (type(entry["bytes"]) is not int or entry["bytes"] <= 0
                or not SHA256.fullmatch(entry["lfs_sha256"])
                or type(entry["publisher_rows_out"]) is not int or entry["publisher_rows_out"] <= 0
                or entry["path"] != f"{entry['publisher_run_id']}/predictions.jsonl"):
            raise CandidateIndexError(f"{slot}: invalid archive pin")
    return pin["roles"]


def open_pinned(slot, pin):
    fd = os.open(CACHE / f"{slot}.jsonl", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    stream = os.fdopen(fd, "rb")
    try:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size != pin["bytes"]):
            raise CandidateIndexError(f"{slot}: file is not a private regular file of pinned length")
        if hashlib.file_digest(stream, "sha256").hexdigest() != pin["lfs_sha256"]:
            raise CandidateIndexError(f"{slot}: archive SHA-256 mismatch")
        stream.seek(0)
        return stream
    except BaseException:
        stream.close()
        raise


def query_id_hash(value):
    identifier = str(value) if type(value) is int else value
    if not isinstance(identifier, str) or not CANONICAL_QUERY_ID.fullmatch(identifier):
        return None
    return sha256(("browsecomp_plus_v1\x00" + identifier).encode("utf-8"))


def text_present(value):
    return isinstance(value, str) and bool(value.strip())


def count_messages(messages):
    if not isinstance(messages, list):
        raise CandidateIndexError("invalid message array")
    role_counts = Counter()
    call_counts = Counter()
    call_positions = {}
    receipt_counts = Counter()
    receipt_positions = {}
    call_count = 0
    receipt_count = 0
    terminal_standalone_present = False
    for pos, msg in enumerate(messages):
        if not isinstance(msg, dict) or not isinstance(msg.get("role"), str):
            raise CandidateIndexError("invalid message shape")
        role = msg["role"]
        role_counts[role if role in ROLES else "other"] += 1
        calls = msg.get("tool_calls")
        if calls is None:
            calls = []
        if not isinstance(calls, list):
            raise CandidateIndexError("invalid tool call array")
        call_count += len(calls)
        for call in calls:
            if not isinstance(call, dict):
                raise CandidateIndexError("invalid tool call shape")
            call_id = call.get("id")
            if isinstance(call_id, str) and call_id:
                call_counts[call_id] += 1
                call_positions[call_id] = pos
        if role == "tool":
            receipt_count += 1
            call_id = msg.get("tool_call_id")
            if isinstance(call_id, str) and call_id:
                receipt_counts[call_id] += 1
                receipt_positions[call_id] = pos
        if pos == len(messages) - 1 and role == "assistant" and not calls:
            terminal_standalone_present = text_present(msg.get("content"))
    bound_count = sum(count == 1 and call_counts[call_id] == 1
                      and call_positions[call_id] < receipt_positions[call_id]
                      for call_id, count in receipt_counts.items())
    return {"message_count": len(messages), "role_counts": dict(sorted(role_counts.items())),
            "call_count": call_count, "receipt_count": receipt_count, "bound_receipt_count": bound_count,
            "terminal_standalone_present": terminal_standalone_present}


def row_identity(raw, ordinal, offset):
    # Only access the listed fields. The archive's `answer` is benchmark truth,
    # not an agent output, and our index intentionally never inspects it.
    row = json.loads(raw)
    if not isinstance(row, dict):
        raise CandidateIndexError("row is not an object")
    question = row.get("question")
    if not text_present(question):
        raise CandidateIndexError("no text question")
    termination = row.get("termination")
    termination = termination if isinstance(termination, str) and termination in TERMINATIONS else "other"
    citation_ids = row.get("citation_ids")
    return {
        "ordinal": ordinal,
        "offset": offset,
        "bytes": len(raw),
        "row_sha256": sha256(raw),
        "question_sha256": sha256(question.encode("utf-8")),
        "question_stripped_sha256": sha256(question.strip().encode("utf-8")),
        "query_id_sha256": query_id_hash(row.get("query_id")),
        "termination": termination,
        # Incomplete rows may carry a placeholder prediction, and the recorder
        # can extract an answer from reasoning. This is presence, not delivery.
        "final_present": termination == "answer" and text_present(row.get("prediction")),
        "citation_id_count": len(citation_ids) if isinstance(citation_ids, list) else None,
        **count_messages(row["messages"]),
    }


def index_archive(stream, slot, pin):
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
            raise CandidateIndexError(f"{slot} row {ordinal}: invalid identity or structure") from None
        recheck.update(raw)
        offset += len(raw)
    if offset != pin["bytes"] or recheck.hexdigest() != pin["lfs_sha256"]:
        raise CandidateIndexError(f"{slot}: archive changed during scan")
    if len(rows) != pin["publisher_rows_out"]:
        raise CandidateIndexError(f"{slot}: archive row count differs from the publisher pin")
    return rows


def build_index():
    info = CACHE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise CandidateIndexError("archive cache is not a private locally owned directory")
    pins = read_pin()
    with ExitStack() as opened:
        streams = {}
        for slot in SLOTS:
            try:
                streams[slot] = opened.enter_context(open_pinned(slot, pins[slot]))
            except OSError:
                raise CandidateIndexError(f"{slot}: pinned cache file is unavailable") from None
        rows = {slot: index_archive(streams[slot], slot, pins[slot]) for slot in SLOTS}
    archives = {slot: {"cache_file": f"{slot}.jsonl", "model": pin["model"], "developer": pin["developer"],
                       "bytes": pin["bytes"], "sha256": pin["lfs_sha256"], "rows": len(rows[slot])}
                for slot, pin in pins.items()}
    return {"schema": "browsecomp_plus_candidate_identity_v1", "revision": REVISION,
            "archive_pin_sha256": PIN_SHA256, "publisher_code_revision": SOURCE_SCHEMA_COMMIT,
            "question_normalization": {"question_sha256": "unmodified UTF-8 text",
                                       "question_stripped_sha256": "Python str.strip() followed by UTF-8"},
            "archives": archives, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="create an index file instead of writing JSON to stdout")
    args = parser.parse_args()
    try:
        result = build_index()
        data = json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(data)
        else:
            with args.output.open("x", encoding="utf-8") as output:
                output.write(data)
    except CandidateIndexError as error:
        parser.exit(1, f"{error}\n")
    except OSError:
        parser.exit(1, "could not access pinned inputs or create the exclusive index output\n")


if __name__ == "__main__":
    main()
