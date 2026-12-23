"""Verify assignments before any fetch, bounded to four tasks and exactly three Supports."""
import hashlib, json
import urllib.request
from pathlib import Path
import native

PIN = "5c1a419e5f3c8ee8113976df04e3d656b6f3d8b4be98b2cfc29bec0c4d385b05"
ROOT = native.HERE.parent
TASKS = (19, 21, 25, 26)


def plan():
    lockdata = (ROOT / "registration.lock.json").read_bytes()
    assert native.sha(lockdata) == PIN
    lock = json.loads(lockdata)

    def bounded(path):
        body = (ROOT / path).read_bytes()
        assert native.sha(body) == lock["files"][path]
        return json.loads(body)

    reg = bounded("registration.json")
    lane = bounded("assignments/support.json")
    assert {(t, s) for t in TASKS for s in ("S1", "S2", "S3")} == {
        (r["task"], r["slot"]) for r in lane["rows"]
    } and len(lane["rows"]) == 12
    for r in lane["rows"]:
        assert r["source"] == reg["tasks"][str(r["task"])]["roles"][r["slot"]]
    return reg, lane


def prompts(reg, lane):
    binding = reg["source_for_public_prompt"]
    url = (
        "https://raw.githubusercontent.com/"
        + reg["repo"]
        + "/"
        + reg["revision"]
        + "/tasks.py"
    )
    with urllib.request.urlopen(
        urllib.request.Request(
            url, headers={"User-Agent": "passive-public-source-audit"}
        ),
        timeout=25,
    ) as resp:
        raw = resp.read(300001)
    assert (
        len(raw) <= 300000
        and native.sha(raw) == binding["sha256"]
        and hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        == binding["git_blob"]
    )
    result = {}
    for r in lane["rows"]:
        t = r["task"]
        if t in result:
            continue
        desc = r["public_title"]
        args = native.referenced_prompt(raw, desc["line"])
        assert (
            args[:3] == [[t], [desc["category"]], [desc["title"]]]
            and all(isinstance(s, str) for s in args[3])
            and args[3]
        )
        result[t] = "".join(args[3])
    return result, len(raw)
