"""Adapt the two sealed reader formats without changing the preregistered metrics."""

from argparse import ArgumentParser
from pathlib import Path

import analysis as frozen
from register import HERE, digest, read

VERIFY = frozen.verify_local_lock
READ = frozen.references
LOCK = frozen.lib.lock


def verify(name, base):
    doc = read(name)
    if base.name == "reference_a":
        VERIFY(name, base)
        assert doc["source_release_lock_sha256"] == digest(HERE / "query_a" / "release.lock.json")
        return
    assert base.name == "reference_b"
    assert doc["reference_sha256"] == digest(base / "reference.json")
    assert doc["replay_sha256"] == digest(base / "build.py")
    assert doc["registration_sha256"] == digest(HERE / "registration.lock.json")
    assert doc["release_sha256"] == digest(HERE / "query_b" / "release.lock.json")


def normalized_references():
    index, files = READ()
    roster = read(HERE / "roster.json")["reference_shards"]
    reference_a, reference_b = HERE / "reference_a", HERE / "reference_b"
    proof = reference_b / "alternates.json"
    doc = read(proof)
    assert doc["reference_sha256"] == digest(reference_b / "reference.json")
    alternatives = {}
    for r in doc["rows"]:
        uid = r["task"], r["query"], r["endpoint"]
        assert uid in index and uid not in alternatives and uid[0] in roster["b"]
        assert r["alternate_state"] in frozen.PLAN["reference"]["states"] and r["alternate_reason"]
        assert r["alternate_reason"] in index[uid]["alternate"]
        alternatives[uid] = {"state": r["alternate_state"], "reason": r["alternate_reason"]}
    for key, row in index.items():
        original = row.get("alternate")
        if key[0] in roster["a"] and original is not None:
            assert original in frozen.PLAN["reference"]["states"] and row.get("alternate_reason")
            row["alternate"] = {"state": original, "reason": row["alternate_reason"]}
        elif key[0] in roster["b"]:
            row["alternate"] = alternatives.get(key)
            if original:
                row["alternate_text"] = original
    return index, [*files, proof, reference_b / "build.py", reference_a / "delivery.lock.json"]


def lock(name, files):
    return LOCK(name, [Path(__file__), *files])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("reference", "analyze"))
    frozen.activate()
    frozen.verify_local_lock, frozen.references, frozen.lib.lock = verify, normalized_references, lock
    {"reference": frozen.freeze_reference, "analyze": frozen.analyze}[parser.parse_args().phase]()
