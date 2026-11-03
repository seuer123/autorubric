#!/usr/bin/env python3
"""Offline map/report boundary audit; no API, env loading or database writes.

Snapshots are supplementary records created at their actual capture time, not
retroactive preregistration. Primary freeze hashes use digest(JSON string of
file text); this audit additionally records explicitly labelled raw SHA-256.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

REFERENCE_CODE = ("scripts/strong_reference.py", "lab/silver_metrics.py")
TERMINAL_GROUPS = {"complete", "attempted_with_failures", "failed_generation", "blocked_preprocessing"}
TERMINAL_STAGES = {"complete", "failed", "interrupted_unresolved", "reused_existing"}


class AuditError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def primary_digest(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True).encode())


def _relative(root, path):
    path = Path(path)
    path = path if path.is_absolute() else root / path
    try:
        relative = path.resolve().relative_to(root)
    except ValueError:
        raise AuditError("Audit inputs must stay within the project.") from None
    if any(part.startswith(".env") for part in relative.parts):
        raise AuditError("Environment files are not audit inputs.")
    return str(relative)


def _read(root, relative):
    try:
        raw = (root / relative).read_bytes()
        value = json.loads(raw)
    except (OSError, ValueError):
        raise AuditError("An audit input is missing or invalid JSON.") from None
    return {"raw_sha256": sha(raw), "payload": value}


def _git_blob(root, commit, path):
    result = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, capture_output=True, check=False)
    if result.returncode:
        raise AuditError("Reference baseline Git blob could not be read.")
    return result.stdout


def _terminal(manifest, freeze):
    plan = manifest.get("plan", {})
    ids = freeze["test_task_ids"]
    if manifest.get("status") not in {"attempted", "complete"}:
        raise AuditError("Main pipeline is not terminal; no candidate snapshot may be created.")
    if (plan.get("freeze_digest") != freeze["freeze_digest"] or sorted(plan.get("task_ids", [])) != sorted(ids)
            or plan.get("methods") != freeze["methods"] or plan.get("query_ids") != freeze["query_ids"]
            or set(manifest.get("tasks", {})) != set(ids)):
        raise AuditError("Master manifest differs from the complete frozen task/method/query scope.")
    if any(value.get("error") for value in manifest.get("shard_results", {}).values()):
        raise AuditError("Unresolved shard-level error blocks candidate capture.")
    bindings, slots = [], 0
    for tid in ids:
        task = manifest["tasks"][tid]
        if task.get("preprocessing", {}).get("status") not in TERMINAL_STAGES:
            raise AuditError("A preprocessing stage is nonterminal.")
        if set(task.get("methods", {})) != set(freeze["methods"]):
            raise AuditError("A method slot is missing or extra.")
        for method in freeze["methods"]:
            group = task["methods"][method]
            evaluations = group.get("evaluations", {})
            if group.get("status") not in TERMINAL_GROUPS or set(evaluations) != set(freeze["query_ids"][tid]):
                raise AuditError("A method is nonterminal or its fixed evaluation slots changed.")
            if group["status"] in {"complete", "attempted_with_failures"}:
                if group.get("generation", {}).get("status") not in TERMINAL_STAGES or not group.get("rubric_id"):
                    raise AuditError("A finished method lacks a terminal generation or rubric.")
                if any(value.get("status") not in TERMINAL_STAGES for value in evaluations.values()):
                    raise AuditError("A scheduled evaluation has not finished its attempt.")
            elif group["status"] == "failed_generation" and group.get("generation", {}).get("status") not in {"failed", "interrupted_unresolved"}:
                raise AuditError("A failed generation lacks its terminal failure record.")
            elif group["status"] == "blocked_preprocessing" and task["preprocessing"]["status"] not in {"failed", "interrupted_unresolved"}:
                raise AuditError("A blocked method lacks its failed preprocessing record.")
            runs = group.get("runs", {})
            if not isinstance(runs, dict) or not set(runs) <= set(evaluations):
                raise AuditError("Run bindings are outside the frozen query scope.")
            if group["status"] == "complete" and set(runs) != set(evaluations):
                raise AuditError("A complete group is missing run bindings.")
            slots += len(evaluations)
            bindings.append({"task_id": tid, "method": method, "experiment_id": plan["experiment_id"],
                             "rubric_id": group.get("rubric_id"), "runs": runs})
    return bindings, slots


def collect(root, inputs):
    root = Path(root).resolve()
    files = {path: _read(root, path) for path in [inputs["freeze"], inputs["reference_plan"], *inputs["manifests"]]}
    freeze = files[inputs["freeze"]]["payload"]
    if freeze.get("freeze_digest") != primary_digest({key: value for key, value in freeze.items() if key != "freeze_digest"}):
        raise AuditError("Primary freeze digest is invalid.")
    plan = files[inputs["reference_plan"]]["payload"]
    if plan.get("plan_digest") != primary_digest({key: value for key, value in plan.items() if key != "plan_digest"}):
        raise AuditError("Reference plan digest is invalid.")
    if plan.get("main_freeze_digest") != freeze["freeze_digest"]:
        raise AuditError("Reference plan points to another primary freeze.")
    bindings, slot_count = [], 0
    for path in inputs["manifests"]:
        manifest = files[path]["payload"]
        current, count = _terminal(manifest, freeze)
        bindings.extend(current); slot_count += count
        for tid, entry in manifest.get("shards", {}).items():
            child_path = _relative(root, entry["child_manifest"])
            child = _read(root, child_path)
            if child["payload"].get("status") not in {"attempted", "complete"} or child["payload"].get("plan") != entry["plan"]:
                raise AuditError("A registered child manifest is nonterminal or changed.")
            files[child_path] = child
    code, primary_code = {}, {}
    for path, expected in freeze["code_files"].items():
        relative = _relative(root, path)
        raw = (root / relative).read_bytes()
        actual = primary_digest(raw.decode())
        if actual != expected:
            raise AuditError("Primary frozen code changed: " + relative)
        primary_code[relative] = {"raw_sha256": sha(raw), "primary_json_text_digest": actual}
    for path in REFERENCE_CODE:
        raw = (root / path).read_bytes()
        baseline = _git_blob(root, inputs["baseline_commit"], path)
        if raw != baseline:
            raise AuditError("Reference code differs from its committed baseline: " + path)
        code[path] = {"raw_sha256": sha(raw), "baseline_raw_sha256": sha(baseline), "content_utf8": raw.decode()}
    objects = {}
    db = root / "var/lab.sqlite3"
    connection = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON"); connection.execute("BEGIN")
    try:
        for binding in bindings:
            wanted = []
            if binding["rubric_id"]:
                wanted.append(("rubric", binding["rubric_id"], None))
            wanted.extend(("run", rid, qid) for qid, rid in binding["runs"].items())
            for kind, oid, qid in wanted:
                row = connection.execute("SELECT task_id,payload FROM objects WHERE kind=? AND id=?", (kind, oid)).fetchone()
                if not row:
                    raise AuditError("A manifest-bound rubric/run object is missing.")
                payload = json.loads(row[1])
                if (row[0] != binding["task_id"] or payload.get("task_id") != binding["task_id"]
                        or payload.get("id") != oid or payload.get("experiment_id") != binding["experiment_id"]):
                    raise AuditError("A rubric/run object has inconsistent identity or experiment binding.")
                if kind == "run" and (payload.get("trajectory_id") != qid or payload.get("rubric_id") != binding["rubric_id"]):
                    raise AuditError("A run is bound to a different query or rubric.")
                objects[kind + ":" + oid] = {"kind": kind, "id": oid, "task_id": row[0],
                    "stored_json_sha256": sha(row[1].encode()), "payload": payload}
        connection.rollback()
    finally:
        connection.close()
    # Detect a file mutation during collection without pretending FS + SQLite
    # are an atomic cross-resource transaction.
    for path, item in files.items():
        if sha((root / path).read_bytes()) != item["raw_sha256"]:
            raise AuditError("An audit input changed during capture.")
    return {"files": files, "objects": objects, "reference_code": code, "primary_code": primary_code,
            "bindings": bindings, "fixed_query_slots": slot_count}


def _write_new(root, kind, record):
    raw = canonical(record)
    folder = Path(root) / "experiments/reference_audits"
    folder.mkdir(parents=True, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + kind + "-" + sha(raw)[:16]
    for number in range(10000):
        path = folder / (name + (f"-{number}" if number else "") + ".json")
        try:
            with path.open("xb") as output:
                output.write(raw + b"\n")
            return path
        except FileExistsError:
            continue
    raise AuditError("Could not allocate a new audit filename.")


def snapshot(root, manifests, freeze, reference_plan, *, baseline_commit="17816fe"):
    root = Path(root).resolve()
    inputs = {"manifests": [_relative(root, path) for path in manifests], "freeze": _relative(root, freeze),
              "reference_plan": _relative(root, reference_plan), "baseline_commit": baseline_commit}
    if not inputs["manifests"] or len(set(inputs["manifests"])) != len(inputs["manifests"]):
        raise AuditError("Distinct complete master manifests are required.")
    captured = collect(root, inputs)
    record = {"schema_version": 1, "kind": "reference_boundary_snapshot", "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "timing_note": "Supplementary capture at this timestamp, after main terminal attempts and before mapping when run as documented; not before the first reference calls and not retroactive preregistration.",
        "inputs": inputs, "captured": captured,
        "summary": {"fixed_query_slots": captured["fixed_query_slots"], "full_object_count": len(captured["objects"]),
                    "reference_code_matches_baseline": True, "main_terminal_verified": True},
        "hash_conventions": {"raw_sha256": "SHA-256 of original bytes", "primary_json_text_digest": "SHA-256 of json.dumps(file_text, ensure_ascii=False, sort_keys=True).encode()"}}
    record["snapshot_digest"] = sha(canonical(record))
    path = _write_new(root, "snapshot", record)
    return {"path": str(path), "snapshot_digest": record["snapshot_digest"], **record["summary"]}


def verify(root, snapshot_path):
    root = Path(root).resolve()
    relative = _relative(root, snapshot_path)
    saved = _read(root, relative)
    previous = saved["payload"]
    if previous.get("kind") != "reference_boundary_snapshot" or previous.get("snapshot_digest") != sha(canonical({k: v for k, v in previous.items() if k != "snapshot_digest"})):
        raise AuditError("Snapshot itself failed its content digest.")
    changed, error = [], None
    try:
        current = collect(root, previous["inputs"])
        for category in ("files", "objects", "reference_code", "primary_code"):
            old, new = previous["captured"][category], current[category]
            changed.extend(category + ":" + key for key in sorted(set(old) | set(new)) if old.get(key) != new.get(key))
        if previous["captured"]["bindings"] != current["bindings"]:
            changed.append("bindings")
    except (AuditError, OSError, sqlite3.Error, ValueError) as exc:
        error = str(exc) if isinstance(exc, AuditError) else "Current audit inputs could not be read."
    report = {"schema_version": 1, "kind": "reference_boundary_verification", "created_at_utc": datetime.now(timezone.utc).isoformat(),
              "snapshot_file": relative, "snapshot_file_sha256": saved["raw_sha256"],
              "snapshot_digest": previous["snapshot_digest"], "verified": not changed and error is None,
              "changed": changed, "error": error,
              "scope": "Complete bound rubric/run payloads, manifests, primary freeze, reference plan and code; no correctness or human-ground-truth claim."}
    path = _write_new(root, "verification", report)
    return {"path": str(path), **report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("snapshot", "verify"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--manifest", action="append", default=[])
    parser.add_argument("--freeze-file")
    parser.add_argument("--reference-plan")
    parser.add_argument("--baseline-commit", default="17816fe")
    parser.add_argument("--snapshot-file")
    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            if not args.freeze_file or not args.reference_plan:
                raise AuditError("snapshot requires --freeze-file and --reference-plan.")
            result = snapshot(args.root, args.manifest, args.freeze_file, args.reference_plan, baseline_commit=args.baseline_commit)
        else:
            if not args.snapshot_file:
                raise AuditError("verify requires --snapshot-file.")
            result = verify(args.root, args.snapshot_file)
    except (AuditError, OSError, sqlite3.Error, ValueError) as exc:
        print(str(exc) if isinstance(exc, AuditError) else "Audit inputs could not be processed.", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("verified", True) else 2


if __name__ == "__main__":
    raise SystemExit(main())
