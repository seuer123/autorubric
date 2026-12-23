"""Run the sealed comparison with each upstream manifest's path convention."""

from pathlib import Path

import analyze
from register import HERE, bind, read
from study_io import key


def main():
    chain = [HERE / "analysis_plan.lock.json", HERE / "analysis_implementation.lock.json"]
    for path in [*chain, HERE / "scoring.lock.json", HERE / "predictions.lock.json"]:
        analyze.check_lock(path, analyze.REPO)

    for row in read(HERE / "score_index.json")["rows"]:
        if row["preflight"] != "eligible":
            continue
        job = row["score_id"]
        packet = read(HERE / "score_inputs" / f"{job}.json")
        assert key(packet) == job and key({k: v for k, v in packet.items() if k != "rubric"}) == row["common_query_sha256"]

    original = analyze.lock_file
    support_lock = HERE / "oro_support" / "support.lock.json"

    def bound(path, base, required=()):
        return original(path, path.parent if path == support_lock else base, required)

    analyze.lock_file = bound
    analyze.bind = lambda files: bind([*files, *chain, Path(__file__).resolve()])
    analyze.main()


if __name__ == "__main__":
    main()
