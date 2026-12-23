"""Hash only the two permitted official columns, without storing decoded questions."""
import argparse
import ast
import base64
import concurrent.futures
import hashlib
import io
import json
import mmap
import os
from pathlib import Path
import re
import struct
import tempfile

from reference_pin import GIT, GIT_REV, ID_PREFIX, QA, QA_REV, fetch, get_range, git_blob_sha1

ROOT = Path(__file__).resolve().parent
REFERENCE_SHA = "b95b7e8767fa05bae9779203f8346a766845b2b8bb0877b29575ac6782e8b8a8"
IDS_SHA = "d4310e5deff7ce5e0a5d8492a48540426a98b30e829d659c697844e8ec5bacdf"
TRANSFORM = "scripts_build_index/decrypt_dataset.py"
TRANSFORM_BLOB = "6a895dd027b8024119a14149fd633d5592c46d9a"
COLUMNS = ("query_id", "query")


def local_object(name, expected):
    data = (ROOT / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed upstream pin: {name}")
    return json.loads(data)


def public_query_transform_key():
    url = f"https://raw.githubusercontent.com/{GIT}/{GIT_REV}/{TRANSFORM}"
    code = fetch(url)
    if git_blob_sha1(code) != TRANSFORM_BLOB:
        raise ValueError("Official transform source hash mismatch")
    matches = [n for n in ast.parse(code).body if isinstance(n, ast.Assign)
               and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
               and n.targets[0].id == "DEFAULT_CANARY"]
    if len(matches) != 1 or not isinstance(matches[0].value, ast.Constant) or not isinstance(matches[0].value.value, str):
        raise ValueError("Missing published transform constant")
    return hashlib.sha256(matches[0].value.value.encode("utf-8")).digest()


def hash_query(query_id, ciphertext, key):
    if not isinstance(query_id, str) or not re.fullmatch(r"0|[1-9][0-9]*", query_id):
        raise ValueError("Invalid native ID")
    try:
        encoded = base64.b64decode(ciphertext, validate=True)
        source = bytes(b ^ key[n % len(key)] for n, b in enumerate(encoded))
        text = source.decode("utf-8", errors="strict")
    except (UnicodeError, ValueError, TypeError):
        raise ValueError("Invalid official question encoding") from None
    if not text.strip():
        raise ValueError("Empty official question")
    return {"query_id_sha256": hashlib.sha256(ID_PREFIX + query_id.encode("ascii")).hexdigest(),
            "question_sha256": hashlib.sha256(source).hexdigest(),
            "question_stripped_sha256": hashlib.sha256(text.strip().encode("utf-8")).hexdigest()}


def hashed_rows(image, key):
    import pyarrow as pa
    import pyarrow.parquet as pq

    result = []
    with pa.BufferReader(image) as reader:
        file = pq.ParquetFile(reader)
        for batch in file.iter_batches(batch_size=16, columns=list(COLUMNS), use_threads=False):
            if batch.schema.names != list(COLUMNS):
                raise ValueError("Unexpected projection")
            for i in range(batch.num_rows):
                result.append(hash_query(batch[0][i].as_py(), batch[1][i].as_py(), key))
    return result


def project_shard(obj, key):
    import pyarrow.parquet as pq

    size = obj["bytes"]
    url = f"https://huggingface.co/datasets/{QA}/resolve/{QA_REV}/{obj['path']}"
    trailer = get_range(url, size - 8, 8, size)
    if trailer[4:] != b"PAR1":
        raise ValueError("Invalid Parquet trailer")
    length = struct.unpack("<I", trailer[:4])[0]
    start = size - 8 - length
    footer = get_range(url, start, length, size) + trailer
    meta = pq.read_metadata(io.BytesIO(b"PAR1" + footer))
    with mmap.mmap(-1, size) as image:
        image[:4] = b"PAR1"
        image[start:] = footer
        for n in range(meta.num_row_groups):
            group = meta.row_group(n)
            cols = [group.column(i) for i in range(group.num_columns) if group.column(i).path_in_schema in COLUMNS]
            if sorted(col.path_in_schema for col in cols) != sorted(COLUMNS):
                raise ValueError("Expected exactly the two authorized column paths")
            for col in cols:
                offset = min(x for x in (col.dictionary_page_offset, col.data_page_offset) if x is not None)
                end = offset + col.total_compressed_size
                if end > start:
                    raise ValueError("Invalid column byte range")
                image[offset:end] = get_range(url, offset, col.total_compressed_size, size)
        rows = hashed_rows(image, key)
    if len(rows) != meta.num_rows:
        raise ValueError("Wrong shard cardinality")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "official_question_map.json")
    args = parser.parse_args()
    refs = local_object("reference_metadata.json", REFERENCE_SHA)
    official = local_object("official_ids.json", IDS_SHA)
    data = refs["questions_and_reference_answers"]
    if (data["repo"], data["revision"], data["private"], data["gated"]) != (QA, QA_REV, False, False):
        raise ValueError("Unexpected source")
    key = public_query_transform_key()
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(data["files"])) as pool:
        shards = list(pool.map(lambda f: project_shard(f, key), data["files"]))
    if [len(x) for x in shards] != refs["reference_id_check"]["qa_rows_per_shard"]:
        raise ValueError("Changed shard composition")
    rows = sorted((r for shard in shards for r in shard), key=lambda r: r["query_id_sha256"])
    if [r["query_id_sha256"] for r in rows] != official["query_id_sha256"]:
        raise ValueError("Projected IDs differ from independently verified official IDs")
    obj = {"official_ids_sha256": IDS_SHA, "rows": rows,
           "provenance": {"official_reference_metadata_sha256": REFERENCE_SHA,
                          "source_repo": QA, "source_revision": QA_REV, "columns": list(COLUMNS),
                          "author_transform": f"https://github.com/{GIT}/blob/{GIT_REV}/{TRANSFORM}#L9-L20",
                          "author_transform_blob_sha1": TRANSFORM_BLOB,
                          "question_sha256_rule": "SHA-256 of the exact decoded UTF-8 bytes",
                          "question_stripped_sha256_rule": "SHA-256 of UTF-8 for decoded Python str.strip()",
                          "query_id_sha256_rule": official["scheme"],
                          "source_shard_counts": [len(x) for x in shards],
                          "distinct_question_sha256": len({x["question_sha256"] for x in rows}),
                          "distinct_question_stripped_sha256": len({x["question_stripped_sha256"] for x in rows}),
                          "rows_changed_by_strip": sum(x["question_sha256"] != x["question_stripped_sha256"] for x in rows)}}
    rendered = json.dumps(obj, sort_keys=True, indent=2) + "\n"
    if args.output.exists():
        if args.output.read_text(encoding="utf-8") != rendered:
            raise ValueError("Conflicting existing map")
    else:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.output.parent, delete=False) as out:
            out.write(rendered)
            staged = out.name
        os.replace(staged, args.output)
    print(f"Verified {len(rows)} query fingerprints; SHA-256 {hashlib.sha256(rendered.encode()).hexdigest()}")


if __name__ == "__main__":
    main()
