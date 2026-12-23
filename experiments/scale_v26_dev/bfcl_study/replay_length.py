"""Known one-task length diagnostic with the same selected Support, judge and Query."""

from pathlib import Path
import os
import subprocess

from expanded import HERE, engine, prior, read, worker, write

RUN = HERE.parent / "bfcl_length_replay"
ARM = "evidence_contract"
NOTE = "For this diagnostic aim for at most 95 words per endpoint. Write only the decision rule; combine related conditions and omit repeated examples."

worker.RUN = worker.shared.RUN = engine.RUN = RUN
worker.wk.jdir = lambda _: RUN
worker.ARMS = engine.arms = (ARM,)


def run():
    original = [r for r in read(HERE / "rubrics.json") if r["arm"] == ARM and
                r["generation_missing"] == "exhausted_two_attempts"]
    missing, = original
    task, old_id = missing["task"], missing["gen_id"]
    original_input = HERE / "gen_inputs" / f"{old_id}.json"
    packet = read(original_input)
    draft = worker.makejob("gen", {**packet, "instruction": packet["instruction"] + " " + NOTE}, [])
    row = next(r for r in read(HERE / "score_index.json") if r["task"] == task and r["arm"] == "coverage")
    anchor = HERE / "score_inputs" / f"{row['score_id']}.json"
    score_template = read(anchor)
    common = {k: v for k, v in score_template.items() if k != "rubric"}
    if worker.key(common) != row["common_query_digest"]:
        raise ValueError("Inconsistent original scoring packet")
    worker.lock("design", [Path(__file__), HERE / "generation.lock.json", HERE / "scoring.lock.json",
                           original_input, anchor, *worker.prepped("gen")])
    worker.wk.subprocess = prior.StructuredRun()
    try:
        engine.call_all("gen", 1)
    finally:
        worker.wk.subprocess = subprocess
    generated, generation_failure = engine.outcome("gen", draft)
    score_id, score, score_failure = None, None, None
    if generated:
        score_id = worker.makejob("score", {**common, "rubric": generated["criteria"]}, [])
        worker.lock("scoring", [RUN / "design.lock.json", *engine.stage_files("gen"), *worker.prepped("score")])
        engine.call_all("score", 1)
        score, score_failure = engine.outcome("score", score_id)
    output = {
        "scope": "Exposed generation-failure follow-up. Extra attempts are reported separately from the primary budget.",
        "task": task, "arm": ARM, "original_generation": old_id, "new_generation": draft,
        "common_query_digest": row["common_query_digest"], "score_id": score_id,
        "generation_failure": generation_failure, "score_failure": score_failure,
        "rule_words": {r["endpoint"]: len(r["rule"].split()) for r in generated["criteria"]} if generated else {},
        "states": {r["endpoint"]: r["state"] for r in score["judgments"]} if score else {},
        "costs": {"generation": worker.account("gen", [(ARM, draft)]),
                  "scoring": worker.account("score", [(ARM, score_id)])},
    }
    path = RUN / "comparison.json"
    write(path, output)
    worker.lock("comparison", [RUN / "design.lock.json", path, *engine.stage_files("gen"), *engine.stage_files("score")])
    print({k: output[k] for k in ("task", "generation_failure", "score_failure", "rule_words", "states")}, flush=True)


if __name__ == "__main__":
    os.environ["SCALE_JOB_WORK"] = str(RUN / "_work")
    run()
