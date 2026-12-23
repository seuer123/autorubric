"""Restore the 2026-12-23 AutoRubric snapshot offline. Existing different files are preserved."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = ROOT / "handoff" / "archives"
TRAJ = ROOT / "experiments" / "trajectories_v1_20261214"
EVIDENCE_DIRS = ("astra_v3_20261220", "paired_v2_20261214", "reference_contrast_20261214",
                 "trajectories_v1_20261214")
UPSTREAM = "experiments/trajectories_v1_20261214/private/autorubric-local-14770-public.tar.gz"
PIN = "e038769c1f74c5ceb5f3fd3188e1133c0088e567652e2714ef7d00f554664c5a"

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe_path(root, raw):
    rel = PurePosixPath(raw)
    require(raw == rel.as_posix() and bool(rel.parts) and not rel.is_absolute()
            and not set(rel.parts).intersection({"..", ".", ".git"}) and "\\" not in raw
            and ":" not in raw, f"Unsafe relative path: {raw}")
    current = root
    for part in rel.parts:
        current = current / part
        require(not current.is_symlink(), f"Refusing symlink: {current}")
    require(current.resolve().is_relative_to(root.resolve()), f"Outside destination: {raw}")
    return current

def verify_parts(name, data, output=None):
    total = hashlib.sha256()
    length = 0
    for part in data["parts"]:
        require(part["path"].startswith(name + "/"), "Unexpected archive part name")
        f = safe_path(ARCHIVES, part["path"])
        d = hashlib.sha256()
        require(f.stat().st_size == part["size"], f"Size mismatch: {f}")
        with f.open("rb") as src:
            while buf := src.read(1024 * 1024):
                d.update(buf)
                length += len(buf)
                total.update(buf)
                if output is not None:
                    output.write(buf)
        require(d.hexdigest() == part["sha256"], f"Bad part: {f}")
    require(length == data["size"] and total.hexdigest() == data["sha256"],
            f"Invalid reconstructed file: {name}")
    print(f"[OK] {name}   {length:,} bytes   {len(data['parts'])} parts", flush=True)

def members(name, data):
    if name == "trajectories":
        require(data["target"] == UPSTREAM and data["sha256"] == PIN, "Different trajectory release")
        return None
    path = safe_path(ARCHIVES, data["files"])
    require(digest(path) == data["files_sha256"], f"Bad file list: {name}")
    items = read(path)
    require(len(items) == data["count"] and sum(s["bytes"] for s in items.values()) == data["expanded_size"],
            f"Unexpected original file count or size: {name}")
    return items

def read_response_records(names):
    """Read selected saved responses, even in a checkout with no expanded data."""
    wanted = set(names)
    data = read(ARCHIVES / "manifest.json")["sets"]["evidence"]
    index = members("evidence", data)
    records = {}
    prefix = "experiments/astra_v3_20261220/private/post/responses/"

    def accept(key, raw):
        expected = index[key]
        require(len(raw) == expected["bytes"] and
                hashlib.sha256(raw).hexdigest() == expected["sha256"], f"Response mismatch: {key}")
        records[key] = json.loads(raw)

    for key in sorted(wanted):
        require(key.startswith(prefix) and key.endswith(".json") and key in index,
                f"Unknown response: {key}")
        local = safe_path(ROOT, key)
        if local.exists():
            require(local.is_file() and local.stat().st_size == index[key]["bytes"],
                    f"Response mismatch: {key}")
            accept(key, local.read_bytes())

    missing = wanted.difference(records)
    if missing:
        # The evidence bundle is 28.7 MB. Inspect the few required records in memory.
        with io.BytesIO() as packed:
            verify_parts("evidence", data, packed)
            packed.seek(0)
            with tarfile.open(fileobj=packed, mode="r|gz") as archive:
                for entry in archive:
                    key = entry.name
                    if key not in missing:
                        continue
                    require(entry.isreg() and not entry.sparse and entry.size == index[key]["bytes"],
                            f"Unexpected response entry: {key}")
                    with archive.extractfile(entry) as stream:
                        accept(key, stream.read())
                    missing.remove(key)
                    if not missing:
                        break
        require(not missing, f"Missing response records: {sorted(missing)}")
    return records

def place(src, dest, sha):
    if dest.exists():
        require(dest.is_file() and digest(dest) == sha, f"Conflict: {dest}. Kept the local copy.")
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dest)
    except FileExistsError:
        raise ValueError(f"A file was added during restore: {dest}")
    except OSError:
        # A FAT volume, an external volume or a restricted Windows setup may lack hard links.
        with dest.open("xb") as out, src.open("rb") as inp:
            shutil.copyfileobj(inp, out)
        require(digest(dest) == sha, f"Copy mismatch: {dest}")
    return 1

def extract_files(path, name, files, work):
    permitted = (("materials/source-data/",) if name == "historical" else
                 tuple(f"experiments/{key}/private/" for key in EVIDENCE_DIRS))
    seen = set()
    staged = []
    with tarfile.open(path, "r|gz") as tf:
        for entry in tf:
            key = entry.name
            require(key.startswith(permitted) and key in files and key not in seen
                    and entry.isreg() and not entry.sparse, f"Unexpected member: {key}")
            seen.add(key)
            sz, sha = files[key]["bytes"], files[key]["sha256"]
            require(entry.size == sz, f"Unexpected size: {key}")
            dest = safe_path(ROOT, key)
            tmp = work / f"file-{len(seen)}"
            with tf.extractfile(entry) as inp, tmp.open("xb") as out:
                shutil.copyfileobj(inp, out)
            require(digest(tmp) == sha, f"File mismatch: {key}")
            if dest.exists():
                require(dest.is_file() and digest(dest) == sha, f"Conflict: {dest}. Kept the local copy.")
            staged.append((tmp, dest, sha))
    require(seen == set(files), f"Missing archive entries: {name}")
    count = sum(place(*args) for args in staged)
    print(f"[OK] {name}   {len(seen):,} files verified, {count:,} newly restored", flush=True)

def import_runs(path, data, work):
    target = safe_path(ROOT, UPSTREAM)
    place(path, target, data["sha256"])
    runs = safe_path(ROOT, "experiments/trajectories_v1_20261214/private/runs")
    if runs.exists():
        require(runs.is_dir() and all(x.is_file() and not x.is_symlink() for x in runs.iterdir()),
                "Unexpected non-file or symlink in the run directory")
    spec = importlib.util.spec_from_file_location("import_release", TRAJ / "import_release.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    require(mod.ARCHIVE == target and mod.HASH == PIN, "Importer and snapshot do not match")
    # Only the verification summary is written to ROOT by the original validator.
    mod.ROOT = work
    jobs = mod.ledger()
    mod.unpack(jobs)
    mod.validate(jobs)
    require(read(work / "verified.json") == read(TRAJ / "verified.json"), "Trajectory summary differs")
    print("[OK] 14,770 executions / 1,477 task instances / nine historical and one held-out each.", flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--verify", action="store_true", help="Check part sizes and hashes only (default)")
    action.add_argument("--core", action="store_true", help="Restore 14,770 trajectories and all main evidence")
    action.add_argument("--all", action="store_true", help="Also restore early experimental data")
    args = parser.parse_args()
    manifest = read(ARCHIVES / "manifest.json")
    require(manifest["version"] == 1, "Unsupported archive layout")
    for name in ("trajectories", "evidence", "historical"):
        if name == "historical" and args.core:
            continue
        data = manifest["sets"][name]
        files = members(name, data)
        if not (args.all or args.core):
            verify_parts(name, data)
            continue
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".restore-") as d:
            work = Path(d)
            path = work / "bundle"
            with path.open("xb") as out:
                verify_parts(name, data, out)
            if name == "trajectories":
                import_runs(path, data, work)
            else:
                extract_files(path, name, files, work)

if __name__ == "__main__":
    if sys.version_info < (3, 11):
        raise SystemExit("Python 3.11 or higher required. Python 3.13 is recommended.")
    sys.dont_write_bytecode = True
    try:
        main()
    except (OSError, ValueError, tarfile.TarError) as err:
        raise SystemExit(f"Restore stopped. No existing files were replaced. {err}")

