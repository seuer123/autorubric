"""Freeze every remaining exact airline instance, comparison protocol and blind role assignment."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parents[1] / "scale_v49_dev/airline_reserve"
EXPECTED = "444ae9ab3d85b6bb01d9995c5380bf7bd65ddfaa00eecf9ee5f6cfeff3fe40ba"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, obj):
    content = (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    if path.is_file():
        require(path.read_bytes() == content, f"Frozen file differs: {path.name}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def register():
    lock = PRIOR / "registration.lock.json"
    require(digest(lock) == EXPECTED, "Wrong predecessor registration")
    for name, sha in read(lock)["files"].items():
        require(digest(PRIOR / name) == sha, f"Predecessor dependency changed: {name}")
    previous = read(PRIOR / "registration.json")
    cohort = previous["protected_other_18"]
    rows = [r for r in previous["tasks"] if r["task"] in cohort]
    used = set(previous["audit_tasks"]).union(*map(set, previous["historical_blocklist_by_release"].values()))
    require(len(cohort) == len(set(cohort)) == len(rows) == 18 and not set(cohort) & used, "Exposure roster changed")
    require(len({(role["file"], role["position"]) for r in rows for role in r["roles"].values()}) == 72,
            "Archive role membership is not unique")
    plan = {"scope": "All remaining previously unopened exact instances. The register never opens archive bodies.",
            "prior_registration_sha256": EXPECTED, "tasks": rows, "ordered_tasks": cohort,
            "excluded_used_tasks": sorted(used), "source_revision": previous["source_revision"],
            "source_repository": previous["source_repository"], "prior_seed": previous["prior_seed"],
            "runtime_objects_by_commit": previous["runtime_objects_by_commit"],
            "fixed_initial_config": previous["fixed_initial_config"],
            "reader_assignment": {lane: cohort[off::2] for off, lane in enumerate(("reader_a", "reader_b"))},
            "method_protocol_sha256": digest(HERE / "protocol.json")}
    save(HERE / "registration.json", plan)
    paths = ["register.py", "protocol.json", "registration.json"]
    for lane, assigned in plan["reader_assignment"].items():
        name = f"assignments/{lane}.json"
        selected = [r for r in rows if r["task"] in assigned]
        save(HERE / name, {"reader": lane, "source_revision": plan["source_revision"],
                          "rows": [{"task": r["task"], "role": "Q1", "query": r["roles"]["Q1"],
                                    "policy_sha256": r["policy_sha256"]} for r in selected]})
        paths.append(name)
    save(HERE / "registration.lock.json", {"files": {n: digest(HERE / n) for n in paths}})
    print(digest(HERE / "registration.lock.json"), plan["reader_assignment"])


if __name__ == "__main__":
    register()
