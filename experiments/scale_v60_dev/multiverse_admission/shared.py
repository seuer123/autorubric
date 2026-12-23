"""Verify frozen role objects and project the author-exported visible history."""

from collections import Counter
from gzip import GzipFile
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ROOT = EXP.parent
LOCK = HERE / "registration.lock.json"
PROTOCOL = json.loads((HERE / "protocol.json").read_bytes())
sys.path.insert(0, str(EXP / "scale_v56_dev" / "wildclaw_projection"))
from projector import project, wire_bytes


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha(value):
    return sha256(value).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def read(path):
    return json.loads(path.read_bytes())


def seal(path, obj):
    payload = canonical(obj) + b"\n"
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"Frozen output differs: {path.name}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(payload)


def json_get(url):
    with urlopen(Request(url, headers={"Accept": "application/json"}), timeout=35) as resp:
        body = resp.read(16_000_001)
    assert len(body) <= 16_000_000
    return json.loads(body), sha(body)


def registry():
    lock = read(LOCK)
    for name, expected in lock["files"].items():
        path = (ROOT / name).resolve()
        assert path.is_relative_to(ROOT) and digest(path) == expected, name
    return read(HERE / "registration.json")["rows"]


def verbatim(source):
    return source if isinstance(source, str) else canonical(source).decode("utf-8")


def explicit_error(output):
    # Website exports have no native isError. Read only affirmative response fields.
    if isinstance(output, str) and output.lstrip().startswith("{"):
        try:
            output = json.loads(output)
        except ValueError:
            return None
    if not isinstance(output, dict):
        return None
    for field in ("success", "ok"):
        if type(output.get(field)) is bool:
            return not output[field]
    if output.get("error") or type(output.get("isError")) is bool and output["isError"]:
        return True
    return None


def events_of(export):
    step_roles = {"system": "system", "user": "user", "response": "assistant",
                  "tool_use": "assistant", "tool_result": "toolResult"}
    group_calls, group_receipts, events = [], [], []

    def close_block():
        left, right = (Counter(row["tool"] for row in group) for group in (group_calls, group_receipts))
        receipts = {row["tool"]: row for row in group_receipts if right[row["tool"]] == 1}
        for call in group_calls:
            name = call["tool"]
            result = receipts.get(name)
            if name and left[name] == 1 and result and call["pos"] < result["pos"]:
                result["link"] = call["calls"][0]["id"]
        group_calls.clear()
        group_receipts.clear()

    for ix, step in enumerate(export["steps"], 1):
        assert step["step"] == ix
        action = step["action"]
        if action == "thought":
            continue
        role = step_roles[action]
        serial = f"s{ix:04d}"
        event = {"pos": len(events) + 1, "id": serial, "role": role, "text": "", "calls": [],
                 "tool": None, "link": None, "is_error": None}
        if action == "tool_use":
            if group_receipts:
                close_block()
            event["tool"] = step["tool"]
            event["calls"] = [{"id": f"public:{serial}", "name": step["tool"], "arguments": step["input"]}]
            group_calls.append(event)
        elif action == "tool_result":
            event["tool"] = step["tool"]
            event["text"] = verbatim(step["output"])
            event["is_error"] = explicit_error(step["output"])
            group_receipts.append(event)
        else:
            close_block()
            event["text"] = verbatim(step["content"])
        events.append(event)
    close_block()

    final = export["finalResponse"]
    assert isinstance(final, str)
    last_response = next((e for e in reversed(events) if e["role"] == "assistant" and e["text"].strip()), None)
    if not final.strip():
        final_event = None
    elif last_response and last_response["text"].strip() == final.strip():
        final_event = last_response["pos"]
    else:
        final_event = len(events) + 1
        events.append({"pos": final_event, "id": "export:finalResponse", "role": "assistant", "text": final,
                       "calls": [], "tool": None, "link": None, "is_error": None})
    return events, final_event


def fetch(task, source):
    rows = {r["task"]: r for r in registry()}
    row = rows[task]
    assert source in row["roles"].values(), "Source outside assigned roster"
    with urlopen(Request(source["url"], headers={"Accept-Encoding": "identity"}), timeout=35) as response:
        packed = response.read(source["source_bytes"] + 1)
    assert len(packed) == source["source_bytes"]
    header = f"blob {len(packed)}\0".encode("ascii")
    assert sha1(header + packed).hexdigest() == source["source_git_blob"]
    with GzipFile(fileobj=BytesIO(packed)) as stream:
        raw = stream.read(12_000_001)
    assert len(raw) <= 12_000_000
    export = json.loads(raw)
    assert (export["release"], export["harness"], export["schemaVersion"]) == ("v1.1.0", "bare", 1)
    assert (export["taskId"], export["modelId"], export["setting"]) == (row["task_id"], source["model"], row["setting"])
    events, final_event = events_of(export)
    return {"events": events, "git_blob": source["source_git_blob"], "source_bytes": len(packed),
            "source_sha256": sha(packed), "termination": export["termination"], "final_response_pos": final_event}


def bindings(record):
    events = record["events"]
    authority = [sha(e["text"].encode()) for e in events if e["role"] == "system"]
    users = [sha(e["text"].encode()) for e in events if e["role"] == "user"]
    return {"delivered_authority_sha256": authority, "first_user_sha256": users[0] if users else None,
            "delivered_user_sha256": users, "termination": record["termination"],
            "final_response_pos": record["final_response_pos"]}


def project_role(record, lane):
    cap_key = {"support": "history_bytes", "query": "evaluation_bytes"}[lane]
    cap = PROTOCOL["common_projection"][cap_key]
    source = record["events"]
    by_pos = {e["pos"] for e in source if e["role"] == "system"}
    # Preserve delivered authority with the same priority as a user instruction.
    surface = [{**e, "role": "user"} if e["pos"] in by_pos else e for e in source]
    reserve = 2 * len(by_pos)
    result = project(surface, cap - reserve, mode="mixed")
    for event in result["events"]:
        if event["pos"] in by_pos:
            event["role"] = "system"
    assert wire_bytes(result) <= cap
    return result
