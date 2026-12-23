"""Rebuild the official reference and query-ID inventory from pinned public objects.

Requires pyarrow. Only query_id pages are fetched from the official test split.
"""
import argparse
import concurrent.futures
import hashlib
import io
import json
import re
import struct
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

GIT_REV = "046949032b0328319cc9a02663a759ec601d9402"
QA_REV = "144cff8e35b5eaef7e526346aa60774a9deb941f"
CORPUS_REV = "b27b02bc3e45511b8b82a13e6f90ce761df726f6"
GIT = "texttron/BrowseComp-Plus"
QA = "Tevatron/BrowseComp-Plus"
CORPUS = "Tevatron/browsecomp-plus-corpus"
ID_PREFIX = b"browsecomp_plus_v1\0"
QRELS = ("topics-qrels/qrel_evidence.txt", "topics-qrels/qrel_golds.txt")


def fetch(url, headers=None, *, expected_range=None):
    req = Request(url, headers={"User-Agent": "BrowseComp-reference-metadata", **(headers or {})})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as response:
                if expected_range is not None:
                    if response.status != 206 or response.headers.get("Content-Range") != expected_range:
                        raise ValueError("Server did not honor the exact requested byte range")
                return response.read()
        except (HTTPError, URLError, TimeoutError) as exc:
            if attempt == 2 or isinstance(exc, HTTPError) and exc.code not in {408, 429, 500, 502, 503, 504}:
                raise
            time.sleep(1 + attempt)


def git_blob_sha1(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def pinned_dataset(repo, rev):
    api = f"https://huggingface.co/api/datasets/{repo}"
    card = json.loads(fetch(f"{api}/revision/{rev}"))
    if card["sha"] != rev or card["private"] or card["gated"] is not False:
        raise ValueError(f"Public revision/access mismatch for {repo}")
    listing = json.loads(fetch(f"{api}/tree/{rev}/data"))
    files = [{"path": x["path"], "bytes": x["size"], "git_blob_sha1": x["oid"],
              "lfs_sha256": x["lfs"]["oid"]} for x in listing if x["path"].endswith(".parquet")]
    schema = card["cardData"]["dataset_info"]
    return {"repo": repo, "revision": rev, "metadata_url": f"{api}/revision/{rev}",
            "tree_url": f"{api}/tree/{rev}/data", "card_url": f"https://huggingface.co/datasets/{repo}/blob/{rev}/README.md",
            "gated": card["gated"], "private": card["private"], "declared_license": card["cardData"]["license"],
            "schema": schema["features"], "splits": schema["splits"], "files": sorted(files, key=lambda x: x["path"])}


def get_range(url, start, length, size):
    if not 0 < length <= 4_000_000 or not 0 <= start <= size - length:
        raise ValueError("Parquet metadata or identity page lies outside the bounded read policy")
    end = start + length - 1
    data = fetch(f"{url}?download=true&identity_slice={start}-{end}", {"Range": f"bytes={start}-{end}",
                 "Accept-Encoding": "identity"}, expected_range=f"bytes {start}-{end}/{size}")
    if len(data) != length:
        raise ValueError("Incomplete Parquet range")
    return data


def identity_rows(obj):
    import pyarrow.parquet as pq

    size = obj["bytes"]
    url = f"https://huggingface.co/datasets/{QA}/resolve/{QA_REV}/{obj['path']}"
    trailer = get_range(url, size - 8, 8, size)
    if trailer[4:] != b"PAR1":
        raise ValueError("Invalid Parquet trailer")
    length = struct.unpack("<I", trailer[:4])[0]
    start = size - length - 8
    footer = get_range(url, start, length, size) + trailer
    meta = pq.read_metadata(io.BytesIO(b"PAR1" + footer))
    with tempfile.TemporaryFile() as sparse:
        sparse.write(b"PAR1")
        sparse.seek(start)
        sparse.write(footer)
        for n in range(meta.num_row_groups):
            group = meta.row_group(n)
            cols = [group.column(i) for i in range(group.num_columns) if group.column(i).path_in_schema == "query_id"]
            if len(cols) != 1:
                raise ValueError("Missing unique query_id column")
            col = cols[0]
            offset = min(p for p in (col.dictionary_page_offset, col.data_page_offset) if p is not None)
            if offset + col.total_compressed_size > start:
                raise ValueError("Invalid query_id column offsets")
            sparse.seek(offset)
            sparse.write(get_range(url, offset, col.total_compressed_size, size))
        sparse.seek(0)
        values = pq.ParquetFile(sparse).read(columns=["query_id"], use_threads=False).column("query_id").to_pylist()
    if len(values) != meta.num_rows or not all(isinstance(v, str) and re.fullmatch(r"(?:0|[1-9][0-9]*)", v) for v in values):
        raise ValueError("Unexpected query identity format")
    return values


def build():
    sha = f"https://api.github.com/repos/{GIT}/git/trees/{GIT_REV}?recursive=1"
    listing = json.loads(fetch(sha))
    if listing.get("truncated"):
        raise ValueError("Incomplete official Git tree")
    keep = {*QRELS, "LICENSE", "README.md", "scripts_build_index/decrypt_dataset.py"}
    blobs = {x["path"]: {"git_blob_sha1": x["sha"], "bytes": x["size"]} for x in listing["tree"] if x["path"] in keep}
    if set(blobs) != keep:
        raise ValueError("Missing official Git reference")
    official_sets = []
    for name in QRELS:
        raw = fetch(f"https://raw.githubusercontent.com/{GIT}/{GIT_REV}/{name}")
        if git_blob_sha1(raw) != blobs[name]["git_blob_sha1"] or len(raw) != blobs[name]["bytes"]:
            raise ValueError("Git object mismatch")
        ids = {line.partition(b" ")[0].decode("ascii") for line in raw.splitlines() if line}
        if not all(re.fullmatch(r"(?:0|[1-9][0-9]*)", x) for x in ids):
            raise ValueError("Non-canonical qrel ID")
        blobs[name]["unique_query_ids"] = len(ids)
        official_sets.append(ids)
    qa, corpus = pinned_dataset(QA, QA_REV), pinned_dataset(CORPUS, CORPUS_REV)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        shards = list(pool.map(identity_rows, qa["files"]))
    ids = [x for shard in shards for x in shard]
    if len(ids) != qa["splits"][0]["num_examples"] or len(set(ids)) != len(ids) or any(s != set(ids) for s in official_sets):
        raise ValueError("ID mismatch across official sources")
    digests = sorted(hashlib.sha256(ID_PREFIX + x.encode("ascii")).hexdigest() for x in ids)
    alias = {"scheme": "sha256(browsecomp_plus_v1 + NUL + canonical ASCII query_id)",
             "count": len(ids), "query_id_sha256": digests}
    details = {"github": {"repo": GIT, "revision": GIT_REV, "tree_url": sha, "license": "MIT", "files": blobs},
               "questions_and_reference_answers": qa, "corpus": corpus,
               "reference_id_check": {"field": "query_id", "type": "canonical unsigned decimal string",
                                       "projection": "Parquet footer and query_id column pages only; qrel first field only",
                                       "qa_rows_per_shard": [len(s) for s in shards], "unique_ids": len(ids),
                                       "all_three_official_id_sets_equal": True, "question_or_answer_decoding": False,
                                       "question_sha256_available_without_decoding": False,
                                       "question_hash_reason": "The official obfuscated query is outside the plain-text hash domain. The official preparation script exempts query_id and builds TSV questions from the decoded row.",
                                       "corpus_text_read": False},
               "reference_scope": {"reference_answer_field": "answer", "question_field": "query",
                                   "reference_document_fields": ["gold_docs", "negative_docs", "evidence_docs"],
                                   "document_join_key": "docid", "code_join_key": "query_id",
                                   "qrels_evidence": QRELS[0], "qrels_gold_documents": QRELS[1]}}
    return details, alias


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    args = p.parse_args()
    details, ids = build()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, obj in (("reference_metadata.json", details), ("official_ids.json", ids)):
        path = args.output_dir / name
        rendered = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if path.exists() and path.read_text(encoding="utf-8") != rendered:
            raise ValueError(f"Conflicting prior snapshot {name}")
        if not path.exists():
            path.write_text(rendered, encoding="utf-8")
    print(f"Verified {ids['count']} official query IDs against both pinned qrel identities.")


if __name__ == "__main__":
    main()
