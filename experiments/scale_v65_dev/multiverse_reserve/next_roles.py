"""Bind core reserve tasks to fixed source objects using only immutable directory metadata."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import re
from urllib.request import Request, urlopen

from audit import HERE, EXP, METADATA, PREVIOUS, digest, frozen


ROSTER = HERE / "roster.json"
OUTPUT = HERE / "next_roles.json"
PREFIX = "public/data/v1.1.0"
SLOTS = {"S1", "S2", "S3", "S4", "Q1"}


def fetch_metadata(url):
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=35) as response:
        raw = response.read(25_000_001)
    assert len(raw) <= 25_000_000
    return json.loads(raw), digest(raw)


def role_template():
    def projection(row):
        return {slot: {field: role[field] for field in ("model", "provider")}
                for slot, role in row["roles"].items()}

    registered = [row for path in PREVIOUS for row in frozen(path)[0]["rows"]]
    template = projection(registered[0])
    assert set(template) == SLOTS
    assert all(projection(row) == template for row in registered)
    assert len({role["provider"] for role in template.values()}) == 5
    return template


def expected_items():
    data, _ = frozen(ROSTER)
    core = sorted((row for row in data["rows"] if row["tier"] == "crm_core"),
                  key=lambda row: row["task_key_sha256"])
    assert len(core) == 7
    return core


def build(source):
    with ThreadPoolExecutor(max_workers=2) as pool:
        tree_request = pool.submit(fetch_metadata, source["directory_url"])
        manifest_request = pool.submit(fetch_metadata, source["source_manifest"])
        tree, tree_sha256 = tree_request.result()
        manifest, manifest_sha256 = manifest_request.result()
    receipts = source["scope_source_receipts"]
    assert not tree["truncated"] and tree_sha256 == receipts["git_directory_sha256"]
    assert manifest_sha256 == receipts["website_manifest_sha256"] and manifest["taskCount"] == 400
    identities = {digest(task["id"].encode()): (task["id"], task["setting"]) for task in manifest["tasks"]}
    blobs = {entry["path"]: entry for entry in tree["tree"] if entry["type"] == "blob"}
    raw_base = source["source_manifest"].removesuffix(f"/{PREFIX}/manifest.json")
    template = role_template()
    rows = []
    for index, meta in enumerate(expected_items(), 1):
        task_id, setting = identities[meta["task_key_sha256"]]
        assert setting == meta["setting"] and re.fullmatch(r"[A-Za-z0-9_-]+", task_id)
        roles = {}
        for slot, enc in template.items():
            path = f"{PREFIX}/runs/{enc['model']}/{task_id}.json.gz"
            blob = blobs[path]
            roles[slot] = {**enc, "path": path, "url": f"{raw_base}/{path}",
                           "source_git_blob": blob["sha"], "source_bytes": blob["size"]}
        rows.append({**meta, "task": f"nx{index:02d}", "task_id": task_id, "roles": roles})
    return {
        "status": "Metadata-only role assignment. Analytical rules and labels have not been frozen. Episode bodies remain unopened.",
        "episode_bodies_opened": 0, "title_values_opened": 0, "author_labels_opened": 0,
        "roster_sha256": frozen(ROSTER)[1], "role_template_inputs_sha256": {
            str(path.relative_to(EXP)): frozen(path)[1] for path in PREVIOUS},
        "website_commit": source["website_commit"], "data_commit": source["data_commit"],
        "directory_sha256": tree_sha256, "release_manifest_sha256": manifest_sha256,
        "website_tree_url": source["directory_url"], "website_manifest_url": source["source_manifest"], "rows": rows,
    }


def verify(payload, source):
    assert payload["roster_sha256"] == frozen(ROSTER)[1]
    assert payload["role_template_inputs_sha256"] == {str(path.relative_to(EXP)): frozen(path)[1] for path in PREVIOUS}
    assert all(payload[key] == 0 for key in ("episode_bodies_opened", "title_values_opened", "author_labels_opened"))
    assert payload["website_commit"] == source["website_commit"] and payload["data_commit"] == source["data_commit"]
    receipts = source["scope_source_receipts"]
    assert payload["directory_sha256"] == receipts["git_directory_sha256"]
    assert payload["release_manifest_sha256"] == receipts["website_manifest_sha256"]
    template = role_template()
    count = set()
    for index, (meta, row) in enumerate(zip(expected_items(), payload["rows"], strict=True), 1):
        assert row["task"] == f"nx{index:02d}" and all(row[field] == value for field, value in meta.items())
        assert digest(row["task_id"].encode()) == row["task_key_sha256"] and set(row["roles"]) == SLOTS
        for slot, role in row["roles"].items():
            assert all(role[field] == value for field, value in template[slot].items())
            path = f"{PREFIX}/runs/{role['model']}/{row['task_id']}.json.gz"
            raw_base = source["source_manifest"].removesuffix(f"/{PREFIX}/manifest.json")
            assert role["path"] == path and role["url"] == f"{raw_base}/{path}"
            assert re.fullmatch(r"[0-9a-f]{40}", role["source_git_blob"]) and 0 < role["source_bytes"] <= 2_000_000
            count.add(role["source_git_blob"])
    assert len(count) == 35
    print("Seven aliases and 35 distinct positive-byte role objects verified; no role bodies read.")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="fetch only pinned Git tree and website manifest")
    args = parser.parse_args()
    source, _ = frozen(METADATA)
    if args.refresh:
        payload = build(source)
        verify(payload, source)
        serialized = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        if OUTPUT.exists():
            assert OUTPUT.read_text() == serialized
        else:
            with OUTPUT.open("x", encoding="utf-8") as stream:
                stream.write(serialized)
    else:
        verify(frozen(OUTPUT)[0], source)


if __name__ == "__main__":
    main()
