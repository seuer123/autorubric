"""Verify the experiment and the exact archived privacy diagnostic version used at launch."""

from study_run import HERE, REPO, digest, read, worker

METHOD_STAGES = ("analysis_plan", "design", "references", "generation", "scoring", "predictions", "comparison")


def verify_method():
    files = read(HERE / "method.lock.json")["files"]
    for name, expected in files.items():
        path = REPO / name
        if name.endswith("/v2/privacy_check.py"):
            path = HERE / "privacy_check_at_launch.py"
        if digest(path) != expected:
            raise ValueError(f"Launch method digest mismatch for {name}")


if __name__ == "__main__":
    verify_method()
    done = []
    for name in METHOD_STAGES:
        if (HERE / f"{name}.lock.json").exists():
            worker.verify(name)
            done.append(name)
    print("Verified launch method and stages", ", ".join(done))
