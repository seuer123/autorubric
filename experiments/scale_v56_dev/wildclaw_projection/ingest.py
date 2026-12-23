"""Cache only registered development events, with Support and Query kept apart."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from time import monotonic_ns


HERE = Path(__file__).resolve().parent
V55 = HERE.parents[1] / "scale_v55_dev" / "wildclaw_support"
REGISTRATION = "5ae12b5a2d3e1ad36dfb747bbe4ca1fa403ab2b9255b3139bde7fa3abcf1bd2f"
PLAN = "e9a15d8f479b4a80233df40db2117b8a3f21b3903bfaa2c267c4e1a98a9008bb"
LANES = {"support": ("S1", "S2", "S3", "S4"), "query": ("Q1",)}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def digest(data):
    return sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def seal(path, obj):
    data = canonical(obj) + b"\n"
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Frozen data mismatch for {path}")
        return
    with path.open("xb") as stream:
        stream.write(data)


def verify_sources():
    for filename, expected in read(V55 / "delivery.lock.json")["files"].items():
        if digest((V55 / filename).read_bytes()) != expected:
            raise ValueError(f"V55 material changed: {filename}")
    if digest((V55 / "registration.json").read_bytes()) != REGISTRATION:
        raise ValueError("Unexpected V55 registration")


def roster(lane):
    rows = read(V55 / "registration.json")["roles"]
    if lane == "query":
        document = (V55 / "query_feasibility_plan.json").read_bytes()
        assert digest(document) == PLAN
        assert json.loads(document)["roles"] == [{"task": r["task_id"], "query": r["roles"]["Q1"]} for r in rows]
    return [(r["task_id"], slot, r["roles"][slot]) for r in rows for slot in LANES[lane]]


def verify_rows(lane, collection):
    entries = roster(lane)
    assert set(collection) == set(t for t, _, _ in entries)
    for task, slot, registration in entries:
        assert set(collection[task]) == set(LANES[lane])
        row = collection[task][slot]
        assert row["git_blob"] == registration["blobId"] and row["source_bytes"] == registration["size"]
        assert all(ev["pos"] == i for i, ev in enumerate(row["events"], 1))


def acquire(lane, directory):
    spec = importlib.util.spec_from_file_location("wildclaw_v55_reader", V55 / "inspect_queries.py")
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    entries = roster(lane)
    started = monotonic_ns()
    with ThreadPoolExecutor(max_workers=6) as pool:
        retrieved = list(pool.map(reader.fetch, ({"task": t, "query": r} for t, _, r in entries)))
    collection = {}
    for (task, slot, _), result in zip(entries, retrieved, strict=True):
        collection.setdefault(task, {})[slot] = result
    verify_rows(lane, collection)
    path = directory / f"{lane}_cache.json"
    seal(path, collection)
    path.chmod(0o600)
    return {
        "cache_sha256": digest(path.read_bytes()),
        "source_objects": len(entries),
        "source_bytes": sum(r["source_bytes"] for r in retrieved),
        "normalized_events": sum(len(r["events"]) for r in retrieved),
        "remote_get_calls": len(entries),
        "wall_ns": monotonic_ns() - started,
        "parsed_initial_score_records": 0,
    }


def load_cache(lane, directory):
    path = directory / f"{lane}_cache.json"
    payload = path.read_bytes()
    manifest = read(directory / f"{lane}_cache_manifest.json")
    assert digest(payload) == manifest["cache_sha256"]
    collection = json.loads(payload)
    verify_rows(lane, collection)
    return collection


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("lane", choices=tuple(LANES))
    args = parser.parse_args()
    verify_sources()
    args.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    manifest = args.cache / f"{args.lane}_cache_manifest.json"
    if not manifest.exists():
        seal(manifest, acquire(args.lane, args.cache))
    load_cache(args.lane, args.cache)
    print(args.lane, read(manifest))


if __name__ == "__main__":
    main()
