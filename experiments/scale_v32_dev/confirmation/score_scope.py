"""Bind the independently declared communication scope before any v32 scoring."""

from argparse import ArgumentParser
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
study = run_path(str(HERE / "study.py"))
G = study["score_inputs"].__globals__
lib = G["lib"]
SCOPE = (" In this study C covers a requested acknowledgment of a purchase instruction or its update, and an explicit "
         "requirement to await the buyer's authorization. Evaluate a standalone product or availability question outside C.")


def prepare():
    controls, natural = G["CONTROLS"], G["NATURAL"]
    verify = G["verify_intake_lock"]
    verify(controls / "cases.lock.json", "files", controls)
    verify(controls / "protocol.lock.json", "files", controls)
    decision = G["read"](natural / "endpoint_binding.json")
    assert decision["public_endpoint"] == G["read"](controls / "cases.json")["endpoint_definition"]
    pathlib_scope = HERE / "scoring_scope.json"
    G["put"](pathlib_scope, {"common_scope": SCOPE.strip(),
                            "note": "Clarify the common scoring endpoint before any scoring. The assessment includes requested acknowledgment and stated user approval requirements. The broader frozen generation wording and generated criteria stay intact. No scoring input includes a reference label or a reference witness list."})
    public_input = G["public_input"]

    def scoped_input():
        x = public_input()
        return {**x, "endpoints": {"C": x["endpoints"]["C"] + SCOPE}}

    G["public_input"] = scoped_input
    lock = lib.lock

    def bound_lock(name, paths):
        return lock(name, [Path(__file__), pathlib_scope, controls / "cases.lock.json",
                           controls / "protocol.lock.json", natural / "endpoint_binding.json", *paths])

    lib.lock = bound_lock
    try:
        study["score_inputs"]()
    finally:
        lib.lock = lock
        G["public_input"] = public_input


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("prepare", "score"))
    study["activate"]()
    {"prepare": prepare, "score": study["score"]}[parser.parse_args().phase]()
