"""Bind the unopened MultiVerse professional-networking reserve from directory metadata."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V65 = EXP / "scale_v65_dev" / "multiverse_reserve"
V66 = EXP / "scale_v66_dev" / "reserve_mechanism"
OUTPUT = HERE / "manifest.json"
SCOPE = "professional_networking_reserve"
SLOTS = ("S1", "S2", "S3", "S4", "Q1")
SETTING_COUNTS = {"ST": 1, "IF": 4, "MT": 3, "MTIF": 2}
V65_ROSTER_SHA256 = "89321d11f5be1f16e7990ddb9bd36e7b5fee8fac79ed487d77bccb77da3e7791"
V65_ROLES_SHA256 = "e1d8a18ab1bee53ce07ab7c0952b99cd847e6aa8ac632f8ab0d1fffe9cabaab8"
sys.path.insert(0, str(V65))
from next_roles import METADATA, PREFIX, PREVIOUS, digest, fetch_metadata, frozen, role_template


def context():
    source, source_hash = frozen(METADATA)
    roster_path = V65 / "roster.json"
    roster, roster_hash = frozen(roster_path)
    core_path = V65 / "next_roles.json"
    core, core_hash = frozen(core_path)
    assert roster_hash == V65_ROSTER_SHA256 and core_hash == V65_ROLES_SHA256
    assert roster["parquet_data_commit"] == source["data_commit"]
    assert roster["website_commit"] == core["website_commit"] == source["website_commit"]
    assert core["roster_sha256"] == roster_hash

    historical = [frozen(path) for path in PREVIOUS]
    earlier = [publication["rows"] for publication, _ in historical]
    assert [len(rows) for rows in earlier] == [11, 22] and len(core["rows"]) == 7
    consumed = [*earlier[0], *earlier[1], *core["rows"]]
    blocked_tasks = {row["task_key_sha256"] for row in consumed}
    blocked_blobs = {role["source_git_blob"] for row in consumed for role in row["roles"].values()}
    assert len(blocked_tasks) == 40 and len(blocked_blobs) == 200

    support_path = V66 / "support" / "manifest.json"
    support, support_hash = frozen(support_path)
    v66_design, v66_design_hash = frozen(V66 / "design.lock.json")
    assert v66_design["files"][str(core_path.relative_to(EXP.parent))] == core_hash
    expected_support = {(row["task"], slot, row["roles"][slot]["source_git_blob"])
                        for row in core["rows"] for slot in SLOTS if slot != "Q1"}
    actual_support = {(row["task"], row["slot"], row["source_git_blob"]) for row in support["rows"]}
    assert len(support["rows"]) == 28 and expected_support == actual_support
    assert support["design_sha256"] == v66_design_hash

    selected = sorted((row for row in roster["rows"] if row["tier"] == SCOPE),
                      key=lambda row: row["task_key_sha256"])
    assert len(selected) == 10 and Counter(row["setting"] for row in selected) == SETTING_COUNTS
    assert len({row["task_key_sha256"] for row in selected}) == len(selected)
    assert not any(row["task_key_sha256"] in blocked_tasks for row in selected)
    assert all(row["scenario_type"] == "enterprise" and set(row["additional_services"]) in (
        {"linkedup"}, {"hubscape", "linkedup"}) for row in selected)

    template = role_template()
    assert all({slot: {key: row["roles"][slot][key] for key in ("model", "provider")} for slot in SLOTS}
               == template for row in core["rows"])
    inputs = {str(path.relative_to(EXP)): sha for path, sha in (
        (METADATA, source_hash), (roster_path, roster_hash), (core_path, core_hash), (support_path, support_hash),
        (V66 / "design.lock.json", v66_design_hash),
        *((path, sha) for path, (_, sha) in zip(PREVIOUS, historical, strict=True)),
        (V65 / "next_roles.py", frozen_code_hash(V65 / "next_roles.py")),
        (V65 / "audit.py", frozen_code_hash(V65 / "audit.py")),
    )}
    return source, selected, blocked_blobs, template, inputs


def frozen_code_hash(path):
    return digest(path.read_bytes())


def base_manifest(source, template, inputs):
    receipts = source["scope_source_receipts"]
    return {
        "state": "Role metadata bound only. Screening and reference adjudication are inactive; no analysis protocol was frozen here.",
        "analytic_protocol_frozen": False, "screening_activated": False,
        "episode_bodies_opened": 0, "task_name_values_opened": 0, "author_label_values_opened": 0,
        "policy": "All ten v65 professional-networking identities in SHA-256 order. No result or episode content used to choose roles.",
        "data_commit": source["data_commit"], "website_commit": source["website_commit"],
        "directory_url": source["directory_url"], "release_manifest_url": source["source_manifest"],
        "directory_sha256": receipts["git_directory_sha256"], "release_manifest_sha256": receipts["website_manifest_sha256"],
        "source_inputs_sha256": inputs, "setting_counts": SETTING_COUNTS, "role_template": template,
        "excluded_prior_design_counts": {"v60": 11, "v62": 22, "v66": 7},
        "verified_early_false_or_correction_examples": 0,
        "early_false_or_correction_prevalence": "unknown; no trajectory or reference was assessed",
    }


def archive_path(model, task_id):
    return f"{PREFIX}/runs/{model}/{task_id}.json.gz"


def build(source, selected, template, base):
    with ThreadPoolExecutor(max_workers=2) as pool:
        tree_job = pool.submit(fetch_metadata, base["directory_url"])
        manifest_job = pool.submit(fetch_metadata, base["release_manifest_url"])
        tree, tree_hash = tree_job.result()
        listing, manifest_hash = manifest_job.result()
    assert not tree["truncated"] and tree_hash == base["directory_sha256"]
    assert listing["taskCount"] == source["task_ids"] and manifest_hash == base["release_manifest_sha256"]
    identities = {digest(entry["id"].encode()): (entry["id"], entry["setting"]) for entry in listing["tasks"]}
    blobs = {entry["path"]: entry for entry in tree["tree"] if entry["type"] == "blob"}
    raw_base = source["source_manifest"].removesuffix(f"/{PREFIX}/manifest.json")
    rows = []
    for index, meta in enumerate(selected, 1):
        task_id, setting = identities[meta["task_key_sha256"]]
        assert setting == meta["setting"]
        roles = {}
        for slot, role in template.items():
            path = archive_path(role["model"], task_id)
            entry = blobs[path]
            roles[slot] = {**role, "path": path, "url": f"{raw_base}/{path}",
                           "source_git_blob": entry["sha"], "source_bytes": entry["size"]}
        rows.append({**meta, "task": f"fr{index:02d}", "task_id": task_id, "roles": roles})
    return {**base, "rows": rows}


def verify(document, source, selected, blocked_blobs, template, base):
    assert {key: value for key, value in document.items() if key != "rows"} == base
    raw_base = source["source_manifest"].removesuffix(f"/{PREFIX}/manifest.json")
    blobs = set()
    byte_counts = Counter()
    for index, (meta, row) in enumerate(zip(selected, document["rows"], strict=True), 1):
        assert row["task"] == f"fr{index:02d}" and all(row[key] == value for key, value in meta.items())
        task_id = row["task_id"]
        assert re.fullmatch(r"[a-z0-9]{32}", task_id) and digest(task_id.encode()) == row["task_key_sha256"]
        assert set(row["roles"]) == set(SLOTS)
        assert len({role["provider"] for role in row["roles"].values()}) == len(SLOTS)
        for slot, role in row["roles"].items():
            assert all(role[key] == value for key, value in template[slot].items())
            path = archive_path(role["model"], task_id)
            assert role["path"] == path and role["url"] == f"{raw_base}/{path}"
            blob = role["source_git_blob"]
            assert re.fullmatch(r"[0-9a-f]{40}", blob) and blob not in (blocked_blobs | blobs)
            assert type(role["source_bytes"]) is int and 0 < role["source_bytes"] <= 2_000_000
            blobs.add(blob)
            byte_counts["query" if slot == "Q1" else "support"] += role["source_bytes"]
    assert len(blobs) == 50
    print({"tasks": len(selected), "support_roles": 40, "query_roles": 10,
           "distinct_git_blobs": len(blobs), "compressed_source_bytes_by_lane": dict(byte_counts),
           "episode_bodies_opened": 0}, flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="bind or validate using only the fixed directory and manifest")
    args = parser.parse_args()
    source, selected, blocked_blobs, template, inputs = context()
    base = base_manifest(source, template, inputs)
    if args.refresh:
        document = build(source, selected, template, base)
        verify(document, source, selected, blocked_blobs, template, base)
        rendered = json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        if OUTPUT.exists():
            assert OUTPUT.read_text(encoding="utf-8") == rendered
        else:
            with OUTPUT.open("x", encoding="utf-8") as stream:
                stream.write(rendered)
    else:
        verify(frozen(OUTPUT)[0], source, selected, blocked_blobs, template, base)


if __name__ == "__main__":
    main()
