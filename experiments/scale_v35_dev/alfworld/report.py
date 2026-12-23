"""Reproduce the frozen comparison with its report-path binding supplied."""

from pathlib import Path

import adjudication
import analyze
import trial


def main():
    trial.activate()
    trial.read = adjudication.source_read
    trial.read_references = analyze.read_references = adjudication.normalized
    analyze.Path = Path

    def locked(stage, paths):
        return adjudication.LOCK(stage, [Path(__file__), Path(adjudication.__file__), *paths])

    trial.lib.lock = locked
    try:
        analyze.main()
    finally:
        trial.lib.lock = adjudication.LOCK


if __name__ == "__main__":
    main()
