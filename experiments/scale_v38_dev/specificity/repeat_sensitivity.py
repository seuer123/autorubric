"""Compare the blind secondary reading to the locked primary labels and scores."""

from collections import Counter
from pathlib import Path

from analyze import (ARMS, COHORT, ENDPOINTS, HERE, PAIRS, REFERENCE, REGISTRATION, REPO, STATES,
                     check_lock, evaluate, load, locked_inputs, one_per, planned_roles, require, rows, save, sha,
                     verify_predictions)


SECOND = HERE.parent / "specificity_repeat"
SECOND_REFERENCE = SECOND / "reference.json"
SECOND_LOCK = SECOND / "delivery.lock.json"
PROTOCOL = HERE / "repeat_reference_protocol.json"


def key(row):
    return row["task"], row["query"], row["endpoint"]


def metrics(forecasts, references, name):
    result = evaluate(forecasts, references, ARMS, PAIRS, f"specificity-repeat-{name}")
    return {"tasks": result["tasks"], "cells": result["cells"],
            "arms": {arm: {k: v[k] for k in ("counts", "task_macro")} for arm, v in result["arms"].items()},
            "contrasts": result["contrasts"]}


def main():
    primary_comparison = HERE / "comparison.lock.json"
    check_lock(primary_comparison, REPO)
    registration, _, _ = locked_inputs()
    protocols = load(PROTOCOL)
    require(sha(REGISTRATION) == protocols["registration_sha256"], "Secondary reading protocol has different roster")
    second_lock = load(SECOND_LOCK)
    require(second_lock["reference_protocol_sha256"] == sha(PROTOCOL), "Secondary reader used another protocol")
    for name, digest in second_lock["files"].items():
        path = (SECOND / name).resolve()
        require(path.is_relative_to(SECOND) and sha(path) == digest, f"Secondary reader file mismatch {name}")
    require(sha(SECOND_REFERENCE) == second_lock["files"][SECOND_REFERENCE.name], "Unsealed secondary labels")
    tasks, donors, materials = planned_roles(registration)
    forecasts, *_ = verify_predictions(tasks, donors, materials)
    expected = {(*k, endpoint) for k in materials for endpoint in ENDPOINTS}
    pri = one_per([r for r in rows(load(REFERENCE)) if key(r) in expected], key, expected, "primary label")
    sec = one_per(rows(load(SECOND_REFERENCE)), key, expected, "secondary label")
    policy = {}
    for t, record in tasks.items():
        for r in record["reference_roles"]:
            doc = load(COHORT / r["path"])
            policy[t, r["blind_query_alias"]] = {p["id"] for p in doc["policy"]}
    for ident, label in sec.items():
        t, q, _ = ident
        require(label["state"] in STATES and label["reason"], "Invalid secondary endpoint state")
        require(set(label["source_event_ids"]) <= set(materials[t, q].values()), "Unbound secondary event ID")
        require(set(label["policy_ids"]) <= policy[t, q], "Unbound secondary policy ID")
    first_states = {k: pri[k]["state"] for k in sorted(expected)}
    second_states = {k: sec[k]["state"] for k in sorted(expected)}
    matrix = Counter(f"{first_states[k]} -> {second_states[k]}" for k in expected)
    changes = [{"task": k[0], "query": k[1], "endpoint": k[2], "primary": first_states[k],
                "secondary": second_states[k], "cause": sec[k]["reason"], "source_event_ids": sec[k]["source_event_ids"]}
               for k in sorted(expected) if first_states[k] != second_states[k]]
    result = {"agreement": [len(expected) - len(changes), len(expected)], "cross_reference": dict(sorted(matrix.items())),
              "reader_changes": changes, "analysis": {"primary": metrics(forecasts, first_states, "primary"),
                                                       "secondary": metrics(forecasts, second_states, "secondary")},
              "scope": "All sixteen fixed endpoints. The throughline is reference sensitivity on the same eight executions, with no extra task and no override to the primary result."}
    path = HERE / "repeat_sensitivity.json"
    save(path, result)
    sources = (Path(__file__), path, primary_comparison, SECOND_LOCK, PROTOCOL)
    save(HERE / "repeat_sensitivity.lock.json", {"files": {str(p.relative_to(REPO)): sha(p) for p in sources}})
    print("Independent secondary agreement", *result["agreement"], flush=True)


if __name__ == "__main__":
    main()
