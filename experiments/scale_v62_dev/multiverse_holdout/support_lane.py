"""Acquire only enrolled Support and replay the preregistered v61 coverage tradeoff."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from time import process_time_ns
from urllib.error import HTTPError, URLError

from shared_v62 import HERE, LOCK, bindings, digest, fetch, project_role, read, registry, seal


SLOTS = ("S1", "S2", "S3", "S4")
EXP = HERE.parents[1]
V60 = EXP / "scale_v60_dev" / "multiverse_admission"
V61 = EXP / "scale_v61_dev" / "coverage_tradeoff"


def load_python(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(V60))
BASE = load_python("v62_frozen_coverage", V60 / "support_lane.py")
TRADEOFF = load_python("v62_frozen_tradeoff", V61 / "audit.py")
TRADEOFF.base = BASE


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def design(root_hash):
    return {"registration_sha256": root_hash, "support_lane_sha256": digest(Path(__file__)),
            "prior_strong_coverage_sha256": digest(V60 / "support_lane.py"),
            "prior_tradeoff_sha256": digest(V61 / "audit.py"),
            "criteria": "Candidate must preserve all complete read operation/receipt classes, all observed non-read operation/receipt classes and all baseline later user evidence; it adds one or more object-bound contrast classes without losing baseline evidence. Choose most added classes, fewest lost coverage classes, lexical pair."}


def choose(task, tracks):
    original = BASE.choose(task, tracks)
    result = TRADEOFF.readiness(task, tracks, original)
    assert result["unchanged_baseline"] == original["coverage"]
    eligible = [r for r in result["alternatives"] if r["alternative_preserving_complete_read_features"]]
    ranked = sorted(eligible, key=lambda r: (-len(r["added_evidence_classes"]), len(r["coverage_lost"]), r["pair"]))
    picked = ranked[0] if ranked else None
    return {"task": task, "status": "ready", "random": original["random"], "coverage": original["coverage"],
            "candidate": picked["pair"] if picked else original["coverage"],
            "changed_pair": picked is not None,
            "added_evidence_classes": picked["added_evidence_classes"] if picked else [],
            "selected_witnesses": picked["evidence"] if picked else {},
            "matched_call_receipts": original["matched_call_receipts"],
            "local_object_bound_observation_counts": result["local_object_bound_observation_counts"],
            "baseline_evidence_classes": result["baseline_evidence_classes"],
            "all_pairs": result["alternatives"]}


def directory_cache(root_hash):
    path = Path(tempfile.gettempdir()) / ("autorubric-v62-support-" + root_hash[:20])
    path.mkdir(exist_ok=True, mode=0o700)
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise ValueError("Support restart cache must be private to the current user")
    return path


def role_row(task, slot, source, cache, freeze_sha):
    assert re.fullmatch(r"[A-Za-z0-9_-]+", task) and slot in SLOTS
    identity = {"task": task, "slot": slot, "source_git_blob": source["source_git_blob"],
                "source_bytes": source["source_bytes"], "provider": source["provider"], "model": source["model"]}
    cache_file = cache / f"{task}-{slot}.json"
    if cache_file.is_file():
        stored = read(cache_file)
        assert stored["design_sha256"] == freeze_sha and all(stored["row"][k] == v for k, v in identity.items())
        assert stored["row"]["status"] in ("ready", "out_of_scope")
        return stored
    failure = None
    for attempt in range(1, 4):
        try:
            record = fetch(task, source)
        except (HTTPError, URLError, TimeoutError, ConnectionError) as error:
            failure = type(error).__name__
            if isinstance(error, HTTPError) and error.code not in (429, 500, 502, 503, 504):
                break
        else:
            assert record["git_blob"] == source["source_git_blob"] and record["source_bytes"] == source["source_bytes"]
            status = record.get("scope_status", record.get("status", "ready"))
            assert status in ("ready", "out_of_scope")
            view = project_role(record, "support") if status == "ready" else None
            n = len(canonical(view)) if view is not None else None
            assert n is None or n <= 60000
            row = {**identity, "source_sha256": record["source_sha256"], "status": status,
                   "fetch_attempts": attempt, "projected_bytes": n,
                   **(bindings(record) if status == "ready" else {})}
            stored = {"design_sha256": freeze_sha, "row": row, "view": view}
            seal(cache_file, stored)
            return stored
    return {"design_sha256": freeze_sha, "row": {**identity, "status": "source_unavailable",
            "fetch_attempts": attempt, "transport_failure_class": failure}, "view": None}


def work(roles, root_hash):
    directory = HERE / "support"
    freeze = directory / "design.lock.json"
    seal(freeze, design(root_hash))
    freeze_sha = digest(freeze)
    cache = directory_cache(root_hash)
    entries = [(r["task"], slot, r["roles"][slot]) for r in roles for slot in SLOTS]
    started = process_time_ns()
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda x: role_row(*x, cache, freeze_sha), entries))
    rows, tracks = [], {r["task"]: {} for r in roles}
    for item in outcomes:
        row = {**item["row"]}
        task, slot = row["task"], row["slot"]
        if row["status"] == "ready":
            path = Path("packets", task, slot + ".json")
            view = item["view"]
            seal(directory / path, view)
            tracks[task][slot] = view
            row.update(packet=str(path), packet_sha256=digest(directory / path))
        rows.append(row)
    selections = [choose(task, track) if set(track) == set(SLOTS) else
                  {"task": task, "status": "incomplete_support", "ready_slots": sorted(track)}
                  for task, track in tracks.items()]
    seal(directory / "manifest.json", {"registration_sha256": root_hash, "rows": rows})
    seal(directory / "selection.json", {"registration_sha256": root_hash, "rows": selections})
    costs = directory / "processing_cost.json"
    if not costs.exists():
        seal(costs, {"registered_objects": len(entries), "ready_objects": sum(len(t) for t in tracks.values()),
                     "successful_source_bytes": sum(r["source_bytes"] for r in rows if "source_sha256" in r),
                     "source_attempts": sum(r["fetch_attempts"] for r in rows),
                     "support_processing_cpu_ns_for_resume_pass": process_time_ns() - started})
    files = [row["packet"] for row in rows if row["status"] == "ready"]
    files += ["design.lock.json", "manifest.json", "selection.json", "processing_cost.json"]
    seal(directory / "delivery.lock.json", {"registration_sha256": root_hash,
         "files": {f: digest(directory / f) for f in files}})


def verify(roles, root_hash):
    directory = HERE / "support"
    assert read(directory / "design.lock.json") == design(root_hash)
    lock = read(directory / "delivery.lock.json")
    assert lock["registration_sha256"] == root_hash
    for name, expected in lock["files"].items():
        path = (directory / name).resolve()
        assert path.is_relative_to(directory) and digest(path) == expected
    manifest, selection = (read(directory / n) for n in ("manifest.json", "selection.json"))
    assert manifest["registration_sha256"] == selection["registration_sha256"] == root_hash
    role_map = {(r["task"], slot): r["roles"][slot] for r in roles for slot in SLOTS}
    tracks = {r["task"]: {} for r in roles}
    assert len(role_map) == len(manifest["rows"])
    for row in manifest["rows"]:
        task, slot = row["task"], row["slot"]
        role = role_map.pop((task, slot))
        assert all(row[k] == role[k] for k in ("source_git_blob", "source_bytes", "provider", "model"))
        assert row["status"] in ("ready", "source_unavailable", "out_of_scope")
        if row["status"] == "ready":
            assert lock["files"][row["packet"]] == row["packet_sha256"]
            view = read(directory / row["packet"])
            assert len(canonical(view)) == row["projected_bytes"] <= 60000
            tracks[task][slot] = view
    assert not role_map
    replay = [choose(task, track) if set(track) == set(SLOTS) else
              {"task": task, "status": "incomplete_support", "ready_slots": sorted(track)}
              for task, track in tracks.items()]
    assert replay == selection["rows"]
    print({"tasks": len(roles), "registered_histories": len(manifest["rows"]),
           "ready_histories": sum(len(t) for t in tracks.values()),
           "reviewed_pairs": sum(len(r.get("all_pairs", [])) for r in replay),
           "changed_pairs": sum(bool(r.get("changed_pair")) for r in replay)}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--registration-sha256", required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    assert digest(LOCK) == args.registration_sha256
    roles = registry()
    if not args.verify:
        work(roles, args.registration_sha256)
    verify(roles, args.registration_sha256)
