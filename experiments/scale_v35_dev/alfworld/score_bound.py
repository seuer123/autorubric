"""Bind the admitted public goal map to the original locked scoring preparer."""

from pathlib import Path

import trial
from register import HERE, put, read


def main():
    trial.activate()
    source = trial.INTAKE / "admission.json"
    goal_map = {r["task"]: r["goal"] for r in read(source)["tasks"]}
    q, _ = trial.load_queries()
    assert all(q[task]["goal"] == goal_map[task] for task in q)
    correction = HERE / "score_binding.json"
    put(correction, {"reason": "The generation-locked scoring preparer referred to a task goal map without binding it in that phase. No scoring packet or model call ran before this correction.",
                     "binding": "Populate it from the already frozen admission file and verify each Query’s literal public goal. Use the same map and original scoring prompt for every arm."})
    original = trial.lib.lock
    trial.goals = goal_map

    def locked(stage, files):
        return original(stage, [Path(__file__), correction, source, *files])

    trial.lib.lock = locked
    try:
        trial.scoring_inputs()
    finally:
        trial.lib.lock = original
        del trial.goals


if __name__ == "__main__":
    main()
