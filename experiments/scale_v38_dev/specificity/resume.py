"""Bind v6's internal `current` alias to the sealed file role before scoring."""

from contextlib import contextmanager
from pathlib import Path

import trial


@contextmanager
def bind_query_roles():
    role_by_file = {(trial.DATA / row["path"]).resolve(): row for task in trial.registration()["tasks"]
                    for row in task["reference_roles"]}
    base_read, base_lock = trial.read, trial.lib.lock

    def read(path):
        data = base_read(path)
        if path.resolve() not in role_by_file:
            return data
        role = role_by_file[path.resolve()]
        assert trial.lib.sha(path) == role["sha256"]
        assert data["query"]["trajectory_id"] == "current" and path.stem == role["blind_query_alias"]
        # The old evidence projector immediately emits the original `current` prompt alias.
        return {**data, "query": {**data["query"], "trajectory_id": role["blind_query_alias"]}}

    def lock(stage, files):
        return base_lock(stage, [Path(__file__).resolve(), *files])

    trial.read, trial.lib.lock = read, lock
    try:
        yield
    finally:
        trial.read, trial.lib.lock = base_read, base_lock


def main():
    trial.activate()
    for stage in ("plan", "generation"):
        trial.lib.verify(stage)
    with bind_query_roles():
        if not (trial.HERE / "scoring.lock.json").exists():
            trial.prepare_scoring()
        if (trial.HERE / "predictions.lock.json").exists():
            trial.lib.verify("predictions")
        else:
            trial.score()


if __name__ == "__main__":
    main()
