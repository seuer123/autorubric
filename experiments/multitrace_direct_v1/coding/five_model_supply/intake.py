"""Acquire one exact, nonexecuting benchmark archive source as Support S5."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
FORMAL = REPO / "experiments/formal_v1/coding"
AUDIT = REPO / "experiments/scale_v2_dev/admission/coding"
sys.path.insert(0, str(AUDIT))
from audit import events, obj_sha, public_event
sys.path.insert(0, str(REPO / "experiments/scale_v1"))
from study_io import load, save, sha


RUN = "20260217_mini-v2.0.0_minimax-2-5-high"
MODEL = "minimax/minimax-m2.5"
REVISION = "a3e196eff25666f7fe6364918d2553420ec77520"
ORIGIN = "https://swe-bench-submissions.s3.amazonaws.com/bash-only/"
METADATA = f"https://raw.githubusercontent.com/SWE-bench/experiments/{REVISION}/evaluation/verified/{RUN}/metadata.yaml"
METADATA_SHA256 = "9d11723206b90a1a3dc02b0a3c2c3870e8c487b756c36aff13120ad397e7abbc"
FORMAL_DESIGN = "d99c54dc7f6a02afe1da861e6ff367b3ccb493d5b79645a97abcbc4735840cdc"
OLD_ROLES = ("S1", "S2", "S3", "S4", "Q1", "Q2")
TASK = re.compile(r"[A-Za-z0-9_.-]+__[A-Za-z0-9_.-]+-\d+\Z")
CAP = 8_000_000


class AdmissionError(ValueError):
    """A fixed source identity or one of the data-only checks did not match."""


def require(condition, message):
    if not condition:
        raise AdmissionError(message)


def fetch(url):
    require(url == METADATA or (
        url.startswith(f"{ORIGIN}{RUN}/")
        and (url.endswith(".traj.json") or url.endswith("/patch.diff"))
    ), "outside_registered_read_only_source")
    for attempt in range(2):
        try:
            with urlopen(Request(url, headers={"User-Agent": "autorubric-public-static-intake"}), timeout=20) as response:
                require(response.geturl() == url, "unexpected_source_redirect")
                size = response.headers.get("Content-Length")
                require(size is None or int(size) <= CAP, "archive_object_over_cap")
                data = response.read(CAP + 1)
                require(len(data) <= CAP and (size is None or len(data) == int(size)), "archive_length_mismatch")
                return data, {key: response.headers.get(key) for key in ("ETag", "Last-Modified", "x-amz-version-id")}
        except (URLError, TimeoutError) as error:
            if attempt or (isinstance(error, HTTPError) and error.code < 500):
                raise
            sleep(0.5)


def formal_tasks():
    design = FORMAL / "design.lock.json"
    source = FORMAL / "materials.json"
    require(sha(design) == FORMAL_DESIGN, "formal_design_changed")
    require(sha(source) == load(design)["files"][str(source.relative_to(REPO))], "formal_roster_changed")
    rows = load(source)["tasks"]
    require(len(rows) == 26 and len({row["task"] for row in rows}) == 26, "wrong_registered_roster")
    for row in rows:
        name = row["task"]
        require(TASK.fullmatch(name) and set(row["roles"]) == set(OLD_ROLES), "wrong_registered_role_grid")
        runs = {row["roles"][slot]["source_run"] for slot in OLD_ROLES}
        require(len(runs) == 6 and RUN not in runs and not any("minimax" in item.casefold() for item in runs),
                "source_not_distinct_from_original_roles")
    return rows, source


def canonical_question(text):
    return text.replace("\r\n", "\n").strip()


def prepare():
    rows, source = formal_tasks()
    metadata, _ = fetch(METADATA)
    require(sha256(metadata).hexdigest() == METADATA_SHA256, "publisher_metadata_changed")
    require(
        f"s3://swe-bench-submissions/bash-only/{RUN}/trajs" in metadata.decode()
        and b"  - minimax-m2.5\n" in metadata and b"  mini-swe-agent_version: 2.0.0\n" in metadata,
        "publisher_model_or_asset_mismatch",
    )
    save(HERE / "plan.json", {
        "schema": "coding_five_model_supply_plan_v1", "formal_design_sha256": FORMAL_DESIGN,
        "formal_materials_sha256": sha(source), "publisher_metadata_url": METADATA,
        "publisher_metadata_sha256": METADATA_SHA256, "publisher_declared_agent_version": "2.0.0",
        "new_slot": "S5", "source_run": RUN, "native_model": MODEL, "old_roles_unchanged": list(OLD_ROLES),
        "rows": [
            {
                "task": row["task"], "rank": row["rank"], "formal_issue_sha256": row["issue_file_sha256"],
                "old_runs": {slot: row["roles"][slot]["source_run"] for slot in OLD_ROLES},
                "archive_trace_url": f"{ORIGIN}{RUN}/trajs/{row['task']}/{row['task']}.traj.json",
                "archive_patch_url": f"{ORIGIN}{RUN}/logs/{row['task']}/patch.diff",
            }
            for row in rows
        ],
    })
    return rows


def intake(task, row):
    name = task["task"]
    out = {**row, "role": "S5", "source_run": RUN, "native_model": MODEL}
    try:
        raw, native_headers = fetch(row["archive_trace_url"])
        native_sha256 = sha256(raw).hexdigest()
        trace = json.loads(raw)
        info = trace["info"]
        require(trace["instance_id"] == name, "instance_id_mismatch")
        require(info["config"]["model"]["model_name"] == MODEL, "embedded_model_mismatch")
        require(isinstance(info["mini_version"], str) and isinstance(trace["trajectory_format"], str), "missing_harness_format")
        submission = info["submission"] or ""
        require(isinstance(submission, str), "non_string_submission")
        patch, patch_headers = fetch(row["archive_patch_url"])
        require(patch == submission.encode("utf-8"), "external_patch_mismatch")
        projected, omissions, unknown = events(trace["messages"])
        require(not unknown, "unsupported_native_event_shape")
        visible = [public_event(event, index) for index, event in enumerate(projected)]
        counts = Counter(event["kind"] for event in visible)
        require(counts["user"] and counts["action"] and counts["tool"] + counts["observation"], "missing_visible_execution")
        issue_path = FORMAL / "source_index/issues" / f"{name}.json"
        require(sha(issue_path) == row["formal_issue_sha256"], "formal_issue_bytes_changed")
        issue = canonical_question(load(issue_path)["problem_statement"])
        require(issue and any(
            issue in canonical_question(event["text"]) for event in visible
            if event["kind"] == "user" and isinstance(event.get("text"), str)
        ), "requested_issue_not_exactly_visible")
        visible_sha256 = obj_sha({"events": visible, "submitted_patch": submission})
        patch_sha256 = sha256(patch).hexdigest()
        require(all(native_sha256 != role["native_sha256"] and visible_sha256 != role["visible_sha256"]
                    for role in task["roles"].values()), "duplicate_trace_projection")
        destination = HERE / "packets" / name / "S5.json"
        save(destination, {
            "events": visible, "submitted_patch": submission, "native_sha256": native_sha256,
            "source_bytes": len(raw), "source_url": row["archive_trace_url"],
        })
        out.update(
            status="ready", native_sha256=native_sha256, native_bytes=len(raw), native_headers=native_headers,
            publisher_patch_sha256=patch_sha256, publisher_patch_bytes=len(patch), patch_headers=patch_headers,
            patch_matches_submission=True, issue_exact_visible=True,
            native_mini_version=info["mini_version"], native_format=trace["trajectory_format"],
            visible_sha256=visible_sha256, events_retained=len(visible), ignored_provider_reasoning=omissions["typed_reasoning"],
            patch_nonempty=bool(submission.strip()),
            identical_patch_roles=[slot for slot in OLD_ROLES if task["roles"][slot]["patch_sha256"] == patch_sha256],
            packet=str(destination.relative_to(HERE)), packet_sha256=sha(destination), packet_bytes=destination.stat().st_size,
        )
    except (AdmissionError, OSError, TypeError, KeyError, ValueError) as error:
        out.update(
            status="unavailable", error_type=type(error).__name__,
            reason=str(error) if isinstance(error, AdmissionError) else None,
            http_status=error.code if isinstance(error, HTTPError) else None,
        )
    print("S5", name, out["status"], out.get("reason"), flush=True)
    return out


def acquire(workers):
    rows = prepare()
    plan = load(HERE / "plan.json")["rows"]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(intake, rows, plan))
    ready = [row for row in results if row["status"] == "ready"]
    manifest = {
        "schema": "coding_five_model_supply_v1", "plan_sha256": sha(HERE / "plan.json"),
        "registered_tasks": len(rows), "ready": len(ready),
        "nonempty_patch": sum(row["patch_nonempty"] for row in ready),
        "patch_distinct_from_all_six_prior_roles": sum(not row["identical_patch_roles"] for row in ready),
        "native_mini_versions": dict(Counter(row["native_mini_version"] for row in ready)),
        "rows": results,
    }
    manifest_path = HERE / "manifest.json"
    save(manifest_path, manifest)
    paths = {"intake.py", "plan.json", "manifest.json", *(row["packet"] for row in ready)}
    save(HERE / "material.lock.json", {"files": {name: sha(HERE / name) for name in sorted(paths)}})
    print("S5 material sealed", sha(HERE / "material.lock.json"), "ready", len(ready), "out of", len(rows), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 9))
    acquire(parser.parse_args().workers)
