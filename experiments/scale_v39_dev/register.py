"""Register the last 19 ORO tasks using only previously published identity metadata."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXP = HERE.parent
REPO = EXP.parent
PREVIOUS = EXP / "scale_v30_dev/oro_intake/roster.json"
SOURCE = EXP / "scale_v15_dev/oro/role_roster.json"
INVENTORY = EXP / "scale_v36_dev/formal_reserve/inventory.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def put(path, result):
    raw = (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"Sealed artifact differs: {path}")
    else:
        path.write_bytes(raw)


def bind(paths):
    return {str(p.relative_to(REPO)): digest(p) for p in sorted(set(paths))}


def role(row):
    return {k: row[k] for k in ("episode", "agent", "agent_version", "run_id", "models_observed")}


def roster():
    prior = read(PREVIOUS)
    held = prior["remaining_structure_only"]
    used = set(prior["prior_exposed"]) | {r["task"] for r in prior["tasks"]}
    inventory = read(INVENTORY)["ORO"]
    metadata = {r["task"]: r for r in inventory["rows"]}
    source = {r["task"]: r for r in read(SOURCE)["tasks"]}
    assert len(held) == len(set(held)) == 19 and len(used) == 30 and not set(held) & used
    assert set(held) == set(metadata) and set(source) == set(held) | used
    rows = []
    for task in held:
        item = source[task]
        row = metadata[task]
        q = role(item["held_out_query"])
        support = [role(s) for s in item["support_pool"]]
        roles = [q, *support]
        assert len(support) == row["support_count"] == 3 and row["query_count"] == 1
        assert all(len(x["models_observed"]) == 1 for x in roles)
        assert len({tuple(x["models_observed"]) for x in roles}) == 4
        assert len({x["agent"] for x in roles}) == len({x["episode"] for x in roles}) == 4
        assert row["all_roles_match_dedicated_publisher_definition"] is True
        rows.append({"task": task, "held_out_query": q, "support_pool": support,
                     "metadata": {k: row[k] for k in ("role_source_row_sha256", "publisher_config_sha256",
                                                        "epoch_sha256", "contract_sha256", "suite_version", "recorded_family")}})
    assert len({q["episode"] for r in rows for q in (r["held_out_query"], *r["support_pool"])}) == 76
    assign = {"first_part_a": held[::2], "first_part_b": held[1::2], "fixed_repeat": held[::3]}
    put(HERE / "roster.json", {"tasks": rows, "reference_shards": assign, "prior_exposed": sorted(used),
                               "metadata_files": bind([SOURCE, PREVIOUS, INVENTORY]),
                               "scope": "The complete previous 19-task reserve, in its previously fixed order. No additions or substitutions."})
    print("Roster locked", len(rows), "tasks, 57 Support, 19 independent Queries", digest(HERE / "roster.json"), flush=True)


def freeze():
    roster()
    agents = [HERE / name for name in (
        "oro_query/project.py", "oro_query/compiler.lock.json", "oro_support/prepare.py", "oro_support/support.py",
        "oro_support/roster.json", "oro_support/preparation.lock.json", "oro_reference/protocol.json",
        "oro_reference/protocol.lock.json",
    )]
    files = [Path(__file__), HERE / "roster.json", HERE / "protocol.json", HERE / "method.py", *agents,
             PREVIOUS, SOURCE, INVENTORY, EXP / "scale_v36_dev/formal_reserve/delivery.lock.json",
             EXP / "scale_v15_dev/oro/trace_manifest.json", EXP / "scale_v15_dev/oro/source_manifest.json",
             EXP / "scale_v16_dev/oro_study/select_cases.py", EXP / "scale_v16_dev/oro_study/materials.py",
             EXP / "scale_v18_dev/oro_prospective/source.py", EXP / "scale_v24_dev/cross_source/policy_cards.py",
             EXP / "scale_v24_dev/cross_source/shopping/protocol.json",
             EXP / "scale_v31_dev/readable_view/tables.py", EXP / "scale_v30_dev/trial.py",
             EXP / "scale_v29_dev/formal_design/design.lock.json", EXP / "formal_v1/design.lock.json"]
    put(HERE / "admission.lock.json", {"files": bind(files), "planned_tasks": 19, "stage": "Before reserve body access"})
    print("Admission lock", digest(HERE / "admission.lock.json"), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("roster", "freeze"))
    {"roster": roster, "freeze": freeze}[parser.parse_args().stage]()
