"""Prepare and verify only reader B's registered independent Query packets."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys


LANE = Path(__file__).resolve().parent
sys.path.insert(0, str(LANE.parent))
from shared_v62 import HERE, bindings, digest, fetch, project_role, read, registry, seal


def registered(expected_digest):
    lock = HERE / "registration.lock.json"
    if digest(lock) != expected_digest:
        raise ValueError("Reader B requires the authorized root registration hash")
    rows = registry()
    expected = [f"mx{number:02d}" for number in range(12, 23)]
    if len(rows) != 22 or [row["task"] for row in rows[11:22]] != expected:
        raise ValueError("Unexpected registered Reader B case list")
    return rows[11:22]


def acquire_item(row, cache):
    task = row["task"]
    source = row["roles"]["Q1"]
    raw_path = cache / f"{task}.json"
    if not raw_path.exists():
        seal(raw_path, fetch(task, source))
        raw_path.chmod(0o600)
    run = read(raw_path)
    assert run["git_blob"] == source["source_git_blob"] and run["source_bytes"] == source["source_bytes"]
    path = LANE / "packets" / f"{task}.json"
    seal(path, project_role(run, "query"))
    return {"task": task, "slot": "Q1", "packet": str(path.relative_to(LANE)), "packet_sha256": digest(path),
            "source_git_blob": run["git_blob"], "source_bytes": run["source_bytes"],
            "source_sha256": run["source_sha256"], **bindings(run)}


def verify(expected_digest):
    expected = {row["task"]: row["roles"]["Q1"] for row in registered(expected_digest)}
    lock = read(LANE / "material.lock.json")
    assert lock["registration_sha256"] == expected_digest
    for name, sha in lock["files"].items():
        path = (LANE / name).resolve()
        assert path.is_relative_to(LANE) and digest(path) == sha
    manifest = read(LANE / "manifest.json")
    assert manifest["registration_sha256"] == expected_digest
    assert len(manifest["rows"]) == len(expected) and set(row["task"] for row in manifest["rows"]) == set(expected)
    for row in manifest["rows"]:
        role = expected[row["task"]]
        assert row["slot"] == "Q1" and row["packet_sha256"] == lock["files"][row["packet"]]
        assert row["source_git_blob"] == role["source_git_blob"] and row["source_bytes"] == role["source_bytes"]
    print("Reader B verified the 11 independent Query packets.")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--registration-sha256", required=True)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        if args.cache is None or not args.cache.is_absolute():
            parser.error("--cache must be an absolute path to a private cache")
        tasks = registered(args.registration_sha256)
        args.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        if args.cache.is_symlink() or args.cache.stat().st_mode & 0o077:
            raise ValueError("Existing cache is not private")
        with ThreadPoolExecutor(max_workers=5) as pool:
            rows = list(pool.map(lambda row: acquire_item(row, args.cache), tasks))
        seal(LANE / "manifest.json", {"registration_sha256": args.registration_sha256, "rows": rows})
        files = ["acquire.py", "manifest.json", *(row["packet"] for row in rows)]
        seal(LANE / "material.lock.json", {"registration_sha256": args.registration_sha256,
                                          "files": {name: digest(LANE / name) for name in files}})
    verify(args.registration_sha256)


if __name__ == "__main__":
    main()
