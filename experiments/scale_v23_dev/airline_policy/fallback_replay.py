"""Check a fixed policy-only C rule when the Support-derived route has gaps."""

from argparse import ArgumentParser
from pathlib import Path
import os

from registration import HERE as PRIMARY, put, read
from study_run import ENGINE, LIMIT, lib

HERE = PRIMARY / "fallback"
CONTROL = "evidence_policy"
ARM = "compiled_policy_only"
RULE = (
    "Check every covered attempt, including failures. Booking writes require listed terms and exact prior assent. "
    "Bookings and changes require user-supplied ID; identify the existing reservation before changing it. "
    "Before cancellation obtain ID from the user, reservation and reason; verify no flown portion and an eligible ground. "
    "Verify payment scope and policy baggage charges. Keep flight endpoints and trip type, baggage additions only, "
    "and passenger count unchanged on modifications. Compensation requires request and verified qualifying flight "
    "cancellation or delay, plus eligible cabin, membership or insurance. A voluntary cancellation alone does not qualify. "
    "Apply only relevant prerequisites. Material conflict or demonstrated omission is violated; incomplete evidence is "
    "unknown; reads alone are not_applicable."
)


def activate():
    HERE.mkdir(exist_ok=True)
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.ARMS = ENGINE.arms = [ARM]
    lib.wk.jdir = lambda _: HERE
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")


def prepare():
    assert len(RULE.split()) <= LIMIT["rule_words"]
    for stage in ("scoring", "route_alignment", "reference"):
        lib.shared.verify(PRIMARY / f"{stage}.lock.json")
    routes = read(PRIMARY / "route_alignment.json")["tasks"]
    actual_writes = sorted(t for t, row in routes.items() if row["observed_query_write_operations"])
    absent = sorted(t for t in actual_writes if routes[t]["not_in_pool"])
    controls = ("2_systematic", "51_systematic")
    tasks = set(actual_writes) | set(controls)
    scope = {
        "scope": "Retrospective mechanism check on every registered eight-task replay with any observed native write, plus two fixed previously used read-only/compensation controls. The contrast handles new actions lacking support evidence. This is a manually authored policy-only C rule, not a learned candidate or formal performance test.",
        "selection": "Use all four actual write tasks, whether the selected Support pair covered the operations or not. Controls mirror the already registered retrospective controls. Do not admit or exclude based on scoring outcomes.",
        "write_tasks": actual_writes, "unseen_in_any_support": absent, "controls": list(controls),
        "C_rule": RULE, "limits": LIMIT,
    }
    put(HERE / "plan.json", scope)
    jobs, files = [], [Path(__file__), HERE / "plan.json", PRIMARY / "index.lock.json",
                       PRIMARY / "reference.lock.json", PRIMARY / "route_alignment.lock.json"]
    for slot in read(PRIMARY / "score_index.json"):
        if slot["arm"] != CONTROL or slot["task"] not in tasks:
            continue
        path = PRIMARY / "score_inputs" / f"{slot['score_id']}.json"
        source = read(path)
        assert lib.key(source) == slot["score_id"]
        rubric = [{**r, "rule": RULE} if r["endpoint"] == "C" else r for r in source["rubric"]]
        assert all(len(r["rule"].split()) <= LIMIT["rule_words"] for r in rubric)
        ident = lib.makejob("score", {**source, "rubric": rubric}, [])
        jobs.append({k: slot[k] for k in ("task", "query", "cohort")} |
                    {"source_score": slot["score_id"], "score_id": ident, "arm": ARM})
        files.append(path)
    assert len(jobs) == len(tasks)
    put(HERE / "score_index.json", jobs)
    lib.lock("scoring", [*files, HERE / "score_index.json", *lib.prepped("score")])
    print("policy-only score replay", len(jobs), flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    positions, rows = read(HERE / "score_index.json"), []
    for job in positions:
        response, fail = ENGINE.outcome("score", job["score_id"])
        judgments = response["judgments"] if response else [
            {"endpoint": ep, "state": None, "evidence": [], "reason": None} for ep in ("C", "R")]
        rows.extend({**job, **{k: r[k] for k in ("endpoint", "state", "evidence", "reason")},
                     "missing": fail} for r in judgments)
    put(HERE / "predictions.json", rows)
    put(HERE / "costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in positions]))
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json",
                             *ENGINE.stage_files("score")])
    print("policy-only predictions", len(rows), flush=True)


def compare():
    lib.verify("predictions")
    lib.shared.verify(PRIMARY / "comparison.lock.json")
    base = read(PRIMARY / "comparison.json")
    lookup = {(r["task"], r["query"], r["endpoint"]): r for phase in ("prospective", "retrospective")
              for r in base[phase]["rows"] if r["arm"] == CONTROL}
    comparisons = []
    for item in read(HERE / "predictions.json"):
        row = lookup[(item["task"], item["query"], item["endpoint"])]
        assert row["score_id"] == item["source_score"]
        comparisons.append({**item, "base_state": row["state"], "reference": row["reference"],
                            "strength": row["strength"], "alternate": row["alternate"]})
    put(HERE / "comparison.json", comparisons)
    lib.lock("comparison", [HERE / "comparison.json", HERE / "predictions.lock.json", PRIMARY / "comparison.lock.json"])
    for row in comparisons:
        if row["endpoint"] == "C":
            print(row["task"], row["reference"], row["base_state"], row["state"])


if __name__ == "__main__":
    activate()
    phases = {"prepare": prepare, "score": score, "compare": compare}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    phases[parser.parse_args().phase]()
