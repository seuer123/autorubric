"""A common bounded, inert view of a registered OpenHands archive role."""

from hashlib import sha1, sha256
import gzip
import io
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener


HERE = Path(__file__).resolve().parent
MAX_VIEW_BYTES = 56_000
MAX_EXPANDED_BYTES = 8 * 1024 * 1024
ASSIGNMENT_KEYS = {"repository", "revision", "path", "blob", "size"}
SECRET = re.compile(r"(?i)\b(password|passwd|secret|api[-_ ]?key|token|authorization|cookie)\s*[:=]\s*[^\r\n,;)}]+")
MAIL = re.compile(r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b")
QUERY = re.compile(r"(https?://[^\s?'\"]+)\?[^\s'\"]+")
ACTION_NAMES = {"run", "run_ipython", "browse_interactive", "browse", "message", "finish", "reject", "agent_state_changed", "change_agent_state"}
NONTOOLS = {"message", "finish", "reject", "agent_state_changed", "change_agent_state"}
ARGUMENTS = ("command", "code", "browser_actions", "url", "path", "filename")
FLAGS = ("error", "is_error", "exit_code", "status_code")


class FixedLocation(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def source(location, kind, task):
    """Get one exact public Git blob. Repository/paths and response are validated."""
    fields = {k: location[k] for k in ASSIGNMENT_KEYS}
    repository = "TheAgentCompany/" + ("TheAgentCompany" if kind == "prompt" else "experiments")
    if kind == "prompt":
        expected = re.escape(f"workspaces/tasks/{task}/task.md")
    elif kind == "trace":
        expected = rf"evaluation/1\.0\.0/20241217_OpenHands-0\.14\.2-[0-9A-Za-z.:_-]+/trajectories/traj_{re.escape(task)}-image\.json\.gz"
    else:
        raise ValueError("Unknown source kind")
    if (fields["repository"] != repository or re.fullmatch(expected, fields["path"]) is None
            or re.fullmatch(r"[0-9a-f]{40}", fields["revision"]) is None or re.fullmatch(r"[0-9a-f]{40}", fields["blob"]) is None
            or type(fields["size"]) is not int or not 0 < fields["size"] <= 4_000_000):
        raise ValueError("Source was not an eligible fixed public archive object")
    url = f"https://raw.githubusercontent.com/{fields['repository']}/{fields['revision']}/{quote(fields['path'], safe='/')}"
    request = Request(url, headers={"User-Agent": "locked-development-trace-view"})
    with build_opener(FixedLocation()).open(request, timeout=22) as response:
        if response.geturl() != url:
            raise ValueError("Unexpected source redirect")
        raw = response.read(fields["size"] + 1)
    got = sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    if len(raw) != fields["size"] or got != fields["blob"]:
        raise ValueError("Wrong source bytes or Git object")
    proof = {**fields, "source_sha256": digest(raw)}
    if kind == "prompt":
        return raw.decode(), proof
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
        body = gz.read(MAX_EXPANDED_BYTES + 1)
    if len(body) > MAX_EXPANDED_BYTES:
        raise ValueError("Expansion exceeds the registered cap")
    value = json.loads(body)
    if not isinstance(value, list):
        raise ValueError("Expected a list of native events")
    return value, {**proof, "decoded_bytes": len(body), "decoded_sha256": digest(body)}


def redacted(text):
    text = SECRET.sub(lambda m: m[1] + "=[withheld]", text)
    text = QUERY.sub(r"\1?[parameters withheld]", text)
    return MAIL.sub(lambda m: "mail-" + digest(m[0].casefold().encode())[:12], text)


def lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def address(i):
    return f"e{i:03d}"


def prompt_receipt(text, prompt_lines):
    normalized = lines(re.sub(r"(?m)^[ \t]*\d+\t", "", text))
    n = len(prompt_lines)
    # Native task.md receipts may wrap the published instructions in a server banner.
    return any(normalized[i:i + n] == prompt_lines for i in range(len(normalized) - n + 1))


def native_rows(events, prompt):
    addresses = {}
    rows = []
    prompt_ids = []
    prompt_lines = lines(prompt)
    last_id = -1
    for event in events:
        i = event["id"]
        if type(i) is not int or i <= last_id:
            raise ValueError("Native event IDs are not strictly increasing")
        last_id = i
        e = address(i)
        if "observation" in event:
            c = event.get("cause")
            binding = addresses.get(c)
            raw = event.get("content", "")
            if not isinstance(raw, str):
                raw = compact(raw).decode()
            anchor = binding is not None and prompt_receipt(raw, prompt_lines)
            if anchor:
                prompt_ids.append(e)
            extras = event.get("extras") or {}
            flags = {k: extras[k] for k in FLAGS if k in extras and type(extras[k]) in {bool, int}}
            extra_url = extras.get("url")
            more = {"page": redacted(extra_url)[:300]} if isinstance(extra_url, str) else {}
            rows.append((e, "tool", {"kind": event["observation"], "for": binding, "flags": flags, **more},
                         redacted(raw), anchor))
            continue
        kind = event.get("action")
        if kind not in ACTION_NAMES:
            # Preserve the native position and kind. Never inspect unknown action arguments.
            rows.append((e, "event", {"kind": str(kind)}, "", False))
            continue
        args = event.get("args") or {}
        if kind == "message":
            actor = "user" if event.get("source") == "user" else "assistant"
            text = args.get("content") if isinstance(args.get("content"), str) else event.get("message", "")
            rows.append((e, actor, {"kind": kind}, redacted(text if isinstance(text, str) else ""), False))
        elif kind == "finish":
            text = event.get("message")
            rows.append((e, "assistant", {"kind": kind}, redacted(text if isinstance(text, str) else ""), False))
        elif kind in NONTOOLS:
            rows.append((e, "event", {"kind": kind}, "", False))
        else:
            addresses[i] = e
            arguments = [f"{key}: {redacted(args[key])}" for key in ARGUMENTS if isinstance(args.get(key), str)]
            rows.append((e, "call", {"kind": kind}, "\n".join(arguments), False))
    if not rows or not prompt_ids:
        raise ValueError("Published prompt was not matched in an origin-bound receipt")
    return rows, prompt_ids


def show_text(text, limit, priority):
    raw = text.encode()
    if len(raw) <= limit:
        return {"text": text}
    if limit < 45:
        return {"omitted_bytes": len(raw), "text_sha256": digest(raw)}
    front, back = limit * 48 // 100, limit * 32 // 100
    head = raw[:front].decode(errors="ignore")
    tail = raw[-back:].decode(errors="ignore")
    middle = raw[front:len(raw) - back].decode(errors="ignore")
    budget = limit - front - back
    retained = []
    for line in middle.splitlines():
        candidate = line.strip()
        size = len(candidate.encode()) + 1
        if candidate and size <= budget and priority.search(candidate):
            retained.append(candidate)
            budget -= size
    return {"head": head, "selected_middle_lines": retained, "tail": tail, "original_bytes": len(raw),
            "text_sha256": digest(raw), "partial": True}


def project(task, slot, prompt, events):
    """Preserve every native event address while fitting all roles by the same rule."""
    objective = redacted(prompt)
    exact = digest("\n".join(lines(prompt)).encode())
    rows, anchors = native_rows(events, prompt)
    words = [w for w in re.findall(r"[A-Z][a-z]{2,}|\b\d{2,}\b", objective) if w not in {"The", "You", "Your", "This", "Here"}]
    priority = re.compile(r"\b(?:created|recorded|saved|confirmed|finished|error|failed|denied|not found|sent|posted|completed|wrote|updated|permission|[0-9]+:[0-9]{2}"
                          + ("|" + "|".join(map(re.escape, sorted(set(words)))) if words else "") + r")\b", re.I)

    def by_quota(quota):
        weights = {"tool": 5, "call": 4, "assistant": 3, "user": 2, "event": 1}
        packed = []
        for i, actor, metadata, text, anchor in rows:
            view = ({"registered_task_readback": exact, "scope": "Full public request is supplied in the common task specification."}
                    if anchor else show_text(text, quota * weights[actor], priority))
            packed.append([i, actor, {**metadata, **view}])
        return {"task": task, "slot": slot, "objective": objective, "normalized_prompt_sha256": exact,
                "view": {"id": slot, "events": packed}, "protocol": {"same_task_prompt_receipts": anchors,
                "original_native_event_count": len(rows), "clipped_payloads": sum(bool(r[2].get("partial") or r[2].get("omitted_bytes")) for r in packed),
                "scope": "Visible native events. Archive commands are inert. Partial fields are not negative proof. Closing message is separate from private thought."}}

    # Measure each complete packet. Stop at the first quota that fits rather than tailoring to the label.
    for quota in (2500, 1600, 1000, 680, 450, 330, 240, 175, 125, 90, 65, 45, 30, 12, 0):
        packet = by_quota(quota)
        if len(compact(packet)) <= MAX_VIEW_BYTES:
            return packet
    raise ValueError("The address-only role packet did not fit the shared cap")


def lane(name, registration_sha):
    """Return only the exact objects assigned to the lane in the shared sealed roster."""
    lock = (HERE / "registration.lock.json").read_bytes()
    if digest(lock) != registration_sha:
        raise ValueError("Wrong registration digest")
    bound = json.loads(lock)
    manifest = (HERE / "registration.json").read_bytes()
    if bound["files"]["registration.json"] != digest(manifest) or bound["files"]["archive_view.py"] != digest(Path(__file__).read_bytes()):
        raise ValueError("Projection or registration changed")
    assignments = []
    for task in json.loads(manifest)["tasks"]:
        if name == "support":
            assignments.extend((task["task"], slot, task["prompt"], item) for slot, item in task["support"].items())
        elif name == task["query_lane"]:
            assignments.append((task["task"], "Q1", task["prompt"], task["query"]))
    if not assignments:
        raise ValueError("Lane has no registered assignments")
    return assignments
