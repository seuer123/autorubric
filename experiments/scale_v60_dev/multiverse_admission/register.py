"""Assign exact MultiVerse roles using only the frozen directory audit and file metadata."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import re

from shared import HERE, EXP, ROOT, PROTOCOL, canonical, digest, json_get, read, seal, sha


V59 = EXP / "scale_v59_dev" / "multiverse_intake"
PROJECTOR = EXP / "scale_v56_dev" / "wildclaw_projection" / "projector.py"
PREFIX = "public/data/v1.1.0"
BENCHMARK_REPO = "multiverse-benchmark/multiverse-benchmark.github.io"


def source_role(tree, raw, name, model, provider):
    row = tree[name]
    assert re.fullmatch(r"[0-9a-f]{40}", row["sha"])
    assert 0 < row["size"] <= 2_000_000
    return {"url": f"{raw}/{name}", "source_git_blob": row["sha"],
            "source_bytes": row["size"], "model": model, "provider": provider}


def roster():
    for line in (V59 / "delivery.sha256").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        assert digest(V59 / name) == expected
    inventory = read(V59 / "metadata_audit.json")
    raw = f"https://raw.githubusercontent.com/{BENCHMARK_REPO}/{inventory['website_commit']}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        tree_job = pool.submit(json_get, inventory["directory_url"])
        manifest_job = pool.submit(json_get, inventory["source_manifest"])
        tree, tree_hash = tree_job.result()
        release, release_hash = manifest_job.result()
    assert tree_hash == inventory["scope_source_receipts"]["git_directory_sha256"] and not tree["truncated"]
    assert release_hash == inventory["scope_source_receipts"]["website_manifest_sha256"]
    paths = {r["path"]: r for r in tree["tree"] if r["type"] == "blob"}
    identities = {sha(r["id"].encode()): r for r in release["tasks"]}
    eligible = [r for r in inventory["metadata"] if r["scope"] != "outside_conservative_allowlist"]
    assert len(identities) == 400 and len(eligible) == 11
    models = PROTOCOL["roles"]["support_models"] + [PROTOCOL["roles"]["query_model"]]
    providers = inventory["model_developers"]
    assert len({providers[m] for m in models}) == 5
    rows = []
    for rank, item in enumerate(sorted(eligible, key=lambda row: row["task_key_sha256"]), 1):
        entry = identities[item["task_key_sha256"]]
        task_id = entry["id"]
        assert entry["setting"] == item["setting"] and re.fullmatch(r"[A-Za-z0-9_-]+", task_id)
        roles = {slot: source_role(paths, raw, f"{PREFIX}/runs/{m}/{task_id}.json.gz", m, providers[m])
                 for slot, m in zip(("S1", "S2", "S3", "S4", "Q1"), models, strict=True)}
        rows.append({"task": f"mv{rank:02d}", "task_id": task_id, "scope": item["scope"],
                     "setting": item["setting"], "scenario_type": item["scenario_type"],
                     "service_names": item["service_names"], "task_key_sha256": item["task_key_sha256"],
                     "reference_lane": "reader_a" if rank <= 6 else "reader_b", "roles": roles})
    assert len({r["source_git_blob"] for d in rows for r in d["roles"].values()}) == 55
    return {"rows": rows, "website_commit": inventory["website_commit"], "parquet_data_commit": inventory["data_commit"],
            "release_metadata_sha256": release_hash, "git_tree_sha256": tree_hash,
            "read_source_fields": ["directory paths, blob IDs and lengths", "release manifest task identities and settings", "frozen narrow v59 metadata classification"],
            "episode_bodies_opened_for_assignment": 0}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.parse_args()
    doc = roster()
    path = HERE / "registration.json"
    seal(path, doc)
    files = [path, HERE / "protocol.json", HERE / "shared.py", HERE / "register.py", V59 / "delivery.sha256", PROJECTOR]
    seal(HERE / "registration.lock.json", {"files": {str(f.relative_to(ROOT)): digest(f) for f in files}})
    print(digest(HERE / "registration.lock.json"))
    print(len(doc["rows"]), "task identities and", sum(len(t["roles"]) for t in doc["rows"]), "roles")
