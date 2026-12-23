"""Run the frozen receipt verifier on a separate STATE-vocabulary control suite."""

from argparse import ArgumentParser
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
VERIFIER = HERE.parent / "receipt_verifier"
sys.path.insert(0, str(VERIFIER))

from receipt_punctuation import corrected_detector, smoke_check
import study_trial as base


base.HERE = HERE
base.CONTROLS = HERE.parent / "receipt_aligned_controls"
base.contradictions = corrected_detector()


def freeze():
    # The original scoring pipeline and the verified punctuation amendment supply one immutable verifier.
    base.lib.shared.verify(VERIFIER / "punctuation_amendment.lock.json")
    base.lib.shared.verify(base.PILOT / "delivery.lock.json")
    smoke_check(base.contradictions)
    baseline = base.read(base.PILOT / "protocol.json")
    plan = {"study": "New synthetic control suite with native STATE vocabulary, separate from the initial broader cross-schema controls.",
            "sequence": "Lock original verifier, fix punctuation using a hand-authored smoke case, then request independent controls with the vocabulary of update_booking, cancel_booking and get_booking. Do not adapt detector or judge from these control cases.",
            "matched_comparison": "Same frozen v33 strong-coverage report rule and scorer for both conditions; same physical outputs. Candidate may promote a claim only with an independently verified, identity-, phase-, field- and currency-matched literal contradiction.",
            "boundaries": "This is a prospective mechanism coverage test on synthetic inputs, not a new natural holdout or generalization effect. Reuse and report the known natural v33 receipts separately. Keep all fourteen protected STATE cases unopened.",
            "limits": baseline["limits"]}
    base.lib.save(HERE / "protocol.json", plan)
    base.lib.lock("protocol", [Path(__file__), HERE / "protocol.json", VERIFIER / "punctuation_amendment.lock.json",
                              VERIFIER / "study_trial.py", VERIFIER / "verify_receipts.py", VERIFIER / "receipt_punctuation.py",
                              base.PILOT / "delivery.lock.json", base.CONTROLS / "cases.lock.json"])
    print("STATE-vocabulary cohort protocol frozen", flush=True)


if __name__ == "__main__":
    actions = {"freeze": freeze, "prepare": base.prepare, "score": base.score, "analyze": base.analyze}
    cli = ArgumentParser()
    cli.add_argument("phase", choices=actions)
    base.activate()
    actions[cli.parse_args().phase]()
