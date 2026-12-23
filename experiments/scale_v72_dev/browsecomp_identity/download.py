#!/usr/bin/env python3
"""Download the four frozen BrowseComp-Plus role archives as opaque bytes."""

from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import fcntl
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import stat
from tempfile import NamedTemporaryFile
from threading import Lock
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
PIN = HERE.parents[1] / "scale_v71_dev/browsecomp_report_reserve/manifest.json"
PIN_SHA256 = "2a5046ad224f6d1ffb20e810d3a054a9bdd4cc89357930c08c6d24eee66bf379"
CACHE_ROOT = Path.home() / "Library/Caches/autorubric/browsecomp_report"
RECEIPTS = HERE / "download_receipts.json"
EXPECTED_SLOTS = {"S1", "S2", "S3", "Q1"}
PART_BYTES = 24 * 1024 * 1024
BUFFER_BYTES = 1024 * 1024
MAX_ATTEMPTS = 6
READ_TIMEOUT = 30
RANGE_DEADLINE = 1800


class DownloadError(Exception):
    """A cache object, frozen publication pin or response failed validation."""


class RetryableDownloadError(DownloadError):
    def __init__(self, reason, delay=0):
        super().__init__(reason)
        self.delay = delay


class Traffic:
    def __init__(self):
        self.lock = Lock()
        self.resume_at = 0.0
        self.failure = None

    def before_request(self, deadline):
        while True:
            with self.lock:
                if self.failure:
                    raise DownloadError(self.failure)
                wait = self.resume_at - time.monotonic()
            if wait <= 0:
                return
            if time.monotonic() + wait >= deadline:
                raise DownloadError("publisher pause exceeds the range deadline")
            time.sleep(wait)

    def pause(self, seconds):
        with self.lock:
            self.resume_at = max(self.resume_at, time.monotonic() + seconds)

    def stop(self, reason):
        with self.lock:
            self.failure = reason


def retry_after(value):
    if value is None:
        return 10
    if value.isdecimal():
        return int(value)
    try:
        return max(0, parsedate_to_datetime(value).timestamp() - time.time())
    except (ValueError, TypeError, OverflowError):
        return 10


@dataclass(frozen=True)
class Archive:
    slot: str
    source_path: str
    size: int
    sha256: str
    url: str

    @property
    def filename(self):
        return f"{self.slot}.jsonl"

    @property
    def ranges(self):
        return tuple((start, min(start + PART_BYTES, self.size)) for start in range(0, self.size, PART_BYTES))

    def receipt(self):
        return {"slot": self.slot, "cache_file": self.filename, "source_path": self.source_path,
                "bytes": self.size, "lfs_sha256": self.sha256}


def pinned_archives():
    raw = PIN.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN_SHA256:
        raise DownloadError("v71 role manifest differs from its frozen digest")
    manifest = json.loads(raw)
    revision, repo = manifest["revision"], manifest["repository"]
    roles = manifest["roles"]
    if (not re.fullmatch(r"[a-f0-9]{40}", revision)
            or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo)
            or set(roles) != EXPECTED_SLOTS or len({row["developer"] for row in roles.values()}) != len(roles)):
        raise DownloadError("invalid revision or role roster")
    archives = []
    for slot, row in roles.items():
        run, path = row["publisher_run_id"], row["path"]
        length, digest = row["bytes"], row["lfs_sha256"]
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run) or path != f"{run}/predictions.jsonl"
                or type(length) is not int or length <= 0 or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise DownloadError("invalid pinned archive object")
        url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{path}"
        archives.append(Archive(slot, path, length, digest, url))
    if len({archive.source_path for archive in archives}) != len(archives):
        raise DownloadError("source roles must have distinct archives")
    return revision, sorted(archives, key=lambda archive: (archive.size, archive.slot))


def private_directory(path):
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise DownloadError("cache path is not a locally owned directory")
    path.chmod(0o700)


def private_open(path, flags):
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise DownloadError("cache object is not a private ordinary file")
        return fd
    except BaseException:
        os.close(fd)
        raise


def verified(path, item):
    try:
        fd = private_open(path, os.O_RDONLY)
    except FileNotFoundError:
        return False
    with os.fdopen(fd, "rb") as source:
        return (os.fstat(source.fileno()).st_size == item.size
                and hashlib.file_digest(source, "sha256").hexdigest() == item.sha256)


def parts_dir(cache, item):
    return cache / f".{item.slot}.{item.sha256[:16]}.{PART_BYTES}.parts"


def part_path(directory, start, stop):
    return directory / f"{start:012d}-{stop:012d}.part"


def open_range(item, start, stop, traffic, deadline):
    traffic.before_request(deadline)
    request = Request(item.url, headers={"Accept-Encoding": "identity", "Range": f"bytes={start}-{stop - 1}",
                                         "User-Agent": "autorubric-static-archive/1"})
    try:
        return urlopen(request, timeout=READ_TIMEOUT)
    except HTTPError as error:
        status = error.code
        retry = error.headers.get("Retry-After")
        error.close()
        if status in {401, 403}:
            traffic.stop(f"publisher denied archive access (HTTP {status})")
        if status == 429 or (status == 503 and retry is not None):
            delay = retry_after(retry)
            if delay > 60:
                traffic.stop("publisher deferred further requests")
                raise DownloadError("publisher deferred further requests") from None
            traffic.pause(delay)
            raise RetryableDownloadError(f"HTTP {status}", delay) from None
        if status in {408, 500, 502, 503, 504}:
            raise RetryableDownloadError(f"HTTP {status}") from None
        raise DownloadError(f"HTTP {status}") from None


def receive_range(item, output, start, stop, traffic, deadline):
    total = stop - start
    with open_range(item, start, stop, traffic, deadline) as response:
        expected_range = f"bytes {start}-{stop - 1}/{item.size}"
        if response.status != 206 or response.headers.get("Content-Range") != expected_range:
            raise DownloadError("publisher did not honor the bounded range")
        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise DownloadError("publisher returned a non-identity encoding")
        if response.headers.get("Content-Length", str(total)) != str(total):
            raise DownloadError("publisher returned the wrong range length")
        remaining = total
        while remaining:
            if time.monotonic() >= deadline:
                raise DownloadError("range deadline exceeded")
            chunk = response.read1(min(BUFFER_BYTES, remaining))
            if not chunk:
                raise RetryableDownloadError("range response ended early")
            output.write(chunk)
            remaining -= len(chunk)
        if response.read(1):
            raise DownloadError("publisher returned bytes beyond the requested range")


def acquire_part(item, directory, start, stop, traffic):
    size = stop - start
    fd = private_open(part_path(directory, start, stop), os.O_RDWR | os.O_CREAT)
    with os.fdopen(fd, "r+b") as output:
        existing = output.seek(0, os.SEEK_END)
        if existing > size:
            output.seek(0)
            output.truncate()
            existing = 0
        attempts = 0
        deadline = time.monotonic() + RANGE_DEADLINE
        while output.tell() < size:
            attempts += 1
            try:
                receive_range(item, output, start + output.tell(), stop, traffic, deadline)
            except (OSError, HTTPException, RetryableDownloadError) as error:
                if attempts >= MAX_ATTEMPTS or time.monotonic() >= deadline:
                    reason = str(error) if isinstance(error, RetryableDownloadError) else type(error).__name__
                    raise DownloadError(f"range retry limit reached ({reason})") from None
                delay = max(min(2 ** (attempts - 1), 16), getattr(error, "delay", 0))
                time.sleep(delay)
        if output.tell() != size:
            raise DownloadError("local range exceeds its expected length")
        output.flush()
        os.fsync(output.fileno())
    return {"resumed_bytes": existing, "received_bytes": size - existing, "requests": attempts}


def publish(item, directory, destination):
    digest = hashlib.sha256()
    length = 0
    with NamedTemporaryFile(dir=destination.parent, prefix=f".{item.slot}.assembly-", delete=False) as target:
        temporary = Path(target.name)
        try:
            for start, stop in item.ranges:
                fd = private_open(part_path(directory, start, stop), os.O_RDONLY)
                with os.fdopen(fd, "rb") as source:
                    if os.fstat(source.fileno()).st_size != stop - start:
                        raise DownloadError("a local range has the wrong length")
                    while chunk := source.read(BUFFER_BYTES):
                        digest.update(chunk)
                        length += len(chunk)
                        target.write(chunk)
            if length != item.size or digest.hexdigest() != item.sha256:
                directory.rename(directory.with_name(f"{directory.name}.invalid-{time.time_ns()}"))
                raise DownloadError("assembled archive digest mismatch; partials quarantined")
            target.flush()
            os.fsync(target.fileno())
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    shutil.rmtree(directory)


def save_receipts(revision, workers, rows):
    totals = {key: sum(row["transport"][key] for row in rows) for key in ("resumed_bytes", "received_bytes", "requests")}
    report = {"schema": "browsecomp_plus_private_transport_v1", "revision": revision, "pin_sha256": PIN_SHA256,
              "archives": sorted(rows, key=lambda row: row["slot"]), "verified_role_count": len(rows),
              "verified_bytes": sum(row["bytes"] for row in rows), "transport": {**totals, "part_bytes": PART_BYTES,
                  "worker_limit": workers, "range_retry_limit": MAX_ATTEMPTS, "range_deadline_seconds": RANGE_DEADLINE,
                  "range_protocol": "HTTP 206", "requests_measured_in": "final_resume_invocation"},
              "trajectory_rows_read": 0, "query_rows_read": 0, "gold_rows_read": 0}
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=HERE, prefix=".transport-", delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(report, file, indent=2, sort_keys=True)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
            os.replace(temporary, RECEIPTS)
        finally:
            temporary.unlink(missing_ok=True)


def download(cache, archives, workers, verify_only):
    ready, pending = [], []
    failure_count = 0
    for item in archives:
        if verified(cache / item.filename, item):
            row = {**item.receipt(), "transport": {"cache_hit": True, "resumed_bytes": 0, "received_bytes": 0, "requests": 0}}
            ready.append(row)
            print(json.dumps(row, sort_keys=True), flush=True)
        elif verify_only:
            failure_count += 1
            print(json.dumps({"slot": item.slot, "error": "missing or invalid archive"}), flush=True)
        else:
            directory = parts_dir(cache, item)
            private_directory(directory)
            pending.append(item)
    if failure_count or not pending:
        return ready, failure_count
    counts = defaultdict(int)
    transport = defaultdict(lambda: {"cache_hit": False, "resumed_bytes": 0, "received_bytes": 0, "requests": 0})
    failed_slots = set()
    traffic = Traffic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {}
        for index in range(max(len(item.ranges) for item in pending)):
            for item in pending:
                if index < len(item.ranges):
                    job = pool.submit(acquire_part, item, parts_dir(cache, item), *item.ranges[index], traffic)
                    jobs[job] = item
        for job in as_completed(jobs):
            item = jobs[job]
            try:
                result = job.result()
                counts[item.slot] += 1
                for key, value in result.items():
                    transport[item.slot][key] += value
                if counts[item.slot] != len(item.ranges):
                    continue
                publish(item, parts_dir(cache, item), cache / item.filename)
                row = {**item.receipt(), "transport": transport[item.slot]}
                ready.append(row)
                print(json.dumps(row, sort_keys=True), flush=True)
            except (DownloadError, OSError) as error:
                if item.slot not in failed_slots:
                    failed_slots.add(item.slot)
                    detail = str(error) if isinstance(error, DownloadError) else type(error).__name__
                    print(json.dumps({"slot": item.slot, "error": detail}), flush=True)
    return ready, len(failed_slots)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 25), default=16, metavar="1–24")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        revision, archives = pinned_archives()
        cache = CACHE_ROOT / revision
        private_directory(cache)
        with os.fdopen(private_open(cache / ".download.lock", os.O_RDWR | os.O_CREAT), "rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise DownloadError("another process is using this archive cache") from None
            rows, failed = download(cache, archives, args.workers, args.verify_only)
            if len(rows) == len(archives) and not args.verify_only and (not RECEIPTS.exists() or any(
                    not row["transport"]["cache_hit"] for row in rows)):
                save_receipts(revision, args.workers, rows)
    except (DownloadError, OSError, ValueError, KeyError) as error:
        detail = str(error) if isinstance(error, DownloadError) else type(error).__name__
        parser.exit(1, f"Archive verification failed: {detail}\n")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
