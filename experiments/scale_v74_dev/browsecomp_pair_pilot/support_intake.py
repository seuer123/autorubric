#!/usr/bin/env python3
"""Project the frozen BrowseComp calibration Support histories from private byte slices."""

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
EXP = HERE.parents[1]
REPO = EXP.parent
V72 = EXP / "scale_v72_dev/browsecomp_identity"
ADDRESSES = V72 / "calibration/support.json"
CHECKS = V72 / "verified_addresses.json"
SOURCE = V72 / "candidate_index.py"
PIN = EXP / "scale_v71_dev/browsecomp_report_reserve/manifest.json"
SCOPE = EXP / "scale_v71_dev/dynamic_calibration/intake.py"
PROJECTOR = EXP / "scale_v73_dev/browsecomp_calibration/intake.py"
FROZEN = {
    ADDRESSES: "62a2ec8208fad58a385bca0756dd8d13995b82816764f36401bf3b9f632ff15c",
    CHECKS: "88f0553d03386ff863e056145c0456106251ea6565ab700412513f9eb3692ecb",
    SOURCE: "01aa993983e8429b1f2b270e0d0ef4225dee1f1b6cc5a8a3ddadd1fa8fdc0bf3",
    PIN: "2a5046ad224f6d1ffb20e810d3a054a9bdd4cc89357930c08c6d24eee66bf379",
    SCOPE: "15b4444a6a7985c8772782f2cd70f287192a093551925d2cdd5993dc8a50f875",
    PROJECTOR: "bd41a9112fc0f520be8c0ca6fa833f13dd4922c042266a698b33bbbdad1fe511",
}
ALIASES = tuple(f"bcp_cal{i:03}" for i in range(1, 25))
SLOTS = ("S1", "S2", "S3")
CAP = 36_000
SCHEMA = "browsecomp_calibration_support_v1"
SOURCE_FIELDS = ("ordinal", "offset", "bytes", "row_sha256")
HEX = re.compile(r"[0-9a-f]{64}\Z")
TERMINAL_STATUS = {"verified", "incomplete", "unbound"}
STATUS = {"ready", "out_of_scope", "scope_unverified"}


class IntakeError(ValueError):
    """A roster, source address or projected Support history is invalid."""


def digest(data):
    return sha256(data).hexdigest()


def canonical(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def load_registry():
    inputs = {path: path.read_bytes() for path in FROZEN}
    if any(digest(inputs[path]) != expected for path, expected in FROZEN.items()):
        raise IntakeError("registered file or projector differs from its frozen digest")
    register, verified, upstream = (json.loads(inputs[p]) for p in (ADDRESSES, CHECKS, PIN))
    if (register["scope"] != "calibration" or not register["no_candidate_or_reference_bodies_exposed_in_registration"]
            or register["archive_revision"] != upstream["revision"]
            or tuple(row["task_alias"] for row in register["rows"]) != ALIASES
            or verified["candidate_slices_by_lane"].get("calibration/support.json") != len(ALIASES) * len(SLOTS)
            or verified["files"].get("calibration/support.json") != FROZEN[ADDRESSES]
            or verified["decoded_candidate_bodies_during_validation"] or verified["decoded_reference_answers"]):
        raise IntakeError("the v72 development Support lane was not verified")
    addresses = {}
    seen = set()
    for task in register["rows"]:
        if (set(task["roles"]) != set(SLOTS) or not HEX.fullmatch(task["question_sha256"])
                or task["question_sha256"] in seen):
            raise IntakeError("unexpected task identity or role set in the development lane")
        seen.add(task["question_sha256"])
        for slot in SLOTS:
            address = task["roles"][slot]
            if (not all(type(address[k]) is int for k in ("ordinal", "offset", "bytes"))
                    or not (address["ordinal"] > 0 and address["offset"] >= 0 and 0 < address["bytes"] <= 4 * 1024 * 1024)
                    or address["offset"] + address["bytes"] > upstream["roles"][slot]["bytes"]
                    or not HEX.fullmatch(address["row_sha256"]) or (slot, address["ordinal"]) in seen):
                raise IntakeError("invalid registered Support byte address")
            seen.add((slot, address["ordinal"]))
            addresses[(task["task_alias"], slot)] = (task["question_sha256"], address)
    pins = {slot: upstream["roles"][slot] for slot in SLOTS}
    context = {"schema": SCHEMA, "lane": "support", "revision": register["archive_revision"], "packet_cap_bytes": CAP,
               "registered_tasks": len(ALIASES), "registered_roles": len(addresses),
               "intake_sha256": digest(Path(__file__).read_bytes()),
               "source_bindings": {path.relative_to(REPO).as_posix(): h for path, h in FROZEN.items()},
               "archives": {slot: {"sha256": role["lfs_sha256"], "bytes": role["bytes"]} for slot, role in pins.items()}}
    return addresses, pins, context


def bound_receipts(events):
    calls, receipts = {}, Counter()
    for event in events:
        for call in event.get("calls", []):
            calls.setdefault(call["id"], []).append((event["pos"], call["name"]))
        if event["role"] == "tool":
            receipts[event.get("receipt_id")] += 1
    bindings = {}
    for event in events:
        if event["role"] != "tool":
            continue
        key = event.get("receipt_id")
        parents = calls.get(key, [])
        if key and receipts[key] == 1 and len(parents) == 1 and parents[0][0] < event["pos"] and parents[0][1] == event["tool_name"]:
            bindings[event["pos"]] = parents[0][0]
    return bindings


def bounded_packet(p, task, slot, question, events, private, final, address):
    bindings = bound_receipts(events)
    positions = {event["pos"]: event for event in events}
    essential = {e["pos"] for e in events if e["role"] == "user" or e["pos"] == final["native_pos"]}
    groups = {e["pos"]: [e["pos"]] for e in events if e["role"] != "tool" and e["pos"] not in essential}
    for receipt, call in bindings.items():
        groups[call].append(receipt)
    group_order = sorted(groups)
    count = len(group_order)
    while count >= 0:
        chosen = set(group_order[:(count + 1) // 2]) | set(group_order[len(group_order) - count // 2:])
        present = essential | {pos for group in chosen for pos in groups[group]}
        extra = {"slot": slot, "omitted_public_positions": sorted(set(positions) - present), "final": final}
        budget = CAP - len(canonical(extra)) - 192
        if budget < 512:
            break
        try:
            raw = p["packet"](task, question, [positions[pos] for pos in sorted(present)], private, final, address, budget)
        except p["IntakeError"]:
            pass
        else:
            packet = json.loads(raw)
            packet.update(extra, schema=SCHEMA)
            packet["stats"]["retained_bound_receipts"] = sum(row["role"] == "tool" and "text" in row for row in packet["events"])
            payload = canonical(packet)
            if len(payload) <= CAP:
                return packet, payload
        count = min(count - 1, count * 3 // 4)
    raise IntakeError("the exact question and verified final do not fit the packet cap")


def project(p, sensitive, raw, task, slot, question_sha, address):
    fields = p["selected"](raw, 0, len(raw.rstrip()), {"question", "termination", "messages", "prediction"})
    question = p["value"](raw, fields, "question")
    termination = p["value"](raw, fields, "termination")
    if (not isinstance(question, str) or digest(question.encode()) != question_sha
            or termination != address["termination"] or termination not in {"answer", "incomplete"}):
        raise IntakeError("question identity or termination disagrees with the frozen registration")
    if sensitive(question) or p["HIDDEN_MARKUP"].search(question) or p["URL_SECRET"].search(question):
        raise p["OutsideScope"]("scope_sensitive_request")
    events, omitted = p["messages"](raw, fields["messages"], sensitive)
    if (len(events) + len(omitted) != address["message_count"]
            or sum(len(event.get("calls", [])) for event in events) != address["call_count"]
            or sum(event["role"] == "tool" for event in events) != address["receipt_count"]
            or next((event.get("text") for event in events if event["role"] == "user"), None) != question):
        raise IntakeError("native public shape diverges from the registered history")
    final = p["delivered_answer"](raw, fields, termination, events, omitted)
    return bounded_packet(p, task, slot, question, events, omitted, final, address)


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(payload)


def packet_name(task, slot):
    return f"packets/{task}/{slot}.json"


def counts(rows):
    return {"status": dict(sorted(Counter(row["status"] for row in rows).items())),
            "ready_terminal": dict(sorted(Counter(row["terminal_status"] for row in rows if row["status"] == "ready").items())),
            "retained_visible_bound_receipts": sum(row.get("retained_bound_receipts", 0) for row in rows)}


def acquire():
    addresses, pins, context = load_registry()
    target = HERE / "support"
    if target.exists() or target.is_symlink():
        return verify()
    cache = runpy.run_path(str(SOURCE))
    if cache["REVISION"] != context["revision"]:
        raise IntakeError("source reader revision changed")
    info = cache["CACHE"].lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise IntakeError("Support archive cache is not private")
    p = runpy.run_path(str(PROJECTOR))
    sensitive = runpy.run_path(str(SCOPE))["sensitive"]
    with TemporaryDirectory(prefix=".bcp-support-", dir=HERE) as temp, ExitStack() as stack:
        streams = {slot: stack.enter_context(cache["open_pinned"](slot, pins[slot])) for slot in SLOTS}
        stage = Path(temp) / "support"
        stage.mkdir(mode=0o700)
        files, rows = {}, []
        for (task, slot), (question_sha, address) in addresses.items():
            stream = streams[slot]
            stream.seek(address["offset"])
            raw = stream.read(address["bytes"])
            if len(raw) != address["bytes"] or digest(raw) != address["row_sha256"]:
                raise IntakeError("registered Support byte slice was not verified")
            row = {"task": task, "slot": slot, "question_sha256": question_sha, "termination": address["termination"],
                   "source": {key: address[key] for key in SOURCE_FIELDS}}
            try:
                packet, payload = project(p, sensitive, raw, task, slot, question_sha, address)
            except p["OutsideScope"] as error:
                row.update(status="out_of_scope", reason=str(error))
            except (IndexError, KeyError, TypeError, ValueError, RecursionError):
                row.update(status="scope_unverified", reason="unsupported_public_surface_or_packet_cap")
            else:
                name = packet_name(task, slot)
                save(stage / name, payload)
                files[name] = digest(payload)
                row.update(status="ready", packet=name, packet_sha256=files[name], bytes=len(payload),
                           terminal_status=packet["final"]["status"], retained_bound_receipts=packet["stats"]["retained_bound_receipts"])
            rows.append(row)
        manifest = canonical({**context, "counts": counts(rows), "rows": rows})
        save(stage / "manifest.json", manifest)
        files["manifest.json"] = digest(manifest)
        save(stage / "material.lock.json", canonical({**context, "files": files}))
        stage.rename(target)
    return verify()


def verify():
    addresses, _, context = load_registry()
    target = HERE / "support"
    if target.resolve() != target or not stat.S_ISDIR(target.lstat().st_mode):
        raise IntakeError("unexpected sealed Support directory")
    manifest_bytes = (target / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    lock = json.loads((target / "material.lock.json").read_bytes())
    if any(manifest.get(key) != value or lock.get(key) != value for key, value in context.items()):
        raise IntakeError("Support material has mismatched inputs")
    rows = manifest["rows"]
    if tuple((row["task"], row["slot"]) for row in rows) != tuple(addresses) or counts(rows) != manifest["counts"]:
        raise IntakeError("Support role order or denominator changed")
    files = {"manifest.json": digest(manifest_bytes)}
    for row in rows:
        task, slot = row["task"], row["slot"]
        question_sha, address = addresses[(task, slot)]
        if (row["question_sha256"] != question_sha or row["status"] not in STATUS or row["termination"] != address["termination"]
                or any(row["source"][key] != address[key] for key in SOURCE_FIELDS)):
            raise IntakeError("Support identity or address changed")
        if row["status"] != "ready":
            if any(key in row for key in ("packet", "packet_sha256", "bytes", "terminal_status", "retained_bound_receipts")):
                raise IntakeError("unavailable history unexpectedly includes a projection")
            continue
        name = packet_name(task, slot)
        path = target / name
        info = path.lstat()
        if (row["packet"] != name or path.resolve() != path or not stat.S_ISREG(info.st_mode)
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise IntakeError("invalid Support packet path or privacy mode")
        payload = path.read_bytes()
        if not 0 < len(payload) == row["bytes"] <= CAP or digest(payload) != row["packet_sha256"]:
            raise IntakeError("Support packet does not match its seal or cap")
        packet = json.loads(payload)
        final = packet["final"]
        if (packet["schema"] != SCHEMA or packet["task"] != task or packet["slot"] != slot
                or packet["termination"] != address["termination"] or digest(packet["question"].encode()) != question_sha
                or final["status"] != row["terminal_status"] or final["status"] not in TERMINAL_STATUS
                or ("text" in final) != (final["status"] == "verified")):
            raise IntakeError("Support packet identity or exact final is invalid")
        bound = bound_receipts(packet["events"])
        receipts = {e["pos"] for e in packet["events"] if e["role"] == "tool"}
        visible = sum(e["pos"] in bound and "text" in e for e in packet["events"])
        if set(bound) != receipts or visible != row["retained_bound_receipts"] or visible != packet["stats"]["retained_bound_receipts"]:
            raise IntakeError("Support tool receipt is not bound to one visible earlier call")
        files[name] = row["packet_sha256"]
    if lock["files"] != files:
        raise IntakeError("Support packet set does not match the material lock")
    return manifest


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        result = (verify if args.verify_only else acquire)()
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        parser.exit(1, "BrowseComp Support material failed scope or source verification\n")
    print(json.dumps({"registered_roles": result["registered_roles"], **result["counts"]}, sort_keys=True))


if __name__ == "__main__":
    main()
