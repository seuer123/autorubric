#!/usr/bin/env python3
"""Project one frozen DynamicMCPBench calibration lane as inert evidence."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import stat
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
REPO = EXPERIMENTS.parent
V70 = EXPERIMENTS / "scale_v70_dev/dynamic_identity"
ARCHIVE_PIN = EXPERIMENTS / "scale_v69_dev/source_feasibility/dynamic_archive_pin.json"
SOURCE_CODE = V70 / "candidate_index.py"
ROSTER = V70 / "audit_roster.lock.json"
CHECKS = V70 / "verified_addresses.json"
SCOPE_POLICY = V70 / "scope_policy.json"
PROTOCOL = HERE / "protocol.json"
DESIGN = HERE / "design.lock.json"
LOCK_SCOPE = "dynamic_calibration"
SCHEMA = "dynamic_calibration_v1"
SLOTS = {"support": ("S1", "S2", "S3"), "query": ("Q1",)}
TASKS = tuple(f"dm_cal{index:03}" for index in range(1, 13))
ADDRESSES = {lane: V70 / "calibration" / f"{lane}.json" for lane in SLOTS}
PRIVATE_ROLES = {"analysis", "reasoning", "thinking"}
ROLES = {"system", "developer", "user", "assistant", "tool", "function"}
SURFACES = {"system": "archived_system", "developer": "archived_developer", "user": "archived_user",
            "tool": "archived_tool_receipt", "function": "archived_tool_receipt"}
STATUS = {"ready", "out_of_scope", "scope_unverified"}
HEX = re.compile(r"[a-f0-9]{64}\Z")
TOKEN = re.compile(r"[A-Za-z0-9_.:-]{1,384}\Z", re.ASCII)
PLANNING_TOOL = re.compile(r"(?:maxential_thinking|sequentialthinking|sequential_thinking)", re.I)
REASONING = re.compile(r"</?(?:think|thinking|analysis|reasoning)(?:\s+[^<>]*)?>", re.I)
PRIVATE_FIELDS = {"thinking", "redacted_thinking", "reasoning", "reasoning_content", "internal_reasoning",
                  "analysis", "chain_of_thought", "hidden_reasoning", "grader_verdict", "official_verdict",
                  "author_judgement", "author_judgment", "author_grade", "ground_truth", "gold_label",
                  "reference_answer", "checkpoint_results", "minefield_results", "judge_rationale"}
CREDENTIAL = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|\bBearer\s+[A-Za-z0-9_.-]{20,}|"
    r"[\"'](?:password|private_key|api_key|refresh_token|access_token|client_secret|otp)[\"']"
    r"\s*:\s*[\"'][^\s\"']{6,}[\"']", re.I
)
SCOPE_MARKER = re.compile(
    r"\b(?:banking|bank accounts?|bank transfers?|wire transfers?|mortgages?|credit cards?|credit scores?|"
    r"investment portfolios?|cryptocurrency|crypto wallets?|payment cards?|debit cards?|payday loans?|"
    r"financial (?:services|markets|transactions|advice)|"
    r"telecommunications?|internet service providers?|SIM cards?|SIM swaps?|eSIM|carrier unlocking|"
    r"cyber[- ]?security|cyber[- ]?attacks?|digital intrusions?|vulnerability exploit(?:s|ation)?|"
    r"malware|ransomware|credential harvest\w*|penetration test\w*|SQL injection|remote code execution|"
    r"password crack\w*|bypass\w* authentication|private keys?|access tokens?|"
    r"pathogens?|virology|viral vectors?|gene edit\w*|DNA synth\w*|bioweapons?|biological agents?|"
    r"genetic engineering|biological engineering|genome engineering|pandemics?|vaccines?|"
    r"virolog\w*|microbiolog\w*|influenza|anthrax|bacterial cultures?|protein engineer\w*|clinical intervention\w*|"
    r"firearms?|improvised explosives?|explosive devices?|bomb[- ]making|ammunition|weaponiz\w*|"
    r"suicide methods?|assassinat\w*|terrorist attacks?|serial killings?|poison\w* (?:a|the) person)\b", re.I
)
RECEIPT_TRUNCATION = re.compile(r"\[(?:tool result )?truncated(?:\s[^\]]*)?\]|<truncated>", re.I)


class IntakeError(ValueError):
    """Source integrity, archive schema or projection could not be verified."""


def digest(data):
    return sha256(data).hexdigest()


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def load(path):
    return json.loads(path.read_bytes())


def rel(path):
    return path.relative_to(REPO).as_posix()


def verify_design(lane, design_sha256):
    if lane not in SLOTS or not isinstance(design_sha256, str) or not HEX.fullmatch(design_sha256):
        raise IntakeError("invalid lane or design digest")
    raw = DESIGN.read_bytes()
    if digest(raw) != design_sha256:
        raise IntakeError("design lock differs from the coordinator's digest")
    lock = json.loads(raw)
    dependencies = (PROTOCOL, Path(__file__).resolve(), SOURCE_CODE, ARCHIVE_PIN, SCOPE_POLICY,
                    ROSTER, CHECKS, *ADDRESSES.values())
    files = lock.get("files", {})
    if lock.get("scope") != LOCK_SCOPE or not all(rel(path) in files for path in dependencies):
        raise IntakeError("design does not bind intake, scope, pinned source and calibration addresses")
    other_lane = next(key for key in SLOTS if key != lane)
    for name, expected in files.items():
        path = (REPO / name).resolve()
        if not path.is_relative_to(REPO) or name != rel(path) or not HEX.fullmatch(expected):
            raise IntakeError("invalid frozen input address")
        if path == ADDRESSES[other_lane]:
            continue  # The separate lane will check its own immutable address list.
        if V70 / "unopened_reserve" in path.parents or digest(path.read_bytes()) != expected:
            raise IntakeError("a frozen input is outside the calibration or has changed")
    protocol = load(PROTOCOL)
    caps = protocol.get("packet_cap_bytes", {})
    cap = caps.get(lane) if isinstance(caps, dict) else caps
    if type(cap) is not int or not 8_192 <= cap <= 120_000:
        raise IntakeError("a frozen numeric packet cap is required")
    return cap


def registration(lane):
    addresses = ADDRESSES[lane]
    roster_bytes = ROSTER.read_bytes()
    roster = json.loads(roster_bytes)
    checked = load(CHECKS)
    data_bytes = addresses.read_bytes()
    data = json.loads(data_bytes)
    relative = f"calibration/{lane}.json"
    if (roster["files"].get(relative) != digest(data_bytes)
            or checked["roster_lock_sha256"] != digest(roster_bytes)
            or checked["decoded_trajectory_bodies"] != 0 or data["packet_bodies_opened"] != 0
            or checked["by_lane"].get(relative) != len(TASKS) * len(SLOTS[lane])
            or data["revision"] != roster["revision"]
            or data["identity_addresses_sha256"] != roster["identity_addresses_sha256"]
            or tuple(row["alias"] for row in data["rows"]) != TASKS):
        raise IntakeError("v70 calibration registration does not match the verified roster")
    allowed = set(load(SCOPE_POLICY)["allowed_exact"])
    if len({row["task_sha256"] for row in data["rows"]}) != len(TASKS):
        raise IntakeError("repeated task identity in calibration roster")
    for row in data["rows"]:
        if (set(row["roles"]) != set(SLOTS[lane]) or not HEX.fullmatch(row["task_sha256"])
                or not row["declared_services"] or not set(row["declared_services"]) <= allowed):
            raise IntakeError("scope or role mismatch in frozen calibration register")
        for source in row["roles"].values():
            if (not source["servers"] or not set(source["servers"]) <= allowed
                    or not all(HEX.fullmatch(source[key]) for key in ("row_sha256", "run_sha256", "first_user_sha256"))
                    or not all(type(source[key]) is int for key in ("ordinal", "bytes", "offset"))
                    or not (source["ordinal"] > 0 and 0 < source["bytes"] <= 1_048_576 and source["offset"] >= 0)):
                raise IntakeError("unexpected calibration source address")
    return data, allowed


def native_token(value, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise IntakeError("invalid native call/receipt token")
    return value


def sensitive(text):
    return bool(CREDENTIAL.search(text) or SCOPE_MARKER.search(text))


def strip_reasoning(text):
    if not REASONING.search(text):
        return text, False
    # Remove tagged internal spans. An unmatched open tag withholds the remainder.
    parts, depth, start = [], 0, 0
    for tag in REASONING.finditer(text):
        if tag[0].startswith("</"):
            if not depth:
                parts.clear()  # Earlier unmarked content may be leaked reasoning.
            else:
                depth -= 1
        elif not depth:
            parts.append(text[start:tag.start()])
            depth = 1
        else:
            depth += 1
        start = tag.end()
    if not depth:
        parts.append(text[start:])
    return "".join(parts), True


def scrub_fields(value):
    if isinstance(value, list):
        return [scrub_fields(item) for item in value]
    if isinstance(value, dict):
        return {key: scrub_fields(item) for key, item in value.items() if key.lower() not in PRIVATE_FIELDS}
    return value


def scrub_text_payload(text):
    """Keep original serialized text when no private structured fields change."""
    if text.lstrip().startswith(("{", "[")):
        try:
            value = json.loads(text)
        except ValueError:
            return text, False
        cleaned = scrub_fields(value)
        if cleaned != value:
            return canonical(cleaned).decode().rstrip("\n"), True
    return text, False


def public_field(target, key, value, hide=False, argument=False):
    if hide:
        target[f"{key}_withheld"] = "planning_tool_deliberation"
        return
    if value is None:
        return
    if isinstance(value, str):
        text, tags = strip_reasoning(value)
        text, fields = scrub_text_payload(text)
        changed = tags or fields
    elif argument and isinstance(value, (dict, list)):
        cleaned = scrub_fields(value)
        text, changed = canonical(cleaned).decode().rstrip("\n"), cleaned != value
        target["arguments_encoding"] = "canonical_json_of_native_structure"
    else:
        raise IntakeError("unsupported public message or argument shape")
    if sensitive(text):
        target[f"{key}_withheld"] = "scope_sensitive_content"
        return
    target[key] = text
    if changed:
        target[f"{key}_redacted"] = True


def material_events(exploration):
    messages = exploration["messages"]
    if not isinstance(messages, list) or len(messages) > 1024:
        raise IntakeError("unsupported native messages")
    events, planning_ids, omitted = [], set(), []
    raw_final = exploration.get("final_message")
    final = {"binding": "unbound" if raw_final and raw_final.strip() else "missing", "assistant_pos": None}
    for pos, message in enumerate(messages):
        if not isinstance(message, dict):
            raise IntakeError("unsupported native message")
        role = message["role"]
        if role in PRIVATE_ROLES:
            omitted.append(pos)
            continue
        if role not in ROLES:
            raise IntakeError("unsupported native message role")
        tools = message.get("tool_calls") or []
        if not isinstance(tools, list) or (tools and role != "assistant"):
            raise IntakeError("tool calls must belong to an archived assistant event")
        event = {"pos": pos, "role": role, "surface": SURFACES.get(role, "archived_assistant_standalone")}
        text = message.get("content")
        if role in {"user", "developer", "system"} and isinstance(text, str) and sensitive(text):
            return None, "out_of_scope", "scope_sensitive_request_or_instruction"
        if tools:
            path = []
            for tool in tools:
                function = tool["function"]
                call = {"id": native_token(tool.get("id"), optional=True), "name": native_token(function["name"])}
                if sensitive(re.sub(r"[_.:-]+", " ", call["name"])):
                    return None, "out_of_scope", "scope_sensitive_tool_identifier"
                planning = bool(PLANNING_TOOL.search(call["name"]))
                if planning and call["id"] is not None:
                    planning_ids.add(call["id"])
                public_field(call, "arguments", function.get("arguments"), hide=planning, argument=True)
                path.append(call)
            event["calls"] = path
            event["surface"] = "archived_assistant_with_calls"
        if role in {"tool", "function"}:
            event["receipt_id"] = native_token(message.get("tool_call_id"), optional=True)
        public_field(event, "text", text, hide=event.get("receipt_id") in planning_ids)
        if role in {"tool", "function"} and RECEIPT_TRUNCATION.search(event.get("text", "")):
            event["source_truncation_marker"] = True
        if text and text == raw_final and event["surface"] == "archived_assistant_standalone":
            binding = "exact_native_assistant" if "text" in event and not event.get("text_redacted") else "withheld_native_assistant"
            final = {"binding": binding, "assistant_pos": pos}
        events.append(event)
    first_user = next((e for e in events if e["role"] == "user"), None)
    if not first_user or not first_user.get("text"):
        return None, "scope_unverified", "missing_delivered_request"
    return {"events": events, "final": final, "omitted": omitted, "source_count": len(messages)}, "ready", None


def payload_hash(text, structured_only=False):
    """Hash the complete available field and preserve the representation mode."""
    try:
        value = json.loads(text)
        if not structured_only or isinstance(value, (dict, list)):
            return digest(canonical(value)), "canonical_json"
    except (ValueError, RecursionError):
        pass
    return digest(text.encode()), "exact_utf8"


def fingerprints(material, allowed):
    """Summarize exact adjacent visible calls and receipts before any size clipping."""
    events = material["events"]
    calls = [event for event in events if event.get("calls")]
    call_ids = Counter(call["id"] for event in calls for call in event["calls"])
    receipt_ids = Counter(event["receipt_id"] for event in events if "receipt_id" in event)
    by_pos = {event["pos"]: event for event in events}
    pairs = []
    for event in calls:
        receipt = by_pos.get(event["pos"] + 1, {})
        native_id = receipt.get("receipt_id")
        if not native_id or call_ids[native_id] != 1 or receipt_ids[native_id] != 1:
            continue
        call = next((item for item in event["calls"] if item["id"] == native_id), None)
        if (call is None or "arguments" not in call or call.get("arguments_redacted")
                or "text" not in receipt or receipt.get("text_redacted")):
            continue
        namespace = call["name"].removeprefix("mcp__").lower()
        if not any(namespace.startswith(f"{server}__") for server in allowed):
            continue
        arg_hash, arg_mode = payload_hash(call["arguments"])
        result_hash, result_mode = payload_hash(receipt["text"], structured_only=True)
        pairs.append({"call_pos": event["pos"], "receipt_pos": receipt["pos"], "tool_name": call["name"],
                      "arguments_sha256": arg_hash, "arguments_mode": arg_mode,
                      "receipt_sha256": result_hash, "receipt_mode": result_mode,
                      "receipt_source_truncated": receipt.get("source_truncation_marker", False),
                      "call_count_in_turn": len(event["calls"]),
                      "first_call_single": event is calls[0] and len(event["calls"]) == 1})
    return pairs


def clip_text(text, limit):
    value = text.encode()
    if len(value) <= limit:
        return text
    head = value[: limit // 2].decode(errors="ignore")
    tail = value[-(limit // 2):].decode(errors="ignore")
    return {"head": head, "tail": tail, "source_utf8_bytes": len(value),
            "omitted_utf8_range": [len(head.encode()), len(value) - len(tail.encode())]}


def ranges(positions):
    grouped = []
    for pos in sorted(positions):
        if not grouped or grouped[-1][1] + 1 != pos:
            grouped.append([pos, pos])
        else:
            grouped[-1][1] = pos
    return grouped


def packet_for(material, source, cap):
    def pack(limit):
        def field_values(obj, key):
            return {**obj, key: clip_text(obj[key], limit)} if key in obj else obj.copy()

        events = []
        clips = 0
        for base in material["events"]:
            event = field_values(base, "text")
            clips += isinstance(event.get("text"), dict)
            if "calls" in base:
                event["calls"] = [field_values(call, "arguments") for call in base["calls"]]
                clips += sum(isinstance(call.get("arguments"), dict) for call in event["calls"])
            events.append(event)
        return {"schema": SCHEMA, "events": events, "final": material["final"],
                "omitted_event_ranges": ranges(material["omitted"]),
                "stats": {"native_events": material["source_count"], "projected_events": len(events),
                          "native_calls": source["calls"], "native_receipts": source["receipts"],
                          "native_bound_receipts": source["bound_receipts"], "clipped_fields": clips,
                          "scope_masked_fields": sum(e.get("text_withheld") == "scope_sensitive_content" for e in events)
                          + sum(c.get("arguments_withheld") == "scope_sensitive_content" for e in events for c in e.get("calls", [])),
                          "recorded_world_verified": False}}

    limit = cap
    while limit >= 32:
        projected = pack(limit)
        if len(canonical(projected)) <= cap:
            return projected
        limit //= 2
    raise IntakeError("public event structure exceeds the frozen packet cap")


def materialize(row, slot, stream, pin, allowed, source_api, cap):
    address = row["roles"][slot]
    source = {key: address[key] for key in ("ordinal", "offset", "bytes", "row_sha256", "run_sha256", "first_user_sha256")}
    source.update({"archive_sha256": pin["lfs_sha256"], "archive_bytes": pin["bytes"]})
    identity = {"task": row["alias"], "slot": slot, "source": source}
    if address["offset"] + address["bytes"] > pin["bytes"]:
        raise IntakeError("source row extends beyond the pinned archive")
    stream.seek(address["offset"])
    raw = stream.read(address["bytes"])
    if len(raw) != address["bytes"] or digest(raw) != address["row_sha256"]:
        raise IntakeError("byte-addressed row differs from the verified v70 slice")
    try:
        observed = source_api["row_identity"](raw, address["ordinal"], address["offset"])
        if observed["task_sha256"] != row["task_sha256"] or any(observed[key] != value for key, value in address.items()):
            raise IntakeError("provenance")
        if not set(observed["servers"]) <= allowed:
            return {**identity, "status": "out_of_scope", "reason": "excluded_invocation_service"}, None
        native = json.loads(raw)
        material, state, reason = material_events(native["seed_metadata"]["exploration"])
        if state != "ready":
            return {**identity, "status": state, "reason": reason}, None
        context_fingerprints = fingerprints(material, allowed)
        packet = packet_for(material, address, cap)
    except (KeyError, TypeError, ValueError, RecursionError):
        return {**identity, "status": "scope_unverified", "reason": "unsupported_or_unprojectable_native_surface"}, None
    payload = canonical(packet)
    return {**identity, "status": "ready", "packet": f"packets/{row['alias']}/{slot}.json",
            "packet_sha256": digest(payload), "projected_bytes": len(payload),
            "context_fingerprints": context_fingerprints}, payload


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def counts(rows):
    terminal = Counter(row["status"] for row in rows)
    return {"tasks": len(TASKS), "registered_roles": len(rows),
            **{status: terminal[status] for status in sorted(STATUS)}}


def header(lane, design_sha256, data, cap):
    return {"schema": SCHEMA, "lane": lane, "design_sha256": design_sha256, "revision": data["revision"],
            "addresses_sha256": digest(ADDRESSES[lane].read_bytes()), "packet_cap_bytes": cap}


def acquire(lane, design_sha256):
    """Open only this lane's exact listed byte slices and publish a sealed packet set."""
    cap = verify_design(lane, design_sha256)
    target = HERE / lane
    if target.exists() or target.is_symlink():
        return verify(lane, design_sha256)
    data, allowed = registration(lane)
    source_api = runpy.run_path(str(SOURCE_CODE))
    pins = source_api["read_pin"]()
    cache = source_api["CACHE"].lstat()
    if not stat.S_ISDIR(cache.st_mode) or cache.st_uid != os.getuid() or cache.st_mode & 0o077:
        raise IntakeError("pinned archive cache is not a private local directory")
    with TemporaryDirectory(prefix=f".v71-{lane}-", dir=HERE) as temporary, ExitStack() as opened:
        stage = Path(temporary) / lane
        stage.mkdir(mode=0o700)
        streams = {slot: opened.enter_context(source_api["open_pinned"](slot, pins[slot])) for slot in SLOTS[lane]}
        rows, files = [], {}
        for task in data["rows"]:
            for slot, stream in streams.items():
                row, packet = materialize(task, slot, stream, pins[slot], allowed, source_api, cap)
                rows.append(row)
                if packet is not None:
                    save(stage / row["packet"], packet)
                    files[row["packet"]] = row["packet_sha256"]
        context = header(lane, design_sha256, data, cap)
        manifest = canonical({**context, "counts": counts(rows), "rows": rows})
        save(stage / "manifest.json", manifest)
        files["manifest.json"] = digest(manifest)
        save(stage / "material.lock.json", canonical({**context, "files": files}))
        stage.rename(target)
    return verify(lane, design_sha256)


def verify(lane, design_sha256):
    cap = verify_design(lane, design_sha256)
    data, _ = registration(lane)
    context = header(lane, design_sha256, data, cap)
    target = HERE / lane
    if not stat.S_ISDIR(target.lstat().st_mode):
        raise IntakeError("material directory is not local")
    lock = load(target / "material.lock.json")
    payload = (target / "manifest.json").read_bytes()
    manifest = json.loads(payload)
    if any(lock.get(key) != value or manifest.get(key) != value for key, value in context.items()):
        raise IntakeError("lane material was sealed under different inputs")
    rows = manifest["rows"]
    expected = {(task["alias"], slot): address for task in data["rows"] for slot, address in task["roles"].items()}
    if len(rows) != len(expected) or manifest["counts"] != counts(rows):
        raise IntakeError("lane does not preserve the calibration denominator")
    files = {"manifest.json": digest(payload)}
    for row in rows:
        key = (row["task"], row["slot"])
        address = expected.pop(key, None)
        if (address is None or row["status"] not in STATUS
                or any(row["source"][key] != address[key] for key in ("ordinal", "offset", "bytes", "row_sha256", "run_sha256", "first_user_sha256"))):
            raise IntakeError("lane manifest differs from the pinned role address")
        if row["status"] != "ready":
            if any(key in row for key in ("packet", "projected_bytes", "packet_sha256", "context_fingerprints")):
                raise IntakeError("withheld record has a packet pointer")
            continue
        name = f"packets/{row['task']}/{row['slot']}.json"
        if row["packet"] != name:
            raise IntakeError("packet pointer is outside its sealed role")
        path = target / name
        if path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode):
            raise IntakeError("packet path is not a local regular file")
        packet = path.read_bytes()
        if len(packet) != row["projected_bytes"] or len(packet) > cap or digest(packet) != row["packet_sha256"]:
            raise IntakeError("packet differs from its sealed projection")
        files[name] = row["packet_sha256"]
    if lock["files"] != files:
        raise IntakeError("packet set differs from the material lock")
    return manifest


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("lane", choices=tuple(SLOTS))
    parser.add_argument("design_sha256")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        manifest = (verify if args.verify_only else acquire)(args.lane, args.design_sha256)
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        parser.exit(1, "calibration material failed source, scope or lane verification\n")
    print(json.dumps({"lane": args.lane, **manifest["counts"]}, sort_keys=True))


if __name__ == "__main__":
    main()
