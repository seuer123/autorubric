"""Reserve unopened ordinary tasks from pinned directory data, without episode reads."""

from pathlib import Path

from ingest import HERE, V55, digest, read, seal


def checked(path):
    for name, expected in read(path)["files"].items():
        assert digest((path.parent / name).read_bytes()) == expected, name
    return digest(path.read_bytes())


def reserve():
    index_path = HERE / "remaining_inventory.lock.json"
    mechanism_path = HERE.parents[1] / "scale_v57_dev" / "compound_readback" / "delivery.lock.json"
    inventory_sha = checked(index_path)
    mechanism_sha = checked(mechanism_path)
    basis = read(HERE / "remaining_inventory_basis.json")
    by_task = {row["task"]: row for row in basis["rows"]}
    audited = read(HERE / "remaining_inventory.json")
    ordinary = [row for row in audited["rows"] if row["status"] == "ordinary_with_blueprint"]
    assert len(ordinary) == 5
    prior = read(V55 / "registration.json")["roles"]
    models = sorted((v["model"], v["provider"]) for v in prior[0]["roles"].values())
    assert len({m for m, _ in models}) == len({p for _, p in models}) == 5
    rows = []
    for rank, result in enumerate(sorted(ordinary, key=lambda row: row["task"])):
        task = result["task"]
        source = by_task[task]
        assert task not in basis["excluded_previously_open"] and source["init_files_count"] == 0
        slots = ["Q1", "S1", "S2", "S3", "S4"]
        roles = {}
        for index, slot in enumerate(slots):
            model, provider = models[(rank + index) % len(models)]
            blob, size = source["model_blobs_bytes"][model]
            roles[slot] = {"model": model, "provider": provider, "source_git_blob": blob,
                           "source_bytes": size, "rfilename": f"traces/{model}/{task}.jsonl"}
        assert len({r["source_git_blob"] for r in roles.values()}) == 5
        rows.append({"task": task, "definition": source["definition"], "expected_files": source["expected_files"],
                     "initial_workspace_files_listed": source["init_files_count"], "roles": roles})
    return {
        "scope": "Unopened prospective transfer reservation. Not admitted as a dataset for the tool-domain primary win.",
        "source_revisions": basis["revisions"],
        "roster_source_lock_sha256": inventory_sha,
        "development_mechanism_lock_sha256": mechanism_sha,
        "projection_protocol_sha256": digest((HERE / "protocol.json").read_bytes()),
        "role_rule": "All five ordinary tasks with a separate expected artifact. Within sorted tasks rotate the five fixed source providers so each is once Query. No task instructions, individual traces, answer files or scores were read in making this registry.",
        "before_estimating_an_effect": [
            "Compare the actual task version and source situation across all registered roles. Treat missing or differing inputs as scope limitations, and leave a partially observed expectation unknown.",
            "Apply an immutable common projection and frozen Support-only selector. Retain all five reservations in the eligibility report. Same selected pair does not identify independent selection effect.",
            "Use independently verified target evidence and required rule versions, timestamps and outputs. Keep author score headers and target-side material separate from generation; preserve full unknown, absent and technical failure counts.",
            "Before any comparison lock the admitted roster, endpoint rules, four arms, budgets, statistics and access of separate reference readers. Treat this small source as transfer and report in full; no pooled evidence for the original tool-domain superiority gate.",
        ],
        "task_bodies_opened_in_this_stage": 0,
        "roles": rows,
    }


if __name__ == "__main__":
    registry = reserve()
    out = HERE / "next_transfer_reservation.json"
    seal(out, registry)
    assert read(out) == registry
    print("reserved", len(registry["roles"]), "task identities with 25 metadata roles and no episode reads")
