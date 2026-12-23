#!/usr/bin/env python3
"""Register v71 BrowseComp-Plus role archives from publisher metadata only."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
REPOSITORY = "liuqi6777/bcp_search_agent_trajectory"
REVISION = "af778a3994cfcb30a8a9ab5abcbcb7c7fcbf645f"
HF = "https://huggingface.co"
TREE_URL = f"{HF}/api/datasets/{REPOSITORY}/tree/{REVISION}?recursive=true&expand=false"
SUMMARY_URL = f"{HF}/datasets/{REPOSITORY}/resolve/{REVISION}/manifest.json"
SUMMARY_GIT_BLOB = "3a944f9eb632e93b5d0df27981d823ca365ee89a"
SUMMARY_SHA256 = "164a9cb139e8181bf1406717762ec81a183805b65309dc8bb28d4da91df4b316"
EXPECTED_QUESTIONS = 830
ROLES = {
    "S1": ("ds4pro", "DeepSeek V4 Pro", "DeepSeek"),
    "S2": ("kimi26", "Kimi K2.6", "Moonshot"),
    "S3": ("qwen35-35b-a3b", "Qwen3.5-35B-A3B", "Alibaba"),
    "Q1": ("glm51", "GLM5.1", "Z.ai"),
}


def get_metadata(url):
    if url not in {TREE_URL, SUMMARY_URL}:
        raise ValueError("only the pinned tree and publisher summary may be read")
    request = Request(url, headers={"Accept": "application/json", "Accept-Encoding": "identity"})
    with urlopen(request, timeout=20) as response:
        payload = response.read(262_145)
    if len(payload) > 262_144:
        raise ValueError("publisher metadata exceeds the size cap")
    return payload


def valid_object_id(value, length):
    if not isinstance(value, str) or not re.fullmatch(rf"[0-9a-f]{{{length}}}", value):
        raise ValueError("invalid publisher object ID")
    return value


def role_row(slot, release, runs):
    run_id, model, developer = ROLES[slot]
    path = f"{run_id}/predictions.jsonl"
    item, run = release[path], runs[run_id]
    lfs = item["lfs"]
    length = item["size"]
    if (item["type"] != "file" or type(length) is not int or length <= 0
            or length != lfs["size"] or length != run["bytes"] or lfs["oid"] != run["sha256"]):
        raise ValueError("official tree and publisher summary disagree on a role object")
    if (run["rows_out"] != EXPECTED_QUESTIONS or run["questions_missing_from_run"]
            or run["questions_not_in_dataset"] or run["rows_in"] - run["duplicates_dropped"] != run["rows_out"]
            or set(run["terminations"]) != {"answer", "incomplete"}
            or sum(run["terminations"].values()) != run["rows_out"]):
        raise ValueError("publisher coverage does not match the registered role")
    return {"developer": developer, "model": model, "publisher_run_id": run_id, "path": path,
            "bytes": length, "git_oid": valid_object_id(item["oid"], 40),
            "lfs_sha256": valid_object_id(lfs["oid"], 64),
            "publisher_rows_in": run["rows_in"], "publisher_rows_out": run["rows_out"],
            "publisher_duplicates_dropped": run["duplicates_dropped"],
            "publisher_records_scrubbed": run["records_scrubbed"],
            "publisher_questions_missing_from_run": run["questions_missing_from_run"],
            "publisher_questions_not_in_dataset": run["questions_not_in_dataset"],
            "publisher_terminations": run["terminations"]}


def build_manifest():
    with ThreadPoolExecutor(max_workers=2) as pool:
        tree_bytes, summary_bytes = pool.map(get_metadata, (TREE_URL, SUMMARY_URL))
    entries = json.loads(tree_bytes)
    tree = {item["path"]: item for item in entries}
    summary_entry = tree["manifest.json"]
    blob = sha1(f"blob {len(summary_bytes)}\0".encode("ascii") + summary_bytes, usedforsecurity=False).hexdigest()
    if (summary_entry["type"] != "file" or summary_entry["size"] != len(summary_bytes)
            or summary_entry["oid"] != SUMMARY_GIT_BLOB or blob != SUMMARY_GIT_BLOB
            or sha256(summary_bytes).hexdigest() != SUMMARY_SHA256):
        raise ValueError("publisher metadata does not match the exact pinned summary object")
    summary = json.loads(summary_bytes)
    runs = {row["run_id"]: row for row in summary["runs"]}
    if (len(tree) != len(entries) or len(runs) != len(summary["runs"])
            or summary["num_questions"] != EXPECTED_QUESTIONS or len({role[2] for role in ROLES.values()}) != len(ROLES)):
        raise ValueError("the publication does not satisfy roster uniqueness or coverage")
    rows = {slot: role_row(slot, tree, runs) for slot in ROLES}
    return {"schema": "browsecomp_plus_report_transfer_archive_pin_v1", "repository": REPOSITORY,
            "revision": REVISION, "publisher_dataset_name": summary["dataset"],
            "metadata": {"tree_url": TREE_URL, "publisher_summary_url": SUMMARY_URL,
                         "publisher_summary_bytes": len(summary_bytes), "publisher_summary_git_oid": blob,
                         "publisher_summary_sha256": SUMMARY_SHA256},
            "roles": rows,
            "counts": {"publisher_questions": EXPECTED_QUESTIONS, "publisher_reported_models": len(runs),
                       "registered_archive_roles": len(rows),
                       "publisher_reported_registered_role_rows": sum(row["publisher_rows_out"] for row in rows.values()),
                       "registered_archive_bytes": sum(row["bytes"] for row in rows.values()),
                       "trajectory_rows_read": 0, "question_rows_read": 0, "gold_rows_read": 0},
            "scope": "Read-only retrieval and grounded factual report transfer. Support and Query are different model developers.",
            "unverified": ["per-question identities and exact four-way role join", "per-question independent gold/source join",
                           "receipt-level auditable coverage, positive/negative label counts and early correction prevalence"],
            "acquisition_status": "archive_metadata_only"}


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="write the registry to a new file")
    mode.add_argument("--verify", type=Path, nargs="?", const=HERE / "manifest.json",
                      help="recompute and compare to the frozen manifest")
    args = parser.parse_args()
    manifest = build_manifest()
    if args.output:
        with args.output.open("x", encoding="utf-8") as destination:
            json.dump(manifest, destination, indent=2, sort_keys=True)
            destination.write("\n")
    elif json.loads(args.verify.read_text()) != manifest:
        parser.exit(1, "frozen registry differs from the publisher metadata\n")
    print(json.dumps(manifest["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
