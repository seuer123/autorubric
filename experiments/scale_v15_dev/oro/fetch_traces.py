"""Verify two immutable public ORO Bench Parquet tables before reading any trace columns."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

from fetch import HERE, REPO, REV, download, persist

TABLES = ("trajectories", "inference_trajectories")


def stage(cache, fetch):
    tree = {x["path"]: x for x in json.loads((cache / "tree.json").read_bytes())}

    def one(table):
        name = f"data/{table}/sample.parquet"
        row = tree[name]
        path = cache / name
        url = f"https://huggingface.co/datasets/{REPO}/resolve/{REV}/{name}"
        if fetch and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            raw = download(url, row["size"])
            assert sha256(raw).hexdigest() == row["lfs"]["oid"]
            path.write_bytes(raw)
        assert path.stat().st_size == row["size"]
        with path.open("rb") as handle:
            import hashlib
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        assert actual == row["lfs"]["oid"]
        return {"table": table, "path": name, "url": url, "bytes": row["size"], "sha256": actual}

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(one, TABLES))
    result = {"revision": REV, "files": rows}
    persist(HERE / "trace_manifest.json", result)
    print([(x["table"], x["bytes"]) for x in rows], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    options = parser.parse_args()
    stage(options.cache, options.fetch)
