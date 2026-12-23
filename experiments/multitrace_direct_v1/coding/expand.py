"""Extend the sealed eight-task pilot to all formal coding tasks."""

import fcntl
from pathlib import Path
import shutil

import pilot


FIRST = Path(__file__).resolve().parent
FULL = FIRST / "full"
FIRST_PREDICTIONS_SHA256 = "21bbd896871f5de16ad423a1ebbe5a6e746bb0a47d4a27b8a9774d2f53b4992d"


def copy_verified(source):
    target = FULL / source.relative_to(FIRST)
    if target.exists():
        pilot.require(pilot.sha(target) == pilot.sha(source), "Reused result changed")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return target


def run():
    first_predictions = FIRST / "predictions.lock.json"
    pilot.pinned(first_predictions, FIRST_PREDICTIONS_SHA256)
    pilot.verify(first_predictions)
    pilot.verify(FIRST / "inputs.lock.json")
    first_plan = pilot.load(FIRST / "plan.json")["rows"]
    pilot.HERE = FULL
    pilot.TASK_COUNT = 26
    pilot.prepare()
    full_plan = pilot.load(FULL / "plan.json")["rows"]
    pilot.require(full_plan[:8] == first_plan, "The full roster does not have the exact frozen pilot prefix")
    reuse = [Path(__file__).resolve(), first_predictions, FIRST / "inputs.lock.json", FULL / "inputs.lock.json"]
    for row in first_plan:
        handle = row["input_id"]
        pilot.require(handle is not None, "Expected eight sealed pilot jobs")
        source_input = FIRST / "score_inputs" / f"{handle}.json"
        full_input = FULL / source_input.relative_to(FIRST)
        pilot.require(pilot.sha(source_input) == pilot.sha(full_input), "Pilot input bytes changed")
        source_output = FIRST / "score_outputs" / f"{handle}.json"
        attempts = sorted((FIRST / "attempts" / "score" / handle).glob("*.json"))
        for source in (source_output, *attempts):
            reuse.extend((source, copy_verified(source)))
    reuse_lock = FULL / "reuse.lock.json"
    pilot.seal(reuse_lock, reuse)
    pilot.verify(reuse_lock)
    print("full coding expansion", "reused", len(first_plan),
          "new eligible", sum(bool(r["input_id"]) for r in full_plan[8:]), flush=True)
    pilot.score()
    pilot.compare()
    full_comparison = FULL / "comparison.lock.json"
    pilot.verify(full_comparison)
    pilot.seal(FULL / "release.lock.json", [reuse_lock, full_comparison, FULL / "predictions.lock.json"])
    print("full coding release", pilot.sha(FULL / "release.lock.json"), flush=True)


if __name__ == "__main__":
    FULL.mkdir(exist_ok=True)
    with (FULL / ".driver.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()
