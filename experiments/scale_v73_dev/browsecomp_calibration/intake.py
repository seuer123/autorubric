#!/usr/bin/env python3
"""Publish frozen BrowseComp-Plus Q1 calibration evidence without benchmark answers."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import stat
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
V72 = EXP / "scale_v72_dev/browsecomp_identity"
ADDRESSES = V72 / "calibration/query.json"
CHECKS = V72 / "verified_addresses.json"
SOURCE = V72 / "candidate_index.py"
PIN = EXP / "scale_v71_dev/browsecomp_report_reserve/manifest.json"
SCOPE = EXP / "scale_v71_dev/dynamic_calibration/intake.py"
PROTOCOL = HERE / "protocol.json"
DESIGN = HERE / "design.lock.json"
LOCK_SCOPE = "browsecomp_calibration"
QUERY_SCHEMA = "browsecomp_calibration_query_v1"
TERMINAL_SCHEMA = "browsecomp_calibration_terminal_v1"
ALIASES = tuple(f"bcp_cal{index:03}" for index in range(1, 25))
TOOLS = {"search": {"query"}, "visit": {"docid", "goal"}}
HEX = re.compile(r"[a-f0-9]{64}\Z")
CALL_ID = re.compile(r"[A-Za-z0-9_.:-]{1,384}\Z", re.ASCII)
DOC = re.compile(r"(?im)^\s*(?:\d+\.\s*)?(?:Document ID|Doc ID|Docid):[ \t]*([A-Za-z0-9_.:-]{1,96})(?![A-Za-z0-9_.:-])")
LINK = re.compile(r"https?://[^\s<>\"'`]+", re.I)
URL_SECRET = re.compile(r"(?:[?&#])(?:token|key|secret|password|signature|session|sig|auth|code)=", re.I)
PRIVATE_ROLE = {"analysis", "reasoning", "thinking", "reflection"}
PUBLIC_ROLE = {"system", "developer", "user", "assistant", "tool"}
HIDDEN_MARKUP = re.compile(r"<(/?)(think|thinking|analysis|reasoning|reflection|tool_call)\b[^<>]*>", re.I)
ANSWER = re.compile(r"<answer>(.*?)</answer>", re.S)
ANSWER_MARKUP = re.compile(r"</?answer\b[^<>]*>", re.I)
ARCHIVE_TRUNCATION = re.compile(r"\[(?:text |content |tool result )?truncat(?:ed|ion)(?:\s[^\]]*)?\]|<truncated>", re.I)
STATUS = {"ready", "out_of_scope", "scope_unverified"}
TERMINAL_STATUS = {"verified", "incomplete", "unbound", "out_of_scope", "scope_unverified"}
JSON_STRING = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*"', re.S)
JSON_TOKEN = re.compile(JSON_STRING.pattern + rb'|[{}\[\]]', re.S)
JSON_ATOM = re.compile(rb'(?:true|false|null|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][-+]?[0-9]+)?)')
WS = b" \t\n\r"


class IntakeError(ValueError):
    """A frozen input or the public evidence projection could not be verified."""


class OutsideScope(IntakeError):
    """A calibrated archive row requires withholding public material."""


def digest(value):
    return sha256(value).hexdigest()


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def read(path):
    return json.loads(path.read_bytes())


def verify_design(design_sha256):
    frozen = DESIGN.read_bytes()
    if not isinstance(design_sha256, str) or not HEX.fullmatch(design_sha256) or digest(frozen) != design_sha256:
        raise IntakeError("coordinator design digest required")
    lock = json.loads(frozen)
    inputs = (Path(__file__).resolve(), PROTOCOL, PIN, ADDRESSES, CHECKS, SOURCE, SCOPE)
    if lock.get("scope") != LOCK_SCOPE:
        raise IntakeError("incorrect calibration scope")
    for path in inputs:
        if lock["files"].get(path.relative_to(REPO).as_posix()) != digest(path.read_bytes()):
            raise IntakeError("frozen source or policy dependency mismatch")
    protocol = read(PROTOCOL)
    cap = protocol.get("packet_cap_bytes")
    terminal_cap = protocol.get("terminal_cap_bytes", cap)
    if (type(cap) is not int or not 8_192 <= cap <= 120_000 or type(terminal_cap) is not int
            or not 1_024 <= terminal_cap <= cap or set(protocol.get("allowed_tools", [])) != set(TOOLS)):
        raise IntakeError("an explicit public-tool allowlist and bounded packet size are required")
    return cap, terminal_cap


def registration():
    raw = ADDRESSES.read_bytes()
    source, checked = json.loads(raw), read(CHECKS)
    if (checked["files"].get("calibration/query.json") != digest(raw)
            or checked["candidate_slices_by_lane"].get("calibration/query.json") != len(ALIASES)
            or checked["decoded_candidate_bodies_during_validation"] != 0 or checked["decoded_reference_answers"] != 0
            or source["scope"] != "calibration" or not source["no_candidate_or_reference_bodies_exposed_in_registration"]
            or tuple(item["task_alias"] for item in source["rows"]) != ALIASES):
        raise IntakeError("unverified or non-calibration address file")
    for name in ("question_sha256", "official_query_id_sha256"):
        values = [item[name] for item in source["rows"]]
        if len(set(values)) != len(ALIASES) or any(not HEX.fullmatch(value) for value in values):
            raise IntakeError("calibration identities are ambiguous")
    for task in source["rows"]:
        if set(task["roles"]) != {"Q1"}:
            raise IntakeError("calibration accepts only its frozen Q1 role")
        row = task["roles"]["Q1"]
        if (not all(type(row[key]) is int for key in ("ordinal", "offset", "bytes"))
                or row["ordinal"] <= 0 or row["offset"] < 0 or not 0 < row["bytes"] <= 4 * 1024 * 1024
                or not HEX.fullmatch(row["row_sha256"])):
            raise IntakeError("invalid frozen archive byte address")
    return source, digest(raw)


def whitespace(raw, index):
    while index < len(raw) and raw[index] in WS:
        index += 1
    return index


def value_end(raw, index):
    """Find a complete JSON token without decoding the value or its contents."""
    if raw[index] == ord('"'):
        match = JSON_STRING.match(raw, index)
        if match:
            return match.end()
    elif raw[index] in b"[{":
        stack = []
        for token in JSON_TOKEN.finditer(raw, index):
            ch = raw[token.start()]
            if ch in b"[{":
                stack.append(ch)
            elif ch in b"]}":
                if not stack or stack.pop() != (ord("[") if ch == ord("]") else ord("{")):
                    break
                if not stack:
                    return token.end()
    else:
        match = JSON_ATOM.match(raw, index)
        if match:
            return match.end()
    raise IntakeError("malformed JSON value")


def selected(raw, start, stop, names):
    """Index specified member slices; excluded values are never UTF-8/JSON decoded."""
    index = whitespace(raw, start)
    if raw[index] != ord("{") or raw[stop - 1] != ord("}"):
        raise IntakeError("expected a JSON object")
    fields = {}
    index = whitespace(raw, index + 1)
    while index < stop - 1:
        key_match = JSON_STRING.match(raw, index)
        if not key_match:
            raise IntakeError("expected a JSON member name")
        key = json.loads(raw[index:key_match.end()])
        colon = whitespace(raw, key_match.end())
        if raw[colon] != ord(":"):
            raise IntakeError("missing JSON member separator")
        left = whitespace(raw, colon + 1)
        right = value_end(raw, left)
        if key in names:
            if key in fields:
                raise IntakeError("duplicated native field")
            fields[key] = (left, right)
        index = whitespace(raw, right)
        if index == stop - 1:
            break
        if index >= stop or raw[index] != ord(","):
            raise IntakeError("invalid JSON object boundary")
        index = whitespace(raw, index + 1)
    return fields


def elements(raw, bounds):
    index, stop = bounds
    if raw[index] != ord("[") or raw[stop - 1] != ord("]"):
        raise IntakeError("expected a native array")
    index = whitespace(raw, index + 1)
    while index < stop - 1:
        end = value_end(raw, index)
        yield index, end
        index = whitespace(raw, end)
        if index == stop - 1:
            break
        if index >= stop or raw[index] != ord(","):
            raise IntakeError("invalid JSON array boundary")
        index = whitespace(raw, index + 1)


def value(raw, fields, key):
    if key not in fields:
        return None
    start, stop = fields[key]
    return json.loads(raw[start:stop])


def sanitize_markup(text):
    depth, cursor, output = [], 0, []
    found = False
    for marker in HIDDEN_MARKUP.finditer(text):
        found = True
        closing, name = marker.group(1), marker.group(2).lower()
        if not closing:
            if not depth:
                output.append(text[cursor:marker.start()])
            depth.append(name)
        elif depth and depth[-1] == name:
            depth.pop()
        else:
            output.clear()
            if depth:
                return "", True
        cursor = marker.end()
    if not depth:
        output.append(text[cursor:])
    return "".join(output), found


def native_id(name):
    if name is not None and (not isinstance(name, str) or not CALL_ID.fullmatch(name)):
        raise IntakeError("unsafe or unsupported native call identifier")
    return name


def public_call(raw, bounds, sensitive):
    obj = selected(raw, *bounds, {"id", "name", "arguments"})
    name = value(raw, obj, "name")
    if not isinstance(name, str) or name not in TOOLS:
        raise OutsideScope("tool_not_in_frozen_read_only_profile")
    event = {"id": native_id(value(raw, obj, "id")), "name": name}
    args = value(raw, obj, "arguments")
    if args is None:
        return event
    if not isinstance(args, dict) or not set(args) <= TOOLS[name] or any(not isinstance(item, str) for item in args.values()):
        event["arguments_withheld"] = "unsupported_public_argument_shape"
    elif any(sensitive(item) or HIDDEN_MARKUP.search(item) or URL_SECRET.search(item) for item in args.values()):
        event["arguments_withheld"] = "scope_sensitive_or_private_markup"
    else:
        event["arguments"] = args
    return event


def receipt_details(text):
    docs = list(dict.fromkeys(match.group(1) for match in DOC.finditer(text)))
    links = []
    for match in LINK.finditer(text):
        link = match[0].rstrip(".,;:!?)]}")
        try:
            target = urlsplit(link)
            if len(link) <= 400 and target.hostname and target.username is None and not URL_SECRET.search(link):
                links.append(link)
        except ValueError:
            continue
        if len(links) >= 24:
            break
    links = list(dict.fromkeys(links))
    return {"observed_document_ids": docs[:12], "observed_links": links[:5],
            "document_id_list_capped": len(docs) > 12, "link_list_capped": len(links) > 5}


def messages(raw, bounds, sensitive):
    events, omitted = [], []
    for pos, interval in enumerate(elements(raw, bounds)):
        if pos >= 512:
            raise IntakeError("native message list exceeds the calibration bound")
        obj = selected(raw, *interval, {"role", "content", "tool_calls", "name", "tool_call_id"})
        role = value(raw, obj, "role")
        if role in PRIVATE_ROLE:
            omitted.append(pos)
            continue
        if role not in PUBLIC_ROLE:
            raise IntakeError("unsupported public message role")
        event = {"pos": pos, "role": role, "surface": f"archived_{role}"}
        tool_calls = obj.get("tool_calls")
        if tool_calls and raw[tool_calls[0]:tool_calls[1]] != b"null":
            if role != "assistant":
                raise IntakeError("unexpected non-assistant call array")
            calls = [public_call(raw, call, sensitive) for call in elements(raw, tool_calls)]
            if calls:
                event["calls"] = calls
        if role == "assistant":
            event["surface"] = "archived_assistant_with_calls" if event.get("calls") else "archived_assistant_standalone"
        if role == "tool":
            name = value(raw, obj, "name")
            if name not in TOOLS:
                raise OutsideScope("receipt_not_in_frozen_read_only_profile")
            event.update(receipt_id=native_id(value(raw, obj, "tool_call_id")), tool_name=name,
                         surface="archived_tool_receipt")
        text = value(raw, obj, "content")
        if text is not None and not isinstance(text, str):
            raise IntakeError("unsupported native message text shape")
        if text is not None:
            if role == "tool":
                # The documents are data, but unsafe text and embedded secrets are still withheld.
                if sensitive(text) or HIDDEN_MARKUP.search(text) or URL_SECRET.search(text):
                    event["text_withheld"] = "scope_sensitive_or_private_markup"
                else:
                    event["text"] = text
                    event.update(receipt_details(text))
                    if ARCHIVE_TRUNCATION.search(text):
                        event["source_truncation_marker"] = True
            else:
                text, stripped = sanitize_markup(text)
                if sensitive(text) or URL_SECRET.search(text):
                    if role in {"user", "developer"}:
                        raise OutsideScope("scope_sensitive_request_or_instruction")
                    event["text_withheld"] = "scope_sensitive_content"
                else:
                    event["text"] = text
                if stripped:
                    event["private_markup_removed"] = True
        events.append(event)
    if not events or next((e for e in events if e["role"] == "user"), {}).get("text") is None:
        raise IntakeError("archived delivered question missing")
    return events, omitted


def delivered_answer(raw, fields, termination, events, omitted):
    if termination != "answer":
        return {"status": "incomplete", "native_pos": None}
    end = events[-1]
    if ((omitted and omitted[-1] > end["pos"]) or end["surface"] != "archived_assistant_standalone"
            or not end.get("text", "").strip()):
        return {"status": "unbound", "native_pos": None}
    text = end["text"]
    segment = ANSWER.findall(text)
    if len(segment) == 1:
        proposed, match = segment[0].strip(), "exact_visible_answer_tag"
    elif not segment and not ANSWER_MARKUP.search(text):
        proposed, match = text.strip(), "exact_visible_standalone"
    else:
        return {"status": "unbound", "native_pos": None}
    # This is the archived model prediction, not benchmark `answer`. Read it
    # only as an equality check against a nonempty, already public native segment.
    if not proposed or value(raw, fields, "prediction") != proposed:
        return {"status": "unbound", "native_pos": None}
    return {"status": "verified", "native_pos": end["pos"], "match": match, "text": proposed}


def clip(text, limit):
    source = text.encode()
    if len(source) <= limit:
        return text
    head = source[:limit // 2].decode(errors="ignore")
    tail = source[-(limit // 2):].decode(errors="ignore")
    return {"head": head, "tail": tail, "source_utf8_bytes": len(source),
            "omitted_utf8_range": [len(head.encode()), len(source) - len(tail.encode())]}


def packet(task, question, events, omitted, final, source, cap):
    ending = {key: item for key, item in final.items() if key != "text"}
    limit = cap
    while limit >= 32:
        projected, clipped = [], 0
        for event in events:
            row = event.copy()
            if "text" in row:
                text_limit = max(limit, 8_192) if row["pos"] == ending["native_pos"] or row["role"] == "user" else limit
                row["text"] = clip(row["text"], text_limit)
                clipped += isinstance(row["text"], dict)
            if "calls" in row:
                row["calls"] = [{**call, "arguments": {key: clip(text, limit) for key, text in call["arguments"].items()}}
                                if "arguments" in call else call for call in row["calls"]]
                clipped += sum(isinstance(item, dict) for call in row["calls"] for item in call.get("arguments", {}).values())
            if limit < 512 and row["role"] == "tool":
                if len(row.get("observed_links", [])) > 1:
                    row["observed_links"] = row["observed_links"][:1]
                    row["link_list_capped"] = True
            projected.append(row)
        output = {"schema": QUERY_SCHEMA, "task": task, "question": question, "termination": source["termination"],
                  "events": projected, "omitted_private_positions": omitted, "final": ending,
                  "stats": {"native_events": source["message_count"], "native_calls": source["call_count"],
                            "native_receipts": source["receipt_count"], "native_bound_receipts": source["bound_receipt_count"],
                            "projected_events": len(projected), "clipped_fields": clipped,
                            "withheld_event_texts": sum("text_withheld" in e for e in projected),
                            "withheld_argument_sets": sum("arguments_withheld" in c for e in projected for c in e.get("calls", []))}}
        payload = canonical(output)
        if len(payload) <= cap:
            return payload
        limit //= 2
    raise IntakeError("public evidence envelope exceeds its cap")


def project(raw, task, source, cap, terminal_cap, sensitive):
    fields = selected(raw, 0, len(raw.rstrip()), {"question", "termination", "messages", "prediction"})
    question = value(raw, fields, "question")
    if not isinstance(question, str) or digest(question.encode()) != task["question_sha256"]:
        raise IntakeError("raw question digest contradicts the frozen registration")
    termination = value(raw, fields, "termination")
    if termination != source["termination"] or termination not in {"answer", "incomplete"}:
        raise IntakeError("raw termination contradicts the frozen registration")
    if sensitive(question) or HIDDEN_MARKUP.search(question) or URL_SECRET.search(question):
        raise OutsideScope("scope_sensitive_request")
    events, omitted = messages(raw, fields["messages"], sensitive)
    if (len(events) + len(omitted) != source["message_count"]
            or sum(len(event.get("calls", [])) for event in events) != source["call_count"]
            or sum(event["role"] == "tool" for event in events) != source["receipt_count"]
            or next(event["text"] for event in events if event["role"] == "user") != question):
        raise IntakeError("public native surfaces diverge from the frozen registration")
    final = delivered_answer(raw, fields, termination, events, omitted)
    main = packet(task["task_alias"], question, events, omitted, final, source, cap)
    small = canonical({"schema": TERMINAL_SCHEMA, "task": task["task_alias"], "question": question, "final": final})
    if len(small) > terminal_cap:
        small = None  # An inexact terminal cannot stand in for the exact delivered answer.
    terminal_status = final["status"] if small is not None else "scope_unverified"
    return main, small, terminal_status


def write_new(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(payload)


def entry(directory, task, payload):
    name = f"packets/{task}.json"
    write_new(directory / name, payload)
    return {"packet": name, "packet_sha256": digest(payload), "bytes": len(payload)}


def save_lane(target, schema, context, rows):
    counts = dict(sorted(Counter(row["status"] for row in rows).items()))
    meta = {**context, "schema": schema, "registered_tasks": len(rows), "counts": counts}
    payload = canonical({**meta, "rows": rows})
    files = {row["packet"]: row["packet_sha256"] for row in rows if "packet" in row}
    write_new(target / "manifest.json", payload)
    write_new(target / "material.lock.json", canonical({**meta, "files": {**files, "manifest.json": digest(payload)}}))


def acquire(design_sha256):
    """Read exactly 24 frozen Q1 row slices, then publish both sealed reader views."""
    cap, terminal_cap = verify_design(design_sha256)
    target = HERE / "query"
    if target.exists() or target.is_symlink():
        return verify(design_sha256)
    source, addresses_hash = registration()
    context = {"design_sha256": design_sha256, "revision": source["archive_revision"],
               "addresses_sha256": addresses_hash, "slot": "Q1"}
    public_source = runpy.run_path(str(SOURCE))
    pin = public_source["read_pin"]()["Q1"]
    sensitive = runpy.run_path(str(SCOPE))["sensitive"]
    info = public_source["CACHE"].lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise IntakeError("local archive cache is not private")
    if context["revision"] != public_source["REVISION"]:
        raise IntakeError("archive revision does not match the calibration")
    with TemporaryDirectory(prefix=".bcp-v73-", dir=HERE) as staging, public_source["open_pinned"]("Q1", pin) as stream:
        directory = Path(staging) / "query"
        directory.mkdir(mode=0o700)
        terminal = directory / "terminal"
        terminal.mkdir(mode=0o700)
        query_rows, terminal_rows = [], []
        for task in source["rows"]:
            alias = task["task_alias"]
            address = task["roles"]["Q1"]
            provenance = {key: address[key] for key in ("ordinal", "offset", "bytes", "row_sha256")}
            if address["offset"] + address["bytes"] > pin["bytes"]:
                raise IntakeError("row address falls outside the Q1 archive")
            stream.seek(address["offset"])
            raw = stream.read(address["bytes"])
            if len(raw) != address["bytes"] or digest(raw) != address["row_sha256"]:
                raise IntakeError("Q1 slice no longer matches its frozen hash")
            common = {"task": alias, "question_sha256": task["question_sha256"],
                      "official_query_id_sha256": task["official_query_id_sha256"]}
            qrow = {**common, "source": provenance, "termination": address["termination"]}
            trow = {**common}
            try:
                body, small, status = project(raw, task, address, cap, terminal_cap, sensitive)
            except OutsideScope as error:
                qrow.update(status="out_of_scope", reason=str(error))
                trow.update(status="out_of_scope")
            except (KeyError, IndexError, TypeError, ValueError, RecursionError, StopIteration):
                qrow.update(status="scope_unverified", reason="unsupported_public_surface")
                trow.update(status="scope_unverified")
            else:
                qrow.update(status="ready", terminal_status=status, **entry(directory, alias, body))
                trow.update(status=status)
                if small is not None:
                    trow.update(entry(terminal, alias, small))
            query_rows.append(qrow)
            terminal_rows.append(trow)
        save_lane(terminal, TERMINAL_SCHEMA, {**context, "packet_cap_bytes": terminal_cap}, terminal_rows)
        save_lane(directory, QUERY_SCHEMA, {**context, "packet_cap_bytes": cap, "archive_sha256": pin["lfs_sha256"],
                                           "archive_bytes": pin["bytes"]}, query_rows)
        directory.rename(target)
    return verify(design_sha256)


def verify_view(target, schema, source, context, status_allowlist):
    if target.resolve() != target or not stat.S_ISDIR(target.lstat().st_mode):
        raise IntakeError("material directory is not a local directory")
    manifest_bytes = (target / "manifest.json").read_bytes()
    manifest, lock = json.loads(manifest_bytes), read(target / "material.lock.json")
    expected = {**context, "schema": schema, "registered_tasks": len(ALIASES)}
    for key, value in expected.items():
        if manifest.get(key) != value or lock.get(key) != value:
            raise IntakeError("stored material does not match its frozen identity")
    rows = manifest["rows"]
    if tuple(row["task"] for row in rows) != ALIASES:
        raise IntakeError("material does not cover all frozen calibration aliases")
    counts = dict(Counter(row["status"] for row in rows))
    if manifest["counts"] != counts or lock["counts"] != counts:
        raise IntakeError("material status totals changed")
    files = {"manifest.json": digest(manifest_bytes)}
    for row, task in zip(rows, source["rows"]):
        if (row["status"] not in status_allowlist or row["question_sha256"] != task["question_sha256"]
                or row["official_query_id_sha256"] != task["official_query_id_sha256"]):
            raise IntakeError("material changed task identity or status")
        if schema == QUERY_SCHEMA:
            address = task["roles"]["Q1"]
            if any(row["source"][key] != address[key] for key in ("ordinal", "offset", "bytes", "row_sha256")):
                raise IntakeError("material changed a sealed byte address")
        expected_packet = row["status"] in ({"ready"} if schema == QUERY_SCHEMA else {"verified", "incomplete", "unbound"})
        if ("packet" in row) != expected_packet:
            raise IntakeError("status and packet availability disagree")
        if not expected_packet:
            continue
        name = f"packets/{row['task']}.json"
        path = target / name
        if (row["packet"] != name or path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode)
                or stat.S_IMODE(path.lstat().st_mode) != 0o600):
            raise IntakeError("non-private or unexpected sealed packet path")
        data = path.read_bytes()
        if not 0 < len(data) == row["bytes"] <= context["packet_cap_bytes"] or digest(data) != row["packet_sha256"]:
            raise IntakeError("sealed packet checksum or cap mismatch")
        if schema == TERMINAL_SCHEMA:
            parsed = json.loads(data)
            if (set(parsed) != {"schema", "task", "question", "final"} or parsed["schema"] != TERMINAL_SCHEMA
                    or parsed["task"] != row["task"] or digest(parsed["question"].encode()) != task["question_sha256"]
                    or parsed["final"]["status"] != row["status"]):
                raise IntakeError("terminal form contains an unexpected field or binding")
            keys = {"status", "native_pos", "match", "text"} if row["status"] == "verified" else {"status", "native_pos"}
            if set(parsed["final"]) != keys:
                raise IntakeError("unbound terminal contains unverified answer text")
            final = parsed["final"]
            if row["status"] == "verified" and (type(final["native_pos"]) is not int or final["native_pos"] < 0
                    or final["match"] not in {"exact_visible_answer_tag", "exact_visible_standalone"}
                    or not isinstance(final["text"], str) or not final["text"].strip()):
                raise IntakeError("verified terminal has no exact visible match")
        files[name] = row["packet_sha256"]
    if lock["files"] != files:
        raise IntakeError("sealed packet set altered")
    return manifest


def verify_terminal(design_sha256):
    """Verify the gold-blind terminal view without reading the rich query evidence view."""
    _, cap = verify_design(design_sha256)
    source, addresses_hash = registration()
    context = {"design_sha256": design_sha256, "revision": source["archive_revision"],
               "addresses_sha256": addresses_hash, "slot": "Q1", "packet_cap_bytes": cap}
    return verify_view(HERE / "query/terminal", TERMINAL_SCHEMA, source, context, TERMINAL_STATUS)


def verify(design_sha256):
    cap, _ = verify_design(design_sha256)
    source, addresses_hash = registration()
    archive = read(PIN)["roles"]["Q1"]
    context = {"design_sha256": design_sha256, "revision": source["archive_revision"],
               "addresses_sha256": addresses_hash, "slot": "Q1", "packet_cap_bytes": cap,
               "archive_bytes": archive["bytes"], "archive_sha256": archive["lfs_sha256"]}
    result = verify_view(HERE / "query", QUERY_SCHEMA, source, context, STATUS)
    terminal = verify_terminal(design_sha256)
    if any(row.get("terminal_status", row["status"]) != final["status"] for row, final in zip(result["rows"], terminal["rows"])):
        raise IntakeError("separate terminal and rich Query statuses disagree")
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("design_sha256")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify-only", action="store_true")
    modes.add_argument("--verify-terminal", action="store_true")
    args = parser.parse_args()
    action = verify_terminal if args.verify_terminal else verify if args.verify_only else acquire
    try:
        manifest = action(args.design_sha256)
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        parser.exit(1, "BrowseComp calibration failed source, scope or role verification\n")
    print(json.dumps({"registered_tasks": manifest["registered_tasks"], **manifest["counts"]}, sort_keys=True))


if __name__ == "__main__":
    main()
