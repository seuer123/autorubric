"""Re-bind the twenty-two sealed metadata identities before opening any run."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re

from shared_v62 import EXP, HERE, LOCK, ROOT, V60, V61, digest, json_get, read, seal, sha


V59 = EXP / "scale_v59_dev" / "multiverse_intake"


def make():
    prior_result = read(V60 / "delivery.lock.json")
    reserve_path = V60 / "expansion_reserve.json"
    assert prior_result["files"][str(reserve_path.relative_to(ROOT))] == digest(reserve_path)
    reserve = read(reserve_path)
    archive = read(V59 / "metadata_audit.json")
    assert reserve["metadata_sha256"] == digest(V59 / "metadata_audit.json")
    assert reserve["excluded_current_registration_sha256"] == digest(V60 / "registration.lock.json")
    older_roles = read(V60 / "registration.json")["rows"]
    old_keys = {r["task_key_sha256"] for r in older_roles}
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(json_get, archive["directory_url"])
        b = pool.submit(json_get, archive["source_manifest"])
        tree, tree_hash = a.result()
        site, manifest_hash = b.result()
    assert not tree["truncated"] and tree_hash == archive["scope_source_receipts"]["git_directory_sha256"]
    assert manifest_hash == archive["scope_source_receipts"]["website_manifest_sha256"]
    identities = {sha(r["id"].encode()): r for r in site["tasks"]}
    files = {r["path"]: r for r in tree["tree"] if r["type"] == "blob"}
    repo_root = archive["source_manifest"].removesuffix("/public/data/v1.1.0/manifest.json")
    roles = older_roles[0]["roles"]
    rows = []
    for i, item in enumerate(sorted(reserve["rows"], key=lambda x: x["task_key_sha256"]), 1):
        key = item["task_key_sha256"]
        assert key not in old_keys
        source = identities[key]
        assert source["setting"] == item["setting"] and re.fullmatch(r"[A-Za-z0-9_-]+", source["id"])
        assigned = {}
        for slot, config in roles.items():
            model, provider = config["model"], config["provider"]
            path = f"public/data/v1.1.0/runs/{model}/{source['id']}.json.gz"
            blob = files[path]
            assert 0 < blob["size"] <= 2_000_000 and re.fullmatch(r"[0-9a-f]{40}", blob["sha"])
            assigned[slot] = {"model": model, "provider": provider, "url": repo_root + "/" + path,
                              "source_git_blob": blob["sha"], "source_bytes": blob["size"]}
        assert len({r["provider"] for r in assigned.values()}) == 5
        rows.append({**item, "task": f"mx{i:02d}", "task_id": source["id"],
                     "reference_lane": "reader_a" if i <= 11 else "reader_b", "roles": assigned})
    assert len(rows) == 22 and len({x["source_git_blob"] for row in rows for x in row["roles"].values()}) == 110
    return {"rows": rows, "metadata_source": archive["website_commit"], "body_reads_before_freeze": 0,
            "directory_sha256": tree_hash, "release_manifest_sha256": manifest_hash}


if __name__ == "__main__":
    payload = make()
    path = HERE / "registration.json"
    seal(path, payload)
    refs = [path, Path(__file__), HERE / "protocol.json", HERE / "shared_v62.py", V60 / "shared.py",
            V60 / "support_lane.py", V61 / "audit.py", V61 / "delivery.sha256", V60 / "expansion_reserve.json",
            V60 / "delivery.lock.json", EXP / "scale_v56_dev" / "wildclaw_projection" / "projector.py"]
    seal(LOCK, {"files": {str(p.relative_to(ROOT)): digest(p) for p in refs}})
    print(digest(LOCK), len(payload["rows"]), "registered tasks", 110, "registered roles")
