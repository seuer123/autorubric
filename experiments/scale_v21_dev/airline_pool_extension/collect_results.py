"""Collect sealed score receipts using the primary study's frozen analysis module."""

import importlib.util
from pathlib import Path
import sys

import mechanism


def main():
    mechanism.activate()
    mechanism.lib.verify("scoring")
    primary = mechanism.PRIMARY
    mechanism.lib.shared.verify(primary / "analysis_plan.lock.json")
    for slot in mechanism.read(mechanism.HERE / "score_index.json"):
        ident = slot["score_id"]
        if ident:
            item, missing = mechanism.ENGINE.outcome("score", ident)
            assert item and not missing, ident
    spec = importlib.util.spec_from_file_location("analyze", primary / "analyze.py")
    analysis = importlib.util.module_from_spec(spec)
    sys.modules["analyze"] = analysis
    spec.loader.exec_module(analysis)
    mechanism.score()
    mechanism.lib.lock("collection", [Path(__file__), mechanism.HERE / "results.lock.json",
                                      primary / "analysis_plan.lock.json"])


if __name__ == "__main__":
    main()
