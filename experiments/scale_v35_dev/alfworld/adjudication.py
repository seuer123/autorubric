"""Bind the two independent ALFWorld reader formats to the preregistered endpoint."""

from argparse import ArgumentParser
from pathlib import Path

import analyze
import trial
from register import HERE, digest, read

RAW_REFERENCES = trial.read_references
LOCK = trial.lib.lock
STATES = {"satisfied", "violated", "unknown", "not_applicable"}


def source_read(path):
    data = read(path)
    expected = {HERE / f"reference_{s}" / "reference.lock.json": s for s in ("a", "b")}
    shard = expected.get(path)
    if shard is None:
        return data
    published = HERE / f"query_{shard}" / "release.lock.json"
    assert data["registration_sha256"] == digest(HERE / "registration.lock.json")
    release_key = "query_release_sha256" if shard == "a" else "release_sha256"
    assert data[release_key] == digest(published)
    if shard == "a":
        return {**data, "release_lock_sha256": data[release_key]}
    assert data["protocol_sha256"] == digest(HERE / "protocol.json")
    return {**data, "files": data["file_sha256"], "release_lock_sha256": data[release_key]}


def normalized():
    outcomes, paths = RAW_REFERENCES()
    for row in outcomes.values():
        label = row.get("alternate")
        if isinstance(label, str) and label not in STATES:
            # A prose discussion of a different causal endpoint is not a label on this endpoint.
            row["alternate_text"], row["alternate"] = label, None
    return outcomes, paths


def lock(name, files):
    return LOCK(name, [Path(__file__), *files])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("reference", "analyze"))
    trial.activate()
    trial.read, trial.read_references = source_read, normalized
    analyze.read_references = normalized
    trial.lib.lock = lock
    {"reference": trial.freeze_reference, "analyze": analyze.main}[parser.parse_args().phase]()
