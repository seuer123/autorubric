"""Retrospective one-score replay confining semantic wording to insurance authorization."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re

import trial as main

MAIN = main.HERE
RUN = MAIN.parent / "bfcl_endpoint_replay"
worker, engine = main.worker, main.engine
read, write = main.read, main.write
ARMS = ("coverage", "authorization_only")
PLAN = {
    "scope": "Retrospective diagnostic following the completed v27 comparisons. Use all the same 11 development tasks in their existing strata.",
    "trigger": "Explicit word 'insurance' in the public user's task instructions. Inspect no Query output or score in assigning the trigger.",
    "replacement": "Use the exact existing coverage semantic A criterion when triggered, and preserve the plain coverage L and R criteria. If no trigger, reuse the plain coverage rubric. Source pair, user evidence, and one scoring request format stay identical.",
    "cost": "Both source rubrics already exist. Report inherited and incremental scoring separately. A prospective equal-budget experiment would need a single generation request that produces the scoped rubric.",
}


def configure():
    main.HERE = RUN
    main.ARMS = ARMS
    worker.RUN = worker.shared.RUN = engine.RUN = RUN
    worker.wk.jdir = lambda _: RUN
    worker.ARMS = engine.arms = ARMS
    os.environ["SCALE_JOB_WORK"] = str(RUN / "_work")


def freeze():
    p = RUN / "protocol.json"
    write(p, PLAN)
    worker.lock("method", [Path(__file__), p, MAIN / "comparison.lock.json", MAIN / "roster.json",
                           MAIN / "generation.lock.json", MAIN / "scoring.lock.json", MAIN / "predictions.lock.json"])


def run():
    worker.verify("method")
    source = {(p["task"], p["arm"]): p for p in read(MAIN / "score_index.json")}
    scored = read(MAIN / "roster.json")
    prior_hashes = {}
    for name in ("scoring", "predictions"):
        prior_hashes.update(read(MAIN / f"{name}.lock.json")["files"])
    positions, files = [], [RUN / "method.lock.json"]
    for split, tasks in scored.items():
        for task in tasks:
            base = source[task, "coverage"]
            modifier = source[task, "coverage_semantic"]
            if base["pair"] != modifier["pair"] or base["common_query_digest"] != modifier["common_query_digest"]:
                raise ValueError("Replay packets do not share the same pair and Query")
            base_path = MAIN / "score_inputs" / f"{base['score_id']}.json"
            modifier_path = MAIN / "score_inputs" / f"{modifier['score_id']}.json"
            files.extend([base_path, modifier_path])
            raw = read(base_path)
            user_turns = raw["input"]["policy"]["user_requests_by_turn"]
            applies = bool(re.search(r"\binsurance\b", json.dumps(user_turns), re.I))
            alternate = next(r for r in read(modifier_path)["rubric"] if r["endpoint"] == "A")
            if applies:
                raw = {**raw, "rubric": [alternate if c["endpoint"] == "A" else c for c in raw["rubric"]]}
            job = main.add("score", raw, [(MAIN, prior_hashes)])
            positions.append({"task": task, "stratum": split, "arm": "authorization_only",
                              "triggered": applies, "baseline": base["score_id"], "score_id": job})
    path = RUN / "positions.json"
    write(path, positions)
    worker.lock("scoring", [*files, path, *worker.prepped("score")])
    engine.call_all("score", main.LIMIT["workers"])
    src = spec_from_file_location("v27_locked_analysis", MAIN / "compare.py")
    if src is None or src.loader is None:
        raise RuntimeError("Missing frozen metric implementation")
    compare = module_from_spec(src)
    src.loader.exec_module(compare)
    previous = [r for r in read(MAIN / "comparison.json")["rows"] if r["arm"] == "coverage"]
    by_position = {(r["task"], r["endpoint"]): r for r in previous}
    all_rows = list(previous)
    for row in positions:
        result, missing = engine.outcome("score", row["score_id"])
        states = {j["endpoint"]: j for j in result["judgments"]} if result else {}
        for end in main.ENDPOINTS:
            ref = by_position[row["task"], end]
            judgment = states.get(end, {"state": None, "evidence": [], "reason": None})
            all_rows.append({**row, **judgment, "endpoint": end, "reference": ref["reference"],
                             "strength": ref["strength"], "missing": missing})
    compare.CONTRASTS = {"insurance_authorization_only_vs_coverage": ("authorization_only", "coverage")}
    results = {s: compare.report([r for r in all_rows if r["stratum"] == s], ARMS) for s in scored}
    output = RUN / "comparison.json"
    write(output, {**results, "positions": positions, "rows": all_rows,
                   "scoring_costs": worker.account("score", [(r["arm"], r["score_id"]) for r in positions])})
    worker.lock("comparison", [RUN / "scoring.lock.json", output, *engine.stage_files("score")])
    print("Triggered", [r["task"] for r in positions if r["triggered"]], flush=True)
    for name, value in results.items():
        print(name, {arm: (counts["miss"], counts["false_penalty"], counts["exact"]) for arm, counts in value["arms"].items()})


if __name__ == "__main__":
    configure()
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "run"))
    {"freeze": freeze, "run": run}[parser.parse_args().phase]()
