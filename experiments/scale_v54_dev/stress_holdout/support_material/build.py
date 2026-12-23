"""Read only 72 preregistered S slots, produce packets, then verify locally."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import URLError

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import public_view

PIN = "79854269a29eb8e514cd7a881ccbf89e48a40ba03d9a067afa2dbb453fc609bd"
VIEW_PIN = "b5dee207ac4ab2a23eef91f7c07f1efae0d27f4e7e54340b80bcbb741a576497"
FETCH = BASE.parents[1] / "scale_v52_dev/crm_intake/support_audit/native.py"
FETCH_PIN = hashlib.sha256(FETCH.read_bytes()).hexdigest()
SCANNER = BASE.parents[1] / "scale_v2_dev/source_expansion/project_json.py"
SLOTS = {"S1", "S2", "S3", "S4"}


def dump(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":")).encode()


def h(b):
    return hashlib.sha256(b).hexdigest()


def read(x):
    return json.loads(x.read_bytes())


def frozen(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("Previously sealed material drifted: " + path.name)
    else:
        path.parent.mkdir(exist_ok=True, parents=True)
        tmp = path.with_name("." + path.name + ".partial")
        tmp.write_bytes(data)
        tmp.replace(path)


def registration():
    rb = (BASE / "registration.lock.json").read_bytes()
    assert h(rb) == PIN
    component = (BASE / "assignments/support.json").read_bytes()
    lh = json.loads(rb)["files"]["assignments/support.json"]
    assert h(component) == lh
    assert h((BASE / "public_view.py").read_bytes()) == VIEW_PIN
    lane = json.loads(component)
    rows = lane["rows"]
    tasks = {t["task"] for t in rows}
    assert (
        len(tasks) == 18
        and len(rows) == 72
        and {(r["task"], r["slot"]) for r in rows}
        == {(t, s) for t in tasks for s in SLOTS}
    )
    assert len({r["source"]["blob"] for r in rows}) == 72 and all(
        r["source"]["task"] == r["task"]
        and r["source"]["path"].split("/")[-2] == "transcripts"
        for r in rows
    )
    spec = importlib.util.spec_from_file_location("prior_bound_download", FETCH)
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    return lane, worker.fetch, lh


def validate_packet(packet, proof):
    assert set(packet) == {"objective", "view"} and set(packet["view"]) == {
        "id",
        "runtime_date",
        "events",
    }
    view = packet["view"]
    assert view["id"] == "example" and view["runtime_date"] == proof["runtime_date"]
    assert [e[0] for e in view["events"]] == proof["event_ids"]
    ids = set()
    first = next(e[2] for e in view["events"] if e[1] == "user")
    assert packet["objective"] == first
    for eid, actor, body in view["events"]:
        if isinstance(body, str):
            assert actor in ("user", "assistant")
        elif actor == "assistant":
            assert set(body) == {"calls", "text"}
            for j, c in enumerate(body["calls"], 1):
                assert (
                    set(c) == {"id", "name", "args"}
                    and c["id"] == f"{eid}.c{j}"
                    and c["id"] not in ids
                )
                ids.add(c["id"])
        else:
            assert (
                actor == "tool"
                and set(body) == {"call_id", "result"}
                and (body["call_id"] is None or body["call_id"] in ids)
            )
    if public_view.EMAIL.search(json.dumps(packet)) or public_view.SFID.search(
        json.dumps(packet)
    ):
        raise ValueError("Direct identifier pattern remains in proposed material")


def one(job):
    src, slot, task, repo, revision, fetch = job
    initial = {
        "task": task,
        "slot": slot,
        "source_git_blob": src["blob"],
        "expected_source_bytes": src["bytes"],
        "source_model": src["model"],
        "source_provider": src["model"].split("_", 1)[0],
        "source_path": src["path"],
        "run": src["run"],
    }
    n = 0
    for n in (1, 2):
        try:
            raw = fetch(repo, revision, src)
            break
        except (URLError, TimeoutError, ConnectionError) as exc:
            if n == 2:
                return {
                    **initial,
                    "status": "missing",
                    "failure": type(exc).__name__,
                    "fetch_attempts": n,
                }
    try:
        packet, proof = public_view.project(task, slot, raw, src)
        validate_packet(packet, proof)
    except (ValueError, KeyError, TypeError, AssertionError) as exc:
        # Keep the preassigned role even when its publicly selected content cannot be admitted.
        return {
            **initial,
            "status": "missing",
            "failure": "projection_" + type(exc).__name__,
            "source_sha256": h(raw),
            "source_bytes": len(raw),
            "fetch_attempts": n,
        }
    encoded = dump(packet)
    rel = f"packets/{task}/{slot}.json"
    frozen(HERE / rel, encoded)
    return {
        **initial,
        **proof,
        "status": "ready",
        "packet": rel,
        "packet_sha256": h(encoded),
        "compact_bytes": len(encoded),
        "redacted_objective_sha256": h(packet["objective"].encode()),
        "fetch_attempts": n,
    }


def main():
    lane, fetch, lh = registration()
    start = time.monotonic_ns()
    jobs = [
        (r["source"], r["slot"], r["task"], lane["repo"], lane["revision"], fetch)
        for r in lane["rows"]
    ]
    with ThreadPoolExecutor(max_workers=5) as ex:
        rows = list(ex.map(one, jobs))
    groups = defaultdict(list)
    for r in rows:
        groups[r["task"]].append(r)
    tasks = []
    for task, group in groups.items():
        complete = [r for r in group if r["status"] == "ready"]
        tasks.append(
            {
                "task": task,
                "ready": len(complete),
                "distinct_source_models": len({r["source_model"] for r in group}),
                "original_openings": len({r["opening_user_sha256"] for r in complete}),
                "projected_openings": len(
                    {r["redacted_objective_sha256"] for r in complete}
                ),
                "reported_runtime_dates": sorted(
                    {r["runtime_date"] for r in complete if r["runtime_date"]}
                ),
                "largest_packet_bytes": max(
                    (r["compact_bytes"] for r in complete), default=None
                ),
            }
        )
    manifest = {
        "registration_sha256": PIN,
        "support_assignment_sha256": lh,
        "public_view_sha256": VIEW_PIN,
        "roles": "S1..S4",
        "public_repo": lane["repo"],
        "revision": lane["revision"],
        "rows": rows,
        "tasks": tasks,
        "ready": sum(r["status"] == "ready" for r in rows),
        "planned": len(rows),
        "source_bytes_unique": sum(r.get("source_bytes", 0) for r in rows),
        "projected_bytes": sum(r.get("compact_bytes", 0) for r in rows),
        "prohibited_access": {
            "query_records": 0,
            "before_after": 0,
            "grade": 0,
            "hidden_fault_configuration": 0,
            "private_reasoning": 0,
            "model_calls": 0,
        },
    }
    frozen(HERE / "manifest.json", dump(manifest))
    cost = {
        "source_archives": manifest["ready"],
        "successful_source_bytes": manifest["source_bytes_unique"],
        "model_view_bytes": manifest["projected_bytes"],
        "elapsed_ns": time.monotonic_ns() - start,
        "fetch_attempts": sum(r["fetch_attempts"] for r in rows),
        "model_calls": 0,
    }
    if not (HERE / "costs.json").exists():
        frozen(HERE / "costs.json", dump(cost))
    else:
        assert all(
            read(HERE / "costs.json")[k] == v
            for k, v in cost.items()
            if k != "elapsed_ns"
        )
    print(
        "ready",
        manifest["ready"],
        "source",
        manifest["source_bytes_unique"],
        "view",
        manifest["projected_bytes"],
        "events",
        sum(r.get("event_count", 0) for r in rows),
        "calls",
        sum(r.get("calls", 0) for r in rows),
        "receipts",
        sum(r.get("paired_receipts", 0) for r in rows),
    )


if __name__ == "__main__":
    main()
