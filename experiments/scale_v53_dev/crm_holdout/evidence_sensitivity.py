"""Describe how results change with the model-visible evidence boundary."""

from argparse import ArgumentParser
from pathlib import Path

from analyze import ARMS, EXP, HERE, evaluate, read, require, seal, sha, stats

VALID = {"satisfied", "violated", "unknown", "not_applicable"}


def freeze():
    require(not (HERE / "predictions.lock.json").exists(), "Supplement must be fixed before predictions")
    paths = [Path(__file__), HERE / "analysis_design.lock.json", HERE / "protocol.json"]
    seal(HERE / "evidence_sensitivity_design.lock.json", {
        "files": {str(f.relative_to(EXP.parent)): sha(f) for f in paths},
        "scope": "Use only independently recorded execution_only_alternate_state under the already registered scope sensitivity. Preserve the primary truth labels. If a material required fact is decisive only in unavailable state, keep the projected-evidence label distinct, never promote unknown into primary accuracy.",
    })


def evaluate_scope():
    for name in ("analysis", "evidence_sensitivity_design"):
        stats.check_lock(HERE / f"{name}.lock.json", EXP.parent)
    original = read(HERE / "results.json")
    registration = read(HERE / "registration.json")
    strata = {int(k): v["stratum"] for k, v in registration["tasks"].items()}
    rows = original["rows"]
    pred = {((r["task"], "Q1", r["endpoint"]), arm): v for r in rows for arm, v in r["predictions"].items()}
    ref, changes = {}, []
    for r in rows:
        key = r["task"], "Q1", r["endpoint"]
        reference = r["reference"]
        base = reference["state"] if reference["strength"] == "direct" else "unknown"
        alternate = reference.get("execution_only_alternate_state")
        if alternate in VALID:
            ref[key] = alternate
            if base != alternate:
                changes.append({"task": key[0], "endpoint": key[2], "reference_with_scoped_state": base,
                                "reference_with_public_execution_only": alternate,
                                "reason": reference.get("execution_only_alternate_reason")})
        else:
            ref[key] = base
    require(len(rows) == 18 and len(ref) == 18 and len(pred) == 72, "The frozen position grid has changed")
    result = {"scope": "Observed-evidence sensitivity only; original primary truth labels unchanged.",
              "changed_reference_positions": changes,
              "overall": evaluate(pred, ref, strata, "visible_evidence"),
              "D": evaluate(pred, {k: v for k, v in ref.items() if k[2] == "D"}, strata, "visible_D"),
              "R": evaluate(pred, {k: v for k, v in ref.items() if k[2] == "R"}, strata, "visible_R")}
    out = HERE / "evidence_sensitivity.json"
    seal(out, result)
    seal(HERE / "evidence_sensitivity.lock.json",
         {"files": {str(path.relative_to(EXP.parent)): sha(path) for path in
                    (out, HERE / "evidence_sensitivity_design.lock.json", HERE / "analysis.lock.json")}})
    print("Execution-only alternative changed", len(changes), "reference positions", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "analyze"))
    args = parser.parse_args()
    freeze() if args.stage == "freeze" else evaluate_scope()
