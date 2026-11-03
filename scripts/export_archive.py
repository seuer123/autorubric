#!/usr/bin/env python3
"""Export an offline research archive without modifying or restoring SQLite.

Run only after experiment workers stop: python3 scripts/export_archive.py
Reads data/*.json, var/lab.sqlite3, experiment manifest/freeze JSON files only.
Never imports Lab/ModelClient, loads .env, calls an API or resets a cost ledger.
Published benchmark names/contact/payment details may be present as synthetic
source data; their original source provenance is retained, not anonymized anew.
Model-generated reference calls use reference:<public task id> and are exported
separately as silver_reference_objects, never as human truth or task inputs.
Files under var/model_reference are not included: back up that folder separately
after reviewing its manifests/labels/mappings; do not relabel them as human data.
"""

from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import sys


OBJECT_KINDS = {"annotation", "selection", "rubric", "run", "request", "response",
                "completion", "schema_failure", "selection_failure"}
TASK_FIELDS = {"id", "title", "domain", "split", "goal", "policy", "tools",
               "requirements", "provenance"}
TRAJECTORY_FIELDS = {"id", "model", "role", "features", "provenance"}
STEP_FIELDS = {"id", "role", "content", "tool_name", "arguments", "result"}
CREDENTIAL_FIELDS = {
    "apikey", "openaiapikey", "rubricapikey", "authorization", "proxyauthorization",
    "headers", "httpheaders", "requestheaders", "responseheaders", "credential",
    "credentials", "password", "passwd", "secret", "secretkey", "apisecret", "apitoken", "clientsecret", "accesstoken",
    "refreshtoken", "idtoken", "bearertoken", "privatekey", "sessiontoken",
    "awsaccesskeyid", "awssecretaccesskey",
}
HIDDEN_FIELDS = {"expected_actions", "user_goal", "gt_data_hash", "gold_labels",
                 "reference_labels", "hidden_source_fields", "hidden_task", "reward_info"}
FINANCIAL_FIELDS = {
    "model", "request_hash", "estimated_input_tokens", "max_output_tokens", "input_rate",
    "output_rate", "created_at", "repeat_id", "cached", "input_tokens", "output_tokens",
    "latency_seconds", "usage_reported", "billing_basis", "error_type", "usage",
    "cached_from", "original_amount_usd",
}
TOKEN_PATTERN = re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]+")
HEADER_PATTERN = re.compile(
    r"(?i)\b(?:authorization|api[_-]?key|api[_-]?token|access[_-]?token|client[_-]?secret|"
    r"secret[_-]?key|password|credentials?)\s*[\"']?\s*[:=]")


class ArchiveError(ValueError):
    """Messages are fixed diagnostics and never include rejected input values."""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _walk(value, depth=0):
    if depth > 80:
        raise ArchiveError("Input nesting exceeds the archive safety limit.")
    yield value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _walk(key, depth + 1)
            yield from _walk(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child, depth + 1)
    elif isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            decoded = json.loads(value)
        except (ValueError, RecursionError):
            return
        yield from _walk(decoded, depth + 1)


def assert_safe(value, *, hidden=False):
    """Inspect embedded JSON strings too; refuse rather than redact raw I/O."""
    for node in _walk(value):
        if isinstance(node, str) and (TOKEN_PATTERN.search(node) or HEADER_PATTERN.search(node)):
            raise ArchiveError("Credential-like content detected; archive refused.")
        if isinstance(node, dict):
            normalized = {re.sub(r"[^a-z0-9]", "", key.lower()) for key in node if isinstance(key, str)}
            if normalized & CREDENTIAL_FIELDS:
                raise ArchiveError("Credential or transport-header field detected; archive refused.")
            if hidden and HIDDEN_FIELDS.intersection(node):
                raise ArchiveError("Hidden reference metadata detected; archive refused.")


def _fixture(value):
    return any(isinstance(node, dict) and
               (node.get("kind") == "fixture" or node.get("mode") == "fixture" or node.get("simulated") is True)
               for node in _walk(value))


def _safe_path(root, path):
    # Never follow data/*.json or manifest symlinks into .env, audit or elsewhere.
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != root.parent):
        raise ArchiveError("Symlink input/output is not allowed for an archive.")
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        raise ArchiveError("Archive input/output must stay inside the project.") from None


def _read_json(root, path):
    _safe_path(root, path)
    try:
        before = path.stat()
        raw = path.read_bytes()
        after = path.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
            raise ArchiveError("An input file changed while being read; retry after workers stop.")
        value = json.loads(raw)
    except (OSError, ValueError) as exc:
        if isinstance(exc, ArchiveError):
            raise
        raise ArchiveError("An archive input could not be read as JSON.") from None
    return value, {"path": str(path.relative_to(root)), "sha256": sha256(raw), "bytes": len(raw)}


def _visible_task(task):
    visible = {key: deepcopy(value) for key, value in task.items() if key in TASK_FIELDS}
    visible["trajectories"] = []
    for trajectory in task.get("trajectories", []):
        item = {key: deepcopy(value) for key, value in trajectory.items() if key in TRAJECTORY_FIELDS}
        item["steps"] = [{key: deepcopy(value) for key, value in step.items() if key in STEP_FIELDS}
                         for step in trajectory.get("steps", [])]
        visible["trajectories"].append(item)
    return visible


def _read_public_tasks(root):
    datasets, public_ids, skipped = [], set(), 0
    for path in sorted((root / "data").glob("*.json")):
        data, file_meta = _read_json(root, path)
        if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
            raise ArchiveError("Top-level dataset is not a standard task dataset.")
        selected = []
        for task in data["tasks"]:
            if not isinstance(task, dict):
                raise ArchiveError("Malformed task in public dataset.")
            provenance = task.get("provenance", data.get("provenance", {}))
            if not isinstance(provenance, dict):
                raise ArchiveError("Malformed task provenance.")
            if provenance.get("kind") != "public" or _fixture(task):
                skipped += 1
                continue
            assert_safe(task)
            tid = task.get("id")
            if not isinstance(tid, str) or not tid or tid in public_ids:
                raise ArchiveError("Duplicate or invalid public task ID.")
            visible = _visible_task(task)
            visible.setdefault("provenance", deepcopy(provenance))
            assert_safe(visible, hidden=True)
            public_ids.add(tid)
            selected.append(visible)
        if selected:
            provenance = data.get("provenance", {})
            assert_safe(provenance, hidden=True)
            datasets.append({"file": file_meta, "schema_version": data.get("schema_version"),
                             "provenance": provenance, "tasks": selected})
    if not public_ids:
        raise ArchiveError("No eligible public tasks found in data/*.json.")
    return datasets, public_ids, skipped


def _read_database(root, public_ids):
    path = root / "var/lab.sqlite3"
    _safe_path(root, path)
    if not path.is_file():
        raise ArchiveError("Existing experiment database is required; no database will be created.")
    objects, ledger, skipped = [], [], 0
    try:
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        object_rows = connection.execute("SELECT kind,id,task_id,payload FROM objects ORDER BY kind,id").fetchall()
        call_rows = connection.execute("SELECT id,phase,task_id,request_hash,amount,status,payload FROM calls ORDER BY id").fetchall()
        for kind, oid, tid, stored in object_rows:
            silver = tid.startswith("reference:") and tid[len("reference:"):] in public_ids
            if kind not in OBJECT_KINDS or (tid not in public_ids and not (silver and kind in {"request", "response", "completion"})):
                skipped += 1
                continue
            payload = json.loads(stored)
            if _fixture(payload):
                skipped += 1
                continue
            if not isinstance(payload, dict):
                raise ArchiveError("Research object payload must be an object.")
            if payload.get("id", oid) != oid or payload.get("task_id", tid) != tid:
                raise ArchiveError("Research object identity disagrees with its database row.")
            assert_safe(payload, hidden=not silver)
            objects.append({"kind": kind, "id": oid, "task_id": tid, "payload": payload,
                            "research_scope": "silver_reference" if silver else "main_pipeline",
                            "stored_payload_sha256": sha256(stored.encode("utf-8"))})
        for cid, phase, tid, request_hash, amount, status, stored in call_rows:
            if not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 0:
                raise ArchiveError("Invalid amount in the original ledger; export refused.")
            payload = json.loads(stored)
            assert_safe(payload)
            if not isinstance(payload, dict):
                raise ArchiveError("Ledger payload must be an object.")
            # All charges remain, including smoke calls and unresolved reserves.
            # Nonpublic tasks contribute financial metadata only, never traces.
            silver = tid.startswith("reference:") and tid[len("reference:"):] in public_ids
            retained = payload if tid in public_ids or silver else {k: v for k, v in payload.items() if k in FINANCIAL_FIELDS}
            assert_safe(retained, hidden=True)
            ledger.append({"id": cid, "phase": phase, "task_id": tid, "request_hash": request_hash,
                           "amount_usd": amount, "status": status, "payload": retained,
                           "payload_scope": "public_task_original" if tid in public_ids else ("silver_reference_original" if silver else "financial_fields_only")})
        connection.rollback()
    except (sqlite3.Error, json.JSONDecodeError):
        raise ArchiveError("Read-only database snapshot could not be decoded.") from None
    finally:
        if "connection" in locals():
            connection.close()
    return objects, ledger, skipped


def _manifest_scope(value):
    plan = value.get("plan", value)
    if not isinstance(plan, dict):
        raise ArchiveError("Malformed experiment plan.")
    ids = []
    for key in ("task_ids", "dev_task_ids", "test_task_ids"):
        selected = plan.get(key, [])
        if not isinstance(selected, list) or any(not isinstance(tid, str) for tid in selected):
            raise ArchiveError("Malformed task scope in experiment metadata.")
        ids.extend(selected)
    if isinstance(value.get("tasks"), dict):
        ids.extend(value["tasks"])
    return set(ids)


def _read_manifests(root, public_ids):
    base = root / "experiments"
    paths = set(base.glob("*/manifest.json")) | set(base.glob("*manifest*.json")) | set(base.glob("*freeze*.json"))
    manifests, skipped = [], 0
    for path in sorted(paths):
        if "archives" in path.relative_to(base).parts:
            continue
        value, file_meta = _read_json(root, path)
        if not isinstance(value, dict):
            raise ArchiveError("Experiment metadata must be an object.")
        scope = _manifest_scope(value)
        if not scope or not scope <= public_ids or _fixture(value):
            skipped += 1
            continue
        assert_safe(value, hidden=True)
        manifests.append({"file": file_meta, "payload": value})
    return manifests, skipped


def build_snapshot(root, *, created_at=None):
    """Build in memory only; no filesystem write and no database initialization."""
    root = Path(root).resolve()
    created_at = created_at or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        raise ArchiveError("Archive timestamp must include a timezone.")
    source, public_ids, skipped_tasks = _read_public_tasks(root)
    objects, ledger, skipped_objects = _read_database(root, public_ids)
    manifests, skipped_manifests = _read_manifests(root, public_ids)
    # Data/manifests are not in the SQLite transaction: detect concurrent edits.
    for item in source + manifests:
        meta = item["file"]
        _, current = _read_json(root, root / meta["path"])
        if current["sha256"] != meta["sha256"]:
            raise ArchiveError("Inputs changed across the snapshot; retry after workers stop.")
    counts = dict(Counter(row["kind"] for row in objects))
    snapshot = {
        "archive_schema_version": 1, "created_at_utc": created_at.astimezone(timezone.utc).isoformat(),
        "purpose": "Research audit/export only; no database restore or ledger-reset function.",
        "source_inputs": {"visible_public_datasets": source,
            "stage": "published-source-derived visible import, not the untouched upstream repository",
            "privacy_note": "Public benchmark synthetic names, contact and payment data remain attributable to original source provenance."},
        "processed_research": {"objects": [row for row in objects if row["research_scope"] == "main_pipeline" and row["kind"] not in {"request", "response"}],
                               "experiment_manifests": manifests,
                               "stage": "model/algorithm outputs and execution plans; not independent human truth"},
        "provider_io": {"requests": [row for row in objects if row["research_scope"] == "main_pipeline" and row["kind"] == "request"],
                        "responses": [row for row in objects if row["research_scope"] == "main_pipeline" and row["kind"] == "response"],
                        "stage": "original request/response JSON as persisted by application, including provider usage; not raw HTTP bytes or headers"},
        "silver_reference_objects": [row for row in objects if row["research_scope"] == "silver_reference"],
        "silver_reference_metadata": {"kind": "model_generated_silver_not_human", "task_id_prefix": "reference:",
                                      "excluded_from_task_inputs": True, "separate_files_path": "var/model_reference",
                                      "separate_files_included": False,
                                      "note": "Back up model-reference manifests, labels and mappings separately after review; never describe them as independent human truth."},
        "cost_ledger": {"rows": ledger, "total_amount_usd": math.fsum(row["amount_usd"] for row in ledger),
                        "status_counts": dict(Counter(row["status"] for row in ledger)),
                        "scope": "All ledger rows; nonpublic task payloads restricted to financial fields. Reserved/failed charges retained, not reset or assumed free.",
                        "billing_status": "application ledger estimates, not provider invoices"},
        "snapshot_audit": {"database_read_mode": "SQLite mode=ro; query_only=ON; one read transaction",
                           "cross_resource_atomicity": False,
                           "note": "Stop experiment workers before export; file hashes are rechecked but SQLite and filesystem are not one atomic transaction.",
                           "public_task_count": len(public_ids), "object_counts": counts,
                           "skipped_nonpublic_or_fixture_tasks": skipped_tasks,
                           "skipped_objects_outside_public_research_scope": skipped_objects,
                           "skipped_manifests_outside_public_scope": skipped_manifests,
                           "hidden_audit_and_env_files_read": False,
                           "automatic_restore_supported": False},
    }
    assert_safe(snapshot)
    assert_safe({key: value for key, value in snapshot.items() if key != "silver_reference_objects"}, hidden=True)
    return snapshot


def export_archive(root, *, created_at=None):
    root = Path(root).resolve()
    snapshot = build_snapshot(root, created_at=created_at)
    raw = canonical(snapshot)
    raw_hash = sha256(raw)
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    date = datetime.fromisoformat(snapshot["created_at_utc"]).strftime("%Y%m%dT%H%M%S%fZ")
    destination = root / "experiments/archives"
    _safe_path(root, destination)
    destination.mkdir(parents=True, exist_ok=True)
    base = f"research-{date}-{raw_hash[:16]}"
    for index in range(10000):
        stem = base + (f"-{index:03d}" if index else "")
        archive = destination / (stem + ".json.gz")
        manifest = destination / (stem + ".manifest.json")
        summary = {"archive_schema_version": 1, "created_at_utc": snapshot["created_at_utc"],
                   "archive_file": archive.name, "archive_sha256": sha256(compressed),
                   "uncompressed_json_sha256": raw_hash, "compressed_bytes": len(compressed),
                   "uncompressed_bytes": len(raw), "public_task_count": snapshot["snapshot_audit"]["public_task_count"],
                   "object_counts": snapshot["snapshot_audit"]["object_counts"],
                   "ledger_rows": len(snapshot["cost_ledger"]["rows"]),
                   "ledger_amount_usd": snapshot["cost_ledger"]["total_amount_usd"],
                   "automatic_restore_supported": False}
        created = []
        try:
            with archive.open("xb") as output:
                created.append(archive)
                output.write(compressed)
            with manifest.open("xb") as output:
                created.append(manifest)
                output.write(canonical(summary) + b"\n")
            return {"archive": str(archive), "manifest": str(manifest), **summary}
        except FileExistsError:
            for path in created:
                path.unlink()
        except OSError:
            for path in created:
                path.unlink()
            raise ArchiveError("Could not finish the archive pair; no existing file was overwritten.") from None
    raise ArchiveError("Could not allocate a new archive filename.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        result = export_archive(args.root)
    except ArchiveError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
