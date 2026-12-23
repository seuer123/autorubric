"""Locate the frozen calibration cases by the official query_id column only."""
import argparse
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
from itertools import accumulate
import json
import os
from pathlib import Path
import struct
import tempfile

from reference_pin import ID_PREFIX, QA, QA_REV, get_range, identity_rows

ROOT = Path(__file__).resolve().parent
INPUTS = {
    "calibration/query.json": "94cd3b21461f0c531acfc2bf892515dcb2a0789debc6ef2702b90c109d94fdfb",
    "design.lock.json": "681ec0cac48099a29eeca0c0862aa56c82a29807cde37ea5504de22b391b44e8",
    "official_ids.json": "d4310e5deff7ce5e0a5d8492a48540426a98b30e829d659c697844e8ec5bacdf",
    "reference_metadata.json": "b95b7e8767fa05bae9779203f8346a766845b2b8bb0877b29575ac6782e8b8a8",
    "reference_pin.py": "2bdfade0857515c8251bc050c4bd11dcfaf2ebb6a9bd86b8347078fd5a0ac998",
}


def inputs():
    objects = {}
    for path, digest in INPUTS.items():
        raw = (ROOT / path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"Input hash mismatch: {path}")
        if path.endswith(".json"):
            objects[path] = json.loads(raw)
    return objects


def match_shard(obj, wanted):
    import pyarrow.parquet as pq

    ids = identity_rows(obj)
    size = obj["bytes"]
    url = f"https://huggingface.co/datasets/{QA}/resolve/{QA_REV}/{obj['path']}"
    trailer = get_range(url, size - 8, 8, size)
    if trailer[4:] != b"PAR1":
        raise ValueError("Invalid Parquet trailer")
    length = struct.unpack("<I", trailer[:4])[0]
    footer = get_range(url, size - 8 - length, length, size)
    meta = pq.read_metadata(io.BytesIO(b"PAR1" + footer + trailer))
    ends = list(accumulate(meta.row_group(i).num_rows for i in range(meta.num_row_groups)))
    if not ends or ends[-1] != len(ids):
        raise ValueError("Row-group and projected query_id counts disagree")
    hits = []
    for index, raw_id in enumerate(ids):
        key = hashlib.sha256(ID_PREFIX + raw_id.encode("ascii")).hexdigest()
        if key in wanted:
            group = bisect_right(ends, index)
            hits.append({"task_alias": wanted[key], "official_query_id_sha256": key,
                         "shard_path": obj["path"], "shard_lfs_sha256": obj["lfs_sha256"],
                         "row_index": index, "row_group_index": group,
                         "row_in_group": index - (ends[group - 1] if group else 0)})
    return hits


def build():
    sources = inputs()
    roster = sources["calibration/query.json"]["rows"]
    wanted = {r["official_query_id_sha256"]: r["task_alias"] for r in roster}
    if len(wanted) != len(roster) or len(wanted) != 24 or len(set(wanted.values())) != 24:
        raise ValueError("Expected 24 distinct registered calibration identities")
    if not set(wanted) <= set(sources["official_ids.json"]["query_id_sha256"]):
        raise ValueError("Unknown official reference identity")
    qa = sources["reference_metadata.json"]["questions_and_reference_answers"]
    if (qa["repo"], qa["revision"], qa["gated"], qa["private"]) != (QA, QA_REV, False, False):
        raise ValueError("Unexpected official question dataset pin")
    with ThreadPoolExecutor(max_workers=len(qa["files"])) as pool:
        merged = [row for hits in pool.map(lambda obj: match_shard(obj, wanted), qa["files"]) for row in hits]
    by_id = {r["official_query_id_sha256"]: r for r in merged}
    if len(merged) != len(by_id) or set(by_id) != set(wanted):
        raise ValueError("Missing or repeated official address")
    rows = [by_id[r["official_query_id_sha256"]] for r in roster]
    return {"scope": "calibration official reference addresses only", "repo": QA, "revision": QA_REV,
            "inputs": INPUTS, "projection": ["query_id"], "index_base": 0,
            "coordinate_system": "row_index within shard; row_group_index within shard; row_in_group within row group",
            "rows": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "calibration/reference_addresses.json")
    path = p.parse_args().output
    result = build()
    text = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise ValueError("Existing reference address map differs")
    else:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as out:
            out.write(text)
            staged = out.name
        os.replace(staged, path)
    print(f"Verified {len(result['rows'])} calibration reference addresses: {hashlib.sha256(text.encode()).hexdigest()}")


if __name__ == "__main__":
    main()
