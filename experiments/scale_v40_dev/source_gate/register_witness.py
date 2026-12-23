"""Permit one development witness from the public MCPMark identities only."""

from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
SELECTED = "notion/japan_travel_planner__packing_progress_summary"


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def main():
    index = HERE / "candidate_index.json"
    assert digest(index) == "20e3d881e9b9de599b93df3ca5f06fcf2a509f31e827967b0c0245bf533f49c3"
    pool = json.loads(index.read_text())
    row, = [r for r in pool["tasks"] if r["key"] == SELECTED]
    eligible = [r for r in pool["tasks"] if r["structural_four_roles"]]
    assert len(eligible) == 126 and row["ordinary_scope_by_directory_only"]
    roles = row["roles"]
    assert set(roles) == {"S1", "S2", "S3", "Q1"}
    for field in ("model", "provider", "path", "git_blob"):
        assert len({r[field] for r in roles.values()}) == 4
    record = {"scope": "One safe travel-planning Notion task as a development-only acquisition witness. Candidate remains fixed; no substitution. Selected by public task name and static ordinary scope, before any role content or outcome access.",
              "task": SELECTED, "trajectory_repository": "eval-sys/mcpmark-experiments", "trajectory_revision": pool["revision"],
              "definition_repository": "eval-sys/mcpmark", "definition_revision": pool["task_definition_revision_compared"],
              "roles": roles, "public_definition_directory_entries": row["public_definition_directory_entries"],
              "released_task_spec": row["same_key_released_task_spec"],
              "criteria": "Verify exact Git blob bytes, public objective, four different visible runs, native request-receipt identity, and whether initial same-object and final state are observable. Treat official verifier specification as a separate read-only validation artifact. A source-verifier file does not itself establish judgment or disclose actual runtime state.",
              "access": "Only four pinned archived messages.json files, three public task implementation files and the matching static released task spec. Read-only static analysis. Exclude scores, published outcomes, hidden reasoning, and credentials from views. Do not execute archived Actions, the verifier, Notion, GitHub or any task. Preserve 125 other four-role identities as protected and one structurally incomplete identity.",
              "files": {p.name: digest(p) for p in (Path(__file__).resolve(), index)}}
    lock = HERE / "witness_registration.lock.json"
    wire = (json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if lock.exists():
        assert lock.read_bytes() == wire
    else:
        with lock.open("xb") as target:
            target.write(wire)
    print("Witness registered", SELECTED, digest(lock))


if __name__ == "__main__":
    main()
