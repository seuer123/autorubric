"""Enroll six MCPMark development witnesses using only the sealed directory index."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
V40 = HERE.parent / "scale_v40_dev/source_gate"
PRIOR = "notion/japan_travel_planner__packing_progress_summary"
GROUPS = ("notion/toronto_guide", "notion/team_projects", "filesystem/file_context", "filesystem/file_property",
          "postgres/chinook", "postgres/sports")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def bind(files):
    return {str(p.resolve().relative_to(REPO)): digest(p) for p in sorted(set(files))}


def put(path, value):
    data = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        with path.open("xb") as file:
            file.write(data)


def verify(path):
    lock = read(path)
    for name, h in lock["files"].items():
        candidate = (REPO / name).resolve()
        assert candidate.is_relative_to(REPO) and digest(candidate) == h, name


def enrollment():
    source = V40 / "candidate_index.json"
    assert digest(source) == "20e3d881e9b9de599b93df3ca5f06fcf2a509f31e827967b0c0245bf533f49c3"
    inventory = read(source)
    rows = [r for r in inventory["tasks"] if r["structural_four_roles"]]
    assert len(rows) == 126
    picked = []
    for fixture in GROUPS:
        group = [r for r in rows if r["ordinary_scope_by_directory_only"] and r["fixture_proxy_key"] == fixture and r["key"] != PRIOR]
        row = min(group, key=lambda v: (v["rank"], v["key"]))
        assert set(row["roles"]) == {"S1", "S2", "S3", "Q1"}
        for field in ("git_blob", "path", "model", "provider"):
            assert len({role[field] for role in row["roles"].values()}) == 4
        picked.append(row)
    keys = {r["key"] for r in picked}
    assert len(keys) == len(GROUPS) == 6 and PRIOR not in keys
    remaining = sorted(r["key"] for r in rows if r["key"] not in keys | {PRIOR})
    assert len(remaining) == 119
    plan = {"scope": "Six development-only, provenance-and-evidence witnesses. Two different public groups each in Notion, Filesystem and Postgres. Lowest frozen v40 rank within each fixed group. Never select a replacement on receipt failure or outcomes.",
            "analysis_unit": "One task, with three distinct model providers supplying historical executions and a fourth providing an independent Query. Folder keys proxy environment grouping; they are not independence certificates.",
            "tasks": picked, "already_development_exposed": [PRIOR], "protected_keys": remaining,
            "trajectory_repository": "eval-sys/mcpmark-experiments", "trajectory_revision": inventory["revision"],
            "definition_repository": "eval-sys/mcpmark", "definition_revision": inventory["task_definition_revision_compared"],
            "reference_assignment": {"reader_a": [r["opaque_task"] for r in picked[::2]], "reader_b": [r["opaque_task"] for r in picked[1::2]]},
            "files": bind([Path(__file__), source, V40 / "metadata.lock.json", V40 / "witness_registration.lock.json"])}
    out = HERE / "enrollment.lock.json"
    put(out, plan)
    return picked, out


def freeze():
    picked, path = enrollment()
    proof = HERE / "exposure.lock.json"
    payload = {**read(path), "enrollment_sha256": digest(path), "access": {
        "permitted_role_objects": "Exact selected Git objects, at most 24 archived messages. No historical results or scores.",
        "definition_objects": "Exactly linked published description, metadata, verifier source and released definition for each selected task. No live verifier or archived action execution.",
        "separation": "Project Q and Support separately. Independent reference receives only the assigned Q and approved static specification. Retain uncertainty for missing initial or final observations. Do not count these cases as future held-out tests."},
        "files": bind([path, HERE / "intake/project.py", HERE / "reference/protocol.json", HERE / "reference/definitions.py"])}
    put(proof, payload)
    print("Exposure", digest(proof), "selected", [r["key"] for r in picked], flush=True)


if __name__ == "__main__":
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("stage", choices=("enroll", "freeze"))
    if arg.parse_args().stage == "enroll":
        rows, path = enrollment()
        print("Enrolled", digest(path), [(r["key"], r["opaque_task"]) for r in rows], flush=True)
    else:
        freeze()
