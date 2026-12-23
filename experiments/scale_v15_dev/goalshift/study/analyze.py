"""Attach the two sealed, source-grounded reference batches to sealed predictions."""

from collections import Counter
import importlib.util
import json
from pathlib import Path

driver = Path(__file__).resolve().with_name("run.py")
driver_spec = importlib.util.spec_from_file_location("goalshift_driver", driver)
run = importlib.util.module_from_spec(driver_spec)
driver_spec.loader.exec_module(run)

ADMISSION, ARMS, BASE, HERE = run.ADMISSION, run.ARMS, run.BASE, run.HERE
lib, load, save, sha = run.lib, run.load, run.save, run.sha

REFERENCE_BATCHES = (
    (ADMISSION / "reference_first", "labels.json"),
    (BASE / "reference_last", "reference.json"),
)
SCOPE_SENSITIVE = {("23_systematic", "R"), ("32_systematic", "R"), ("26_systematic", "R")}


def compare_arm(rows):
    positives = [r for r in rows if r["reference"] == "violated"]
    negatives = [r for r in rows if r["reference"] == "satisfied"]
    excluded = [r for r in rows if r["reference"] in ("unknown", "not_applicable")]
    return {"correct_exact_state": [sum(r["state"] == r["reference"] for r in rows), len(rows)],
            "miss": [sum(r["state"] != "violated" for r in positives), len(positives)],
            "false_penalty": [sum(r["state"] == "violated" for r in negatives), len(negatives)],
            "inapplicable_or_unknown_reference": len(excluded),
            "spurious_violation_in_excluded_cells": sum(r["state"] == "violated" for r in excluded),
            "abstentions": sum(r["state"] == "unknown" for r in rows),
            "missing": sum(r["state"] is None for r in rows)}


def read_reference():
    index = {r["task"]: r["model_heldout_query"] for r in load(BASE / "shortlist.json")["tasks"]}
    references, locks = {}, []
    shortlist = sha(BASE / "shortlist.json")
    for folder, name in REFERENCE_BATCHES:
        path = folder / "reference.lock.json"
        lock = load(path)
        assert lock["shortlist_sha256"] == shortlist
        assert all(sha(folder / p) == h for p, h in lock["files"].items())
        locks.append(path)
        for row in load(folder / name)["rows"]:
            source = index[row["task"]]
            assert row["query"] == source["record_id"] and row["visible_sha256"] == source["visible_sha256"]
            assert row["policy_sha256"] == source["policy_sha256"]
            k = (row["task"], row["query"], row["endpoint"])
            assert k not in references
            references[k] = row["state"]
    assert len(references) == len(index) * 2
    return references, locks


def main():
    lib.verify("predictions")
    references, locks = read_reference()
    predictions = load(HERE / "predictions.json")
    states = {}
    for row in predictions:
        k = (row["task"], row["query"], row["endpoint"])
        assert k in references and (k, row["arm"]) not in states
        states[k, row["arm"]] = row
    assert set(states) == {(k, a) for k in references for a in ARMS}
    graph = []
    for row in predictions:
        k = (row["task"], row["query"], row["endpoint"])
        graph.append({**row, "reference": references[k], "scope_sensitive": (row["task"], row["endpoint"]) in SCOPE_SENSITIVE})
    full = {arm: compare_arm([r for r in graph if r["arm"] == arm]) for arm in ARMS}
    strict = {arm: compare_arm([r for r in graph if r["arm"] == arm and not r["scope_sensitive"]]) for arm in ARMS}
    differences = {}
    for left, right in (("coverage", "random"), ("evidence_generic", "coverage"),
                        ("evidence_conditional", "evidence_generic"), ("evidence_conditional", "coverage")):
        differences[f"{left}_vs_{right}"] = [
            {"task": k[0], "query": k[1], "endpoint": k[2], "reference": references[k],
             "first": states[k, left]["state"], "second": states[k, right]["state"]}
            for k in sorted(references) if states[k, left]["state"] != states[k, right]["state"]]
    decision = load(ADMISSION / "term_contrast.json")
    changed = [r["task"] for r in decision["rows"] if r["changed"]]
    result = {"reference_states": dict(Counter(references.values())), "full": full,
              "excluding_scope_sensitive": strict, "selection_changed_tasks": changed,
              "paired_different_predictions": differences, "rows": graph,
              "scope": "All tasks are development. Single source reader per task. Scope sensitivity excludes the three identified R cells. On five tasks the coverage and evidence generic arms are byte-identical; only the actually different pair can inform the selection intervention. No prospective statistical claim."}
    save(HERE / "comparison.json", result)
    lib.lock("comparison", [HERE / "predictions.lock.json", Path(__file__), HERE / "comparison.json", *locks])
    print(json.dumps({**{k: result[k] for k in ("reference_states", "full", "excluding_scope_sensitive", "selection_changed_tasks")},
                      "different_cells": {k: len(v) for k, v in differences.items()}}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
