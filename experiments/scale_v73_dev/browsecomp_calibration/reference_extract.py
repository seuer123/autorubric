"""Materialize the 24 locked official answers in a private calibration lane."""
import argparse
import base64
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import mmap
import os
from pathlib import Path
import re
import stat
import struct
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
V72 = ROOT.parents[1] / "scale_v72_dev/browsecomp_identity"
ADDRESS = "calibration/reference_addresses.json"
PINS = {ADDRESS: "3d1178059c8e675895e0065b1660bb136c8c0d6b4e991d8b212055b1961ea2d8",
        "reference_metadata.json": "b95b7e8767fa05bae9779203f8346a766845b2b8bb0877b29575ac6782e8b8a8",
        "reference_pin.py": "2bdfade0857515c8251bc050c4bd11dcfaf2ebb6a9bd86b8347078fd5a0ac998",
        "project_questions.py": "2453e27498b9bb6299d18a0aa947371d784540865f464cc5447f455bcdd7c146"}
for path, digest in PINS.items():
    if hashlib.sha256((V72 / path).read_bytes()).hexdigest() != digest:
        raise ValueError("Changed v72 provenance")
sys.path.insert(0, str(V72))
from project_questions import TRANSFORM_BLOB, public_query_transform_key
from reference_pin import ID_PREFIX, QA, QA_REV, get_range


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def private_dir(path):
    if path.is_symlink():
        raise ValueError("Unexpected link at private directory")
    path.mkdir(exist_ok=True, mode=0o700)
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
        raise ValueError("Invalid private directory permissions")


def private_write(path, data):
    if path.is_symlink():
        raise ValueError("Unexpected link at private packet")
    if path.exists():
        info = path.stat()
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_uid != os.getuid() or checksum(path.read_bytes()) != checksum(data)):
            raise ValueError("Conflicting private reference file")
        return
    with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as fp:
        os.fchmod(fp.fileno(), 0o600)
        fp.write(data)
        staged = fp.name
    try:
        os.link(staged, path)
    finally:
        os.unlink(staged)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify_shard_pointer(url, obj):
    req = Request(url, method="HEAD", headers={"Accept-Encoding": "identity"})
    try:
        response = build_opener(NoRedirect()).open(req, timeout=30)
    except HTTPError as exc:
        if exc.code not in {301, 302, 303, 307, 308}:
            raise
        response = exc
    with response:
        h = response.headers
        oid = h.get("X-Linked-Etag", "").strip('"')
        if oid != obj["lfs_sha256"] or h.get("X-Repo-Commit") != QA_REV or h.get("X-Linked-Size") != str(obj["bytes"]):
            raise ValueError("Official shard pointer does not match the fixed revision, digest and length")


def fill_column(image, url, obj, meta, group_no, colname, footer_start):
    group = meta.row_group(group_no)
    cols = [group.column(i) for i in range(group.num_columns) if group.column(i).path_in_schema == colname]
    if len(cols) != 1 or colname not in {"query_id", "answer"}:
        raise ValueError("Unexpected projected column")
    col = cols[0]
    offset = min(p for p in (col.dictionary_page_offset, col.data_page_offset) if p is not None)
    length = col.total_compressed_size
    if offset < 4 or offset + length > footer_start:
        raise ValueError("Invalid authorized column range")
    data = get_range(url, offset, length, obj["bytes"])
    image[offset:offset + length] = data
    return {"row_group_index": group_no, "column": colname, "start": offset, "bytes": length, "sha256": checksum(data)}


def select_cells(image, targets, field):
    import pyarrow as pa
    import pyarrow.parquet as pq

    selected = {}
    with pa.BufferReader(image) as reader:
        file = pq.ParquetFile(reader)
        for group, rows in targets.items():
            col = file.read_row_group(group, columns=[field], use_threads=False).column(field)
            for row in rows:
                selected[row["task_alias"]] = col[row["row_in_group"]].as_py()
    return selected


def decode_authorized_answer(value, key):
    try:
        payload = base64.b64decode(value, validate=True)
        raw = bytes(b ^ key[i % len(key)] for i, b in enumerate(payload))
        answer = raw.decode("utf-8")
    except (ValueError, UnicodeError, TypeError):
        raise ValueError("Invalid authorized answer encoding") from None
    if not answer.strip():
        raise ValueError("Missing calibrated answer")
    return answer, checksum(raw)


def project_shard(obj, rows, key):
    import pyarrow.parquet as pq

    size = obj["bytes"]
    # The Hub issues a case-normalizing 307 before returning LFS pointer headers.
    owner, name = QA.split("/")
    url = f"https://huggingface.co/datasets/{owner}/{name.lower()}/resolve/{QA_REV}/{obj['path']}"
    verify_shard_pointer(url, obj)
    trailer = get_range(url, size - 8, 8, size)
    if trailer[4:] != b"PAR1":
        raise ValueError("Invalid Parquet trailer")
    length = struct.unpack("<I", trailer[:4])[0]
    start = size - length - 8
    footer = get_range(url, start, length, size) + trailer
    meta = pq.read_metadata(io.BytesIO(b"PAR1" + footer))
    targets = defaultdict(list)
    for r in rows:
        g, i = r["row_group_index"], r["row_in_group"]
        if (r["shard_lfs_sha256"] != obj["lfs_sha256"] or not 0 <= g < meta.num_row_groups
                or not 0 <= i < meta.row_group(g).num_rows
                or r["row_index"] != sum(meta.row_group(x).num_rows for x in range(g)) + i):
            raise ValueError("Invalid authorized reference address")
        targets[g].append(r)
    ranges, packets = [], {}
    with mmap.mmap(-1, size) as image:
        image[:4] = b"PAR1"
        image[start:] = footer
        for group in sorted(targets):
            ranges.append(fill_column(image, url, obj, meta, group, "query_id", start))
        ids = select_cells(image, targets, "query_id")
        for r in rows:
            native = ids[r["task_alias"]]
            if (not isinstance(native, str) or not re.fullmatch(r"0|[1-9][0-9]*", native)
                    or checksum(ID_PREFIX + native.encode("ascii")) != r["official_query_id_sha256"]):
                raise ValueError("Pinned answer address does not match the official query identifier")
        for group in sorted(targets):
            ranges.append(fill_column(image, url, obj, meta, group, "answer", start))
        cells = select_cells(image, targets, "answer")
        for r in rows:
            alias = r["task_alias"]
            answer, digest = decode_authorized_answer(cells.pop(alias), key)
            packets[alias] = {"task_alias": alias, "official_query_id_sha256": r["official_query_id_sha256"],
                              "answer": answer, "answer_sha256": digest}
        if cells:
            raise ValueError("Extra reference cells selected")
    receipt = {**obj, "footer_and_trailer_sha256": checksum(footer), "ranges": ranges,
               "verified_calibration_rows": len(rows)}
    return packets, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design-sha256", required=True)
    args = parser.parse_args()
    design_path = ROOT / "design.lock.json"
    if not re.fullmatch("[0-9a-f]{64}", args.design_sha256) or checksum(design_path.read_bytes()) != args.design_sha256:
        raise ValueError("Frozen v73 design hash required")
    rows = json.loads((V72 / ADDRESS).read_bytes())["rows"]
    if [r["task_alias"] for r in rows] != [f"bcp_cal{i:03}" for i in range(1, 25)]:
        raise ValueError("Expected all 24 frozen calibration addresses in order")
    if len({r["official_query_id_sha256"] for r in rows}) != 24 or len({(r["shard_path"],r["row_index"]) for r in rows}) != 24:
        raise ValueError("Repeated calibration identity/address")
    qa = json.loads((V72 / "reference_metadata.json").read_bytes())["questions_and_reference_answers"]
    if (qa["repo"], qa["revision"], qa["private"], qa["gated"]) != (QA, QA_REV, False, False):
        raise ValueError("Unexpected reference release")
    shards = {s["path"]: s for s in qa["files"]}
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["shard_path"]].append(r)
    os.umask(0o077)
    root = ROOT / "reference"
    private_dir(root)
    private_dir(root / "packets")
    key = public_query_transform_key()
    with ThreadPoolExecutor(max_workers=len(grouped)) as pool:
        futures = [pool.submit(project_shard, shards[s], group, key) for s, group in sorted(grouped.items())]
        results = [f.result() for f in futures]
    packets = {k:v for p,_ in results for k,v in p.items()}
    if set(packets) != {r["task_alias"] for r in rows}:
        raise ValueError("Incomplete or extra reference output")
    manifest = {"lane": "official_reference", "design_sha256": args.design_sha256, "upstream_pins": PINS,
                "official_repo": QA, "official_revision": QA_REV, "author_transform_git_blob_sha1": TRANSFORM_BLOB,
                "index_base": 0, "selected_columns": ["query_id", "answer"], "decoded_answer_rows": len(packets),
                "shard_receipts": [rc for _,rc in results], "rows": []}
    for row in rows:
        alias = row["task_alias"]
        packet = packets.pop(alias)
        private_dir(root / "packets" / alias)
        rel = f"packets/{alias}/G1.json"
        raw = json_bytes(packet)
        private_write(root / rel, raw)
        manifest["rows"].append({**row, "packet": rel, "packet_sha256": checksum(raw), "answer_sha256": packet["answer_sha256"]})
    body = json_bytes(manifest)
    private_write(root / "manifest.json", body)
    print(f"Verified private calibration packets: {len(rows)}; manifest SHA-256 {checksum(body)}")


if __name__ == "__main__":
    main()
