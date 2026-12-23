"""Acquire immutable ORO Bench admission metadata only."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
REPO = "oro-ai/orobench-trajectories"
REV = "fabb8a23e51e90b8b8ca6d6ae43340c21986efb3"
FILES = ("SCHEMA.md", "provenance/manifest.json", "provenance/sample-selection.json", "provenance/task-manifest.json",
         "data/tasks/sample.parquet", "data/agents/sample.parquet", "data/runs/sample.parquet", "data/episodes/sample.parquet")


def download(url, byte_limit):
    with urlopen(Request(url, headers={"User-Agent": "public-trajectory-inventory"}), timeout=35) as response:
        payload = response.read(byte_limit + 1)
    assert len(payload) <= byte_limit
    return payload


def persist(path, obj):
    raw = (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if not path.exists():
        path.write_bytes(raw)
    assert path.read_bytes() == raw


def manifest(cache, fetch):
    tree = cache / "tree.json"
    if fetch and not tree.exists():
        cache.mkdir(parents=True, exist_ok=True)
        tree.write_bytes(download(f"https://huggingface.co/api/datasets/{REPO}/tree/{REV}?recursive=true&expand=true", 200_000))
    catalog = {x["path"]: x for x in json.loads(tree.read_bytes())}
    assert sum(catalog[name]["size"] for name in FILES) < 6_000_000

    def one(name):
        meta = catalog[name]
        p = cache / name
        url = f"https://huggingface.co/datasets/{REPO}/resolve/{REV}/{name}"
        if fetch and not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(download(url, meta["size"]))
        raw = p.read_bytes()
        actual = sha256(raw).hexdigest()
        assert len(raw) == meta["size"]
        if meta.get("lfs"):
            assert actual == meta["lfs"]["oid"]
        else:
            assert sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == meta["oid"]
        return {"path": name, "url": url, "bytes": len(raw), "sha256": actual}

    with ThreadPoolExecutor(max_workers=6) as workers:
        data = list(workers.map(one, FILES))
    result = {"revision": REV, "repo": REPO, "raw_metadata_bytes": sum(r["bytes"] for r in data), "files": data}
    persist(HERE / "source_manifest.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(manifest(args.cache, args.fetch)["raw_metadata_bytes"], flush=True)
