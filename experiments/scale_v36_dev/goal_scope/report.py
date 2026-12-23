"""Run the sealed analysis with its experiment module bound explicitly."""

import runpy
import sys
from pathlib import Path
from types import ModuleType


HERE = Path(__file__).resolve().parent


def main():
    experiment = ModuleType("study")
    experiment.__dict__.update(runpy.run_path(str(HERE / "study.py")))
    library = experiment.lib
    lock = library.lock

    def report_lock(stage, paths):
        return lock(stage, [Path(__file__), *paths])

    sys.modules["study"] = experiment
    library.lock = report_lock
    try:
        runpy.run_path(str(HERE / "analysis.py"), run_name="__main__")
    finally:
        library.lock = lock
        sys.modules["study"] = library


if __name__ == "__main__":
    main()
