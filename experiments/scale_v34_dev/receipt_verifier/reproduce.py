"""Recompute both control comparisons while preserving their measured CPU receipts."""

from argparse import ArgumentParser
from pathlib import Path

from receipt_punctuation import corrected_detector, smoke_check
import study_trial as base

VERIFIER = Path(__file__).resolve().parent


def without_observed_timing(value):
    if isinstance(value, dict):
        return {k: without_observed_timing(v) for k, v in value.items() if k != "added_cpu_ns"}
    if isinstance(value, list):
        return [without_observed_timing(v) for v in value]
    return value


def main():
    parser = ArgumentParser()
    parser.add_argument("suite", choices=("original", "aligned"))
    suite = parser.parse_args().suite
    if suite == "aligned":
        base.HERE = VERIFIER.parent / "receipt_aligned"
        base.CONTROLS = VERIFIER.parent / "receipt_aligned_controls"
        base.contradictions = corrected_detector()
        smoke_check(base.contradictions)
    base.activate()
    base.lib.verify("comparison")
    recorded = base.HERE / "comparison.json"
    sealed = without_observed_timing(base.read(recorded))
    save = base.lib.save

    def verify_or_save(path, result):
        if path == recorded:
            assert without_observed_timing(result) == sealed, "Recomputed results differ from the sealed comparison"
            return
        return save(path, result)

    base.lib.save = verify_or_save
    try:
        base.analyze()
    finally:
        base.lib.save = save
    base.lib.verify("comparison")
    print(f"Verified {suite} decision and proof results, with original CPU measurements preserved.")


if __name__ == "__main__":
    main()
