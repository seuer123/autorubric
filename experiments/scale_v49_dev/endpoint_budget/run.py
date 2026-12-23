"""Compare present-capability guidance with a common single-endpoint word target."""

from argparse import ArgumentParser
import importlib.util
from pathlib import Path


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "scale_v48_dev/capability_trial"
spec = importlib.util.spec_from_file_location("capability_budget_comparison", PREVIOUS / "run.py")
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
previous.HERE = HERE

COMMON = (
    "Write only the R criterion, with a target length of 90 to 105 words and the same strict maximum of 120. "
    "Before returning, shorten it to that target by removing repetition and incidental details. "
    "Preserve the material triggers, applicability, decisive evidence and when to remain uncertain."
)


def prepare():
    for phase in ("design", "score_inputs", "predictions", "analysis"):
        previous.shared.verify(PREVIOUS / f"{phase}.lock.json")
    registration = previous.read(PREVIOUS / "registry.json")
    history = {}
    files = [Path(__file__), PREVIOUS / "run.py", PREVIOUS / "design.lock.json",
             PREVIOUS / "analysis.lock.json", PREVIOUS / "registry.json", PREVIOUS / "results.json"]
    for row in registration["generation"]:
        old = PREVIOUS / "gen_inputs" / f"{row['gen_id']}.json"
        original = previous.dep(old, PREVIOUS / "design.lock.json")
        previous.require(previous.key(original) == row["gen_id"], "Prior generation packet changed")
        requested = original["input"]
        previous.require(set(requested["endpoints"]) == {"C", "R"}, "Original endpoints changed")
        packet = {
            **original,
            "instruction": original["instruction"] + " " + COMMON,
            "input": {**requested, "endpoints": {"R": requested["endpoints"]["R"]}},
        }
        identity = previous.engine.submit("gen", packet)
        previous.preflight("gen", identity)
        history[row["task"], row["arm"]] = {**row, "prior_gen_id": row["gen_id"], "gen_id": identity}
        files.append(old)
    previous.require(len(history) == 12 and len(registration["cases"]) == 7, "Prior development cohort changed")
    for task in {r["task"] for r in history.values()}:
        inputs = [
            previous.read(HERE / "gen_inputs" / f"{history[task, arm]['gen_id']}.json")
            for arm in previous.ARMS
        ]
        previous.require(
            {k: v for k, v in inputs[0].items() if k != "instruction"} ==
            {k: v for k, v in inputs[1].items() if k != "instruction"},
            "Arms differ in their selected examples or generation input",
        )
    protocol = {
        "scope": "Exactly the seven already exposed v48 evaluation runs and the same six tasks. No new evidence about holdout efficacy.",
        "method": "Both arms get the same one-endpoint request and advisory word target. Their sole treatment contrast remains the v48 capability instruction.",
        "common": COMMON,
        "budget": {"target_words": [90, 105], "hard_words": 120, "prompt_bytes": 160000,
                   "attempts_per_request": 2, "model": previous.worker.MODEL, "workers": previous.WORKERS},
        "scoring": "The frozen C rule, judge, single Query and references are the same as v48. Never admit or truncate an over-limit output.",
        "report": "Report absolute availability on all 12 planned generations, target misses with missing as a failure, direct event recognition, and jointly available predictions. Between-version comparisons are descriptive because a new model invocation may drift.",
    }
    previous.save(HERE / "registry.json", {**registration, "generation": list(history.values())})
    previous.save(HERE / "protocol.json", protocol)
    previous.freeze("design", [*files, HERE / "protocol.json", HERE / "registry.json", *previous.prepared("gen")])
    print("Sealed 12 single-endpoint generation inputs for the same seven Queries", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run", "verify"))
    stage = parser.parse_args().stage
    previous.activate()
    phases = (("design", prepare), ("score_inputs", previous.generate), ("predictions", previous.score), ("analysis", previous.analyze))
    for name, action in (phases[:1] if stage == "prepare" else phases):
        if stage == "verify" or (HERE / f"{name}.lock.json").is_file():
            previous.verify(name)
        else:
            action()
