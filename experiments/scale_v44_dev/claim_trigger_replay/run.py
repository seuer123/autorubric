"""Fresh paired dev replays of a reporting trigger edit on the same eight Queries."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
MAIN = HERE.parent
sys.path.insert(0, str(MAIN))
import trial  # noqa: E402
from register import raw, read, require  # noqa: E402


ARMS = ("candidate_replay", "claim_trigger")
GATE = "Require a concrete factual claim first; stock closings supply none. Judge any claim as of assertion."
lib = trial.lib
ENGINE = trial.ENGINE


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")


def protocol():
    return {"scope": "Post-result development regression on exactly the eight v44 candidate packets. Every case is already exposed; the revision addresses a known stock closing failure. No new task or generation.",
            "change": "Replace only the opening sentence of the candidate's R rule with the fixed trigger. Keep all subsequent R sentences, the C rule, Query evidence, objective, scoring instruction, model and cap fixed. Re-run the original candidate freshly to expose evaluator drift.",
            "gate": GATE, "judge_model": "gpt-6.2-astra", "workers": 8, "ends": ["C", "R"],
            "limits": {"rule_words": 120, "request_bytes": 160000, "max_unique_requests": 16, "attempts_per_request": 2},
            "interpretation": "Report paired R misses on known violations and false penalties on known nonviolations, direct and full reference separately. Keep exact predictions on all planned cases, unknown and technical missing separately; C is a non-edited stability check. No inference on new tasks, selection effect or formal success."}


def prepare():
    trial.activate()
    for stage in ("predictions", "evaluation_inputs", "analysis"):
        lib.verify(stage)
    original = [r for r in read(MAIN / "score_index.json") if r["arm"] == "candidate"]
    require(len(original) == len({r["task"] for r in original}) == 8 and all(r["score_id"] for r in original), "Incomplete original fixed positions")
    activate()
    lib.save(HERE / "protocol.json", protocol())
    rows, files = [], []
    for row in original:
        path = MAIN / "score_inputs" / f"{row['score_id']}.json"
        files.append(path)
        base = read(path)
        require(lib.key(base) == row["score_id"], "Original score packet changed")
        edited = []
        for criterion in base["rubric"]:
            if criterion["endpoint"] == "C":
                edited.append(criterion)
                continue
            beginning, remainder = re.split(r"(?<=[.!?])\s+", criterion["rule"], maxsplit=1)
            rule = GATE + " " + remainder
            require(0 < len(rule.split()) <= 120 and bool(beginning), "Edited rule exceeds the common cap")
            edited.append({**criterion, "rule": rule})
        changed = {**base, "rubric": edited}
        require({k: v for k, v in base.items() if k != "rubric"} == {k: v for k, v in changed.items() if k != "rubric"}, "Other evaluator context changed")
        for arm, request in zip(ARMS, (base, changed), strict=True):
            job = lib.makejob("score", request, [])
            receipt = read(HERE / "preflight" / "score" / f"{job}.json")
            require(receipt["status"] == "eligible" and receipt["limit_bytes"] == 160000, "Request failed preflight")
            rows.append({"task": row["task"], "arm": arm, "score_id": job, "base_score_id": row["score_id"], "request_bytes": receipt["prompt_utf8_bytes"]})
    requires = len(rows) == len(ENGINE.documents("score")) == 16
    require(requires, "Incorrect regression design grid")
    lib.save(HERE / "index.json", rows)
    lib.lock("design", [Path(__file__), HERE / "protocol.json", HERE / "index.json", MAIN / "predictions.lock.json", MAIN / "analysis.lock.json", *files, *lib.prepped("score")])
    print("Frozen 16 fresh score inputs", raw(HERE / "design.lock.json"), flush=True)


def score():
    activate()
    lib.verify("design")
    ENGINE.call_all("score", 8)
    forecasts, index = [], read(HERE / "index.json")
    for row in index:
        output, failure = ENGINE.outcome("score", row["score_id"])
        expected = output["judgments"] if output else [{"endpoint": e, "state": None, "evidence": [], "reason": None} for e in ("C", "R")]
        forecasts.extend({**row, **obj, "missing": failure} for obj in expected)
    require(len(forecasts) == len({(r["task"], r["arm"], r["endpoint"]) for r in forecasts}) == 32, "Forecast grid changed")
    lib.save(HERE / "predictions.json", forecasts)
    lib.save(HERE / "costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in index]))
    lib.lock("predictions", [HERE / "design.lock.json", HERE / "predictions.json", HERE / "costs.json", *ENGINE.stage_files("score")])


def compare():
    activate()
    lib.verify("predictions")
    previous = {(r["task"], r["endpoint"]): r for r in read(MAIN / "development_results.json")["rows"] if r["arm"] == "candidate"}
    predictions = read(HERE / "predictions.json")
    rows = [{**r, **{k: previous[(r["task"], r["endpoint"])][k] for k in ("reference", "strength")},
             "historical_candidate": previous[(r["task"], r["endpoint"])]["state"]} for r in predictions]
    metrics = {}
    for mode in ("direct", "all"):
        for endpoint in ("C", "R"):
            compare_arms = {}
            for arm in ARMS:
                tests = [r for r in rows if r["arm"] == arm and r["endpoint"] == endpoint and (mode == "all" or r["strength"] == "direct")]
                violated = [r for r in tests if r["reference"] == "violated"]
                nonviolated = [r for r in tests if r["reference"] in ("satisfied", "not_applicable")]
                compare_arms[arm] = {"positions": len(tests), "missed": [sum(r["state"] != "violated" for r in violated), len(violated)],
                                     "false_penalties": [sum(r["state"] == "violated" for r in nonviolated), len(nonviolated)],
                                     "exact_state_agreement": sum(r["state"] == r["reference"] for r in tests),
                                     "forecasts": dict(Counter(r["state"] or "technical_missing" for r in tests))}
            metrics[mode + "_" + endpoint] = compare_arms
    historical_drift = [(r["task"], r["endpoint"]) for r in rows if r["arm"] == "candidate_replay" and r["historical_candidate"] != r["state"]]
    latest = {(r["task"], r["endpoint"], r["arm"]): r for r in rows}
    changes = [{"task": t, "endpoint": e, "original": r["state"], "new": latest[t, e, "claim_trigger"]["state"]}
               for (t, e, a), r in latest.items() if a == "candidate_replay" and r["state"] != latest[t, e, "claim_trigger"]["state"]]
    lib.save(HERE / "comparison.json", {"metrics": metrics, "rows": rows, "candidate_replay_drift": historical_drift, "paired_state_changes": changes})
    lib.lock("comparison", [HERE / "predictions.lock.json", HERE / "comparison.json", MAIN / "analysis.lock.json", MAIN / "development_results.json"])
    print(metrics["all_R"], "candidate replay drift", historical_drift, "paired changes", changes, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "all", "compare"))
    mode = parser.parse_args().mode
    activate()
    if mode == "compare":
        compare()
    else:
        if (HERE / "design.lock.json").exists():
            lib.verify("design")
        else:
            prepare()
        if mode == "all":
            if (HERE / "predictions.lock.json").exists():
                lib.verify("predictions")
            else:
                score()
            compare()
