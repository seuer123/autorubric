"""Role-locked source access for the prospective MultiVerse expansion."""

from gzip import GzipFile
from hashlib import sha1
from io import BytesIO
from pathlib import Path
import sys
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ROOT = EXP.parent
V60 = EXP / "scale_v60_dev" / "multiverse_admission"
V61 = EXP / "scale_v61_dev" / "coverage_tradeoff"
LOCK = HERE / "registration.lock.json"
sys.path.insert(0, str(V60))
from shared import bindings, canonical, digest, events_of, json_get, project_role, read, seal, sha, wire_bytes


PROTOCOL = read(HERE / "protocol.json")


def registry():
    for name, expected in read(LOCK)["files"].items():
        path = (ROOT / name).resolve()
        assert path.is_relative_to(ROOT) and digest(path) == expected, name
    return read(HERE / "registration.json")["rows"]


def fetch(task, source):
    row = next(r for r in registry() if r["task"] == task)
    assert source in row["roles"].values(), "Source outside registered task roles"
    with urlopen(Request(source["url"], headers={"Accept-Encoding": "identity"}), timeout=35) as response:
        packed = response.read(source["source_bytes"] + 1)
    assert len(packed) == source["source_bytes"]
    header = f"blob {len(packed)}\0".encode("ascii")
    assert sha1(header + packed).hexdigest() == source["source_git_blob"]
    with GzipFile(fileobj=BytesIO(packed)) as stream:
        raw = stream.read(12_000_001)
        assert len(raw) <= 12_000_000
    import json
    export = json.loads(raw)
    assert (export["release"], export["harness"], export["schemaVersion"]) == ("v1.1.0", "bare", 1)
    assert (export["taskId"], export["modelId"], export["setting"]) == (row["task_id"], source["model"], row["setting"])
    events, final_event = events_of(export)
    return {"events": events, "git_blob": source["source_git_blob"], "source_bytes": len(packed),
            "source_sha256": sha(packed), "termination": export["termination"], "final_response_pos": final_event}
