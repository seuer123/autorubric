#!/usr/bin/env python3
"""Acquire the five v70 objects as opaque, digest-verified bytes."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import fcntl
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import stat
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


REVISION = "7aa8ee663ae4d7a7561cbc97a7fea95bc522dfbc"
REPOSITORY = "TokenWasteGroup/DynamicMCPBench"
SOURCE = f"https://huggingface.co/datasets/{REPOSITORY}/resolve/{REVISION}"
PIN = Path(__file__).resolve().parents[2] / "scale_v69_dev/source_feasibility/dynamic_archive_pin.json"
CACHE = Path.home() / "Library/Caches/autorubric/dynamic_mcpbench" / REVISION
CANDIDATES = "leaderboard_api/candidate_traces"
CHUNK_BYTES = 1024 * 1024
READ_TIMEOUT_SECONDS = 25
DOWNLOAD_DEADLINE_SECONDS = 900
MAX_ATTEMPTS = 4


@dataclass(frozen=True)
class Object:
    name: str
    source_path: str
    size: int
    digest: str

    @property
    def algorithm(self):
        return "sha256" if len(self.digest) == 64 else "git_blob_sha1"

    def receipt(self):
        return {
            "cache_file": self.name,
            "source_path": self.source_path,
            "revision": REVISION,
            "bytes": self.size,
            "algorithm": self.algorithm,
            "digest": self.digest,
        }


ROLES = ("Q1", "S1", "S2", "S3")


def pinned_objects():
    pin_bytes = PIN.read_bytes()
    pin = json.loads(pin_bytes)
    if pin["repository"] != REPOSITORY or pin["revision"] != REVISION:
        raise ValueError("unexpected upstream archive pin")
    roles = pin["rows"]
    if set(roles) != set(ROLES) or len({row["developer"] for row in roles.values()}) != len(ROLES):
        raise ValueError("upstream pin must contain the four independent roles")
    specs = pin["source_companions"]["specs.jsonl"]
    if specs["path"] != "specs.jsonl":
        raise ValueError("unexpected upstream specs path")
    selected = [("specs.jsonl", specs)]
    for role in ROLES:
        row = roles[role]
        model = row["model"]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", model):
            raise ValueError("invalid pinned model name")
        if row["path"] != f"{CANDIDATES}/{model}.jsonl":
            raise ValueError("upstream role must point to a public candidate trace")
        selected.append((f"{role}.jsonl", row))
    items = []
    for name, row in selected:
        size = row["bytes"]
        lfs = row["lfs_sha256"]
        digest = row["git_oid"] if lfs is None else lfs
        digest_length = 40 if lfs is None else 64
        if type(size) is not int or size <= 0 or not re.fullmatch(rf"[0-9a-f]{{{digest_length}}}", digest):
            raise ValueError(f"invalid size or digest for {name}")
        items.append(Object(name, row["path"], size, digest))
    return items, hashlib.sha256(pin_bytes).hexdigest()


class DownloadError(Exception):
    """A response could not be safely used for this pinned object."""


def private_file(path, flags):
    fd = os.open(path, flags | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise DownloadError("cache entry must be a private ordinary file")
        os.fchmod(fd, 0o600)
        return fd
    except BaseException:
        os.close(fd)
        raise


def verify(path, item):
    try:
        fd = private_file(path, os.O_RDONLY)
    except FileNotFoundError:
        return False
    with os.fdopen(fd, "rb") as source:
        if os.fstat(source.fileno()).st_size != item.size:
            return False
        digest = hashlib.sha256() if item.algorithm == "sha256" else hashlib.sha1(usedforsecurity=False)
        if item.algorithm == "git_blob_sha1":
            digest.update(f"blob {item.size}\0".encode("ascii"))
        for chunk in iter(lambda: source.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest() == item.digest


def transfer(item, target, deadline):
    fd = private_file(target, os.O_RDWR | os.O_CREAT)
    with os.fdopen(fd, "r+b") as output:
        start = output.seek(0, os.SEEK_END)
        if start >= item.size:
            output.seek(0)
            output.truncate()
            start = 0
        headers = {"Accept-Encoding": "identity", "User-Agent": "autorubric-static-source-audit/1"}
        if start:
            headers["Range"] = f"bytes={start}-"
        request = Request(f"{SOURCE}/{item.source_path}", headers=headers)
        try:
            response = urlopen(request, timeout=READ_TIMEOUT_SECONDS)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            if status == 416 and start:
                output.seek(0)
                output.truncate()
            raise DownloadError(f"HTTP {status}") from None
        with response:
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise DownloadError("non-identity content encoding")
            if response.status == 200:
                start = 0
                output.seek(0)
                output.truncate()
            elif response.status == 206:
                expected_range = f"bytes {start}-{item.size - 1}/{item.size}"
                if response.headers.get("Content-Range") != expected_range:
                    raise DownloadError("unexpected range response")
            else:
                raise DownloadError(f"unexpected HTTP status {response.status}")
            remaining = item.size - start
            length = response.headers.get("Content-Length")
            if length is not None and length != str(remaining):
                raise DownloadError("unexpected content length")
            while remaining:
                if time.monotonic() >= deadline:
                    raise DownloadError("download deadline exceeded")
                chunk = response.read(min(CHUNK_BYTES, remaining))
                if not chunk:
                    raise DownloadError("response ended before pinned length")
                output.write(chunk)
                remaining -= len(chunk)
            if response.read(1):
                raise DownloadError("response exceeded pinned length")
        output.flush()
        os.fsync(output.fileno())


def acquire(item, cache, verify_only):
    path = cache / item.name
    partial = cache / f".{item.name}.part"
    if verify(path, item):
        return item.receipt()
    if verify_only:
        raise DownloadError("absent or invalid cached object")
    deadline = time.monotonic() + DOWNLOAD_DEADLINE_SECONDS
    last_failure = "invalid digest"
    for attempt in range(MAX_ATTEMPTS):
        try:
            if not verify(partial, item):
                transfer(item, partial, deadline)
            if verify(partial, item):
                os.replace(partial, path)
                return item.receipt()
            partial.unlink()
            last_failure = "invalid digest"
        except (OSError, HTTPException, DownloadError) as exc:
            last_failure = str(exc) if isinstance(exc, DownloadError) else type(exc).__name__
        if attempt == MAX_ATTEMPTS - 1 or time.monotonic() >= deadline:
            break
        time.sleep(2 ** attempt)
    raise DownloadError(last_failure)


def locked_acquire(item, cache, verify_only):
    lock_path = cache / f".{item.name}.lock"
    with os.fdopen(private_file(lock_path, os.O_RDWR | os.O_CREAT), "rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DownloadError("another acquisition is using this object") from None
        return acquire(item, cache, verify_only)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--only", choices=("specs", *ROLES), help="normally all five objects are processed")
    args = parser.parse_args()
    objects, pin_sha256 = pinned_objects()
    if args.only:
        objects = [item for item in objects if item.name == f"{args.only}.jsonl"]
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = CACHE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        parser.exit(1, "Cache must be a locally owned directory.\n")
    CACHE.chmod(0o700)
    failures = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {pool.submit(locked_acquire, item, CACHE, args.verify_only): item for item in objects}
        for future in as_completed(jobs):
            item = jobs[future]
            try:
                receipt = future.result()
            except (DownloadError, OSError) as exc:
                failures += 1
                reason = str(exc) if isinstance(exc, DownloadError) else type(exc).__name__
                print(json.dumps({"cache_file": item.name, "error": reason}), flush=True)
            else:
                print(json.dumps({**receipt, "pin_sha256": pin_sha256}), flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
