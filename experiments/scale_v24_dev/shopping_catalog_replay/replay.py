"""Retain every native comparison row while holding all other score inputs fixed."""

from argparse import ArgumentParser
from pathlib import Path
from collections import Counter
import json
import os
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "cross_source"
OLD = SOURCE / "shopping"
sys.path.insert(0, str(SOURCE))

from query_reader import shopping
from registration import LIMIT, put, read
from run_study_v24 import ENGINE, lib
from study_analysis import metrics

ARMS = ("coverage", "evidence_policy")


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    lib.wk.jdir = lambda _: HERE
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")


def full_compare(task, trace):
    _, events, _ = shopping(task)
    comparisons = {i: p for i, role, p in events if role == "tool" and p["tool"] == "compare"
                   and isinstance(p["result"], dict) and isinstance(p["result"].get("compared"), list)}
    restored = []
    rows = []
    for eid, role, text in trace["events"]:
        if role == "tool" and eid in comparisons:
            original = comparisons[eid]
            old = json.loads(text)
            assert old["tool"] == original["tool"] and old["for"] == original["for"]
            available = old["result"]["compared"]
            actual = original["result"]["compared"]
            assert all(row in actual for row in available)
            n = len(actual) - len(available)
            if n:
                restored.append({"event": eid, "prior_rows": len(available), "actual_rows": len(actual)})
                text = lib.packed(original)
        rows.append([eid, role, text])
    return {**trace, "events": rows}, restored


def prepare():
    for label in ("scoring", "predictions", "comparison"):
        lib.shared.verify(OLD / f"{label}.lock.json")
    plan = {
        "scope": "Known-case scoring projection check. All six previously scored shopping Queries and two frozen rubrics. Same model, grader instruction, authority and evidence apart from compare result rows.",
        "change": "Replace a pruned compare result with the original native result only when it had dropped rows. Keep all other events and the original single-request byte limit. No target SKU, output label or desired outcome enters the projection.",
        "comparisons": "Report the same two arms before and after with primary source references. Recoverability of a cited missed fact is a diagnostic, not a test of generalization or better trajectory selection. Report the extra input and any oversize cell.",
        "arms": list(ARMS), "limits": LIMIT,
    }
    put(HERE / "plan.json", plan)
    slots, files, views = [], [], {}
    for row in read(OLD / "score_index.json"):
        if row["arm"] not in ARMS:
            continue
        path = OLD / "score_inputs" / f"{row['score_id']}.json"
        frozen = read(path)
        assert len(frozen["queries"]) == 1 and lib.key(frozen) == row["score_id"]
        task = row["task"]
        if task not in views:
            views[task] = full_compare(task, frozen["queries"][0])
        projected, restored = views[task]
        old_by_id = {e[0]: e for e in frozen["queries"][0]["events"]}
        newly_full = {r["event"] for r in restored}
        assert set(old_by_id) == {e[0] for e in projected["events"]}
        assert all(old_by_id[e[0]] == e for e in projected["events"] if e[0] not in newly_full)
        packet = {**frozen, "queries": [projected]}
        ident = lib.makejob("score", packet, [])
        before = read(OLD / "preflight" / "score" / f"{row['score_id']}.json")
        after = read(HERE / "preflight" / "score" / f"{ident}.json")
        assert before["limit_bytes"] == after["limit_bytes"] == LIMIT["request_bytes"]
        slots.append({"task": task, "query": row["query"], "arm": row["arm"], "old_score_id": row["score_id"],
                      "score_id": ident, "restored": restored,
                      "before_bytes": before["prompt_utf8_bytes"], "after_bytes": after["prompt_utf8_bytes"],
                      "status": after["status"]})
        files.append(path)
    assert len(slots) == 12 and len(views) == 6
    put(HERE / "score_index.json", slots)
    lib.lock("scoring", [Path(__file__), HERE / "plan.json", HERE / "score_index.json",
                         OLD / "scoring.lock.json", OLD / "predictions.lock.json",
                         *files, *lib.prepped("score")])
    print("catalog replay", len(slots), "with status", dict(Counter(r["status"] for r in slots)), flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", 8)
    slots = read(HERE / "score_index.json")
    rows = []
    for slot in slots:
        response, missing = ENGINE.outcome("score", slot["score_id"])
        judgments = response["judgments"] if response else [
            {"endpoint": ep, "state": None, "evidence": [], "reason": None}
            for ep in read(OLD / "protocol.json")["endpoints"]
        ]
        for value in judgments:
            rows.append({**slot, **{k: value[k] for k in ("endpoint", "state", "evidence", "reason")},
                         "missing": missing})
    assert len(rows) == 48
    put(HERE / "predictions.json", rows)
    put(HERE / "costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json",
                             *ENGINE.stage_files("score")])


def analyze():
    lib.verify("predictions")
    lib.shared.verify(OLD / "comparison.lock.json")
    by = {(r["task"], r["query"], r["arm"], r["endpoint"]): r for r in read(OLD / "comparison.json")["rows"]}
    combined = []
    for r in read(HERE / "predictions.json"):
        p = by[r["task"], r["query"], r["arm"], r["endpoint"]]
        assert p["score_id"] == r["old_score_id"]
        combined.append({**r, "reference": p["reference"], "strength": p["strength"],
                         "previous_state": p["state"], "previous_reason": p["reason"]})
    results = {}
    for arm in ARMS:
        rows = [r for r in combined if r["arm"] == arm]
        results[arm] = {"before": metrics([{**r, "state": r["previous_state"]} for r in rows]),
                        "after": metrics(rows)}
    output = HERE / "comparison.json"
    put(output, {"metrics": results, "rows": combined})
    lib.lock("comparison", [output, HERE / "predictions.lock.json", OLD / "comparison.lock.json"])
    print(results)


if __name__ == "__main__":
    activate()
    phases = {"prepare": prepare, "score": score, "analyze": analyze}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    phases[parser.parse_args().phase]()
