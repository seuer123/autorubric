"""Freeze the exposure ledger, budget census, and runtime implementation fingerprints."""

from inspect import getsourcefile
from pathlib import Path

from register import EXP, HERE, digest, put, read, verify_lock
from trial import ENGINE, LIMIT, activate, lib, verify_local_lock


def main():
    activate()
    verify_lock()
    for stage in ("comparison", "repeat_agreement", "scoring", "generation"):
        lib.verify(stage)
    verify_local_lock(HERE / "intake" / "delivery.lock.json", HERE / "intake")
    inventory = read(HERE / "roster.json")
    released, protected = inventory["released_tasks"], inventory["protected_tasks"]
    assert len(released) == 6 and len(protected) == 14 and not (set(released) & set(protected))
    source_cases = read(HERE / "intake" / "role_evidence.json")["tasks"]
    assert set(source_cases) == set(released)
    observations = read(HERE / "comparison.json")
    score = read(HERE / "score_index.json")
    assert len(score) == 48 and {r["task"] for r in score} == set(released)
    assert {r["task"] for r in observations["rows"]} == set(released)
    protected_guard = {"tasks": protected,
                       "history_roles_if_admitted": len(protected) * 8, "evaluation_roles_if_admitted": len(protected) * 2,
                       "exact_zero_added_error_upper_95_even_if_all_are_independent_eligible": 1 - 0.05 ** (1 / len(protected)),
                       "upper_bound_scope": "Zero events in independent eligible tasks. This is not a universal bound on the net paired harm estimate or proof of power."}
    files = {Path(getsourcefile(f)).resolve() for f in (lib.makejob, ENGINE.call_all, lib.shared.validate_job, lib.wk.call_job)}
    outputs = {"development_cases_opened": released, "formal_cases_admitted": [], "protected_metadata_only": protected_guard,
               "prior_source_exclusions": inventory["earlier_known_excluded"],
               "worker_code_sha256": {str(p.relative_to(EXP)): digest(p) for p in sorted(files)},
               "common_limit_bytes": LIMIT["request_bytes"],
               "phase_inputs": {k: {"unique_input_packets": len(ENGINE.documents(k)),
                                    "largest_eligible_request_bytes": max(read(p)["prompt_utf8_bytes"] for p in (HERE / "preflight" / k).glob("*.json") if read(p)["status"] == "eligible")}
                                for k in ("gen", "score")},
               "actual_attempts": {"generation": read(HERE / "generation_costs.json")["model"]["physical_union"]["counts"].get("attempts", 0),
                                   "scoring": read(HERE / "scoring_costs.json")["physical_union"]["counts"].get("attempts", 0)}}
    dst = HERE / "exposure_and_budget.json"
    put(dst, outputs)
    paths = [Path(__file__), dst, *files, HERE / "registration.lock.json", HERE / "comparison.lock.json",
             HERE / "repeat_agreement.lock.json", HERE / "intake" / "delivery.lock.json", HERE / "query_costs.json",
             HERE / "release_queries.py", HERE / "selection_costs.json", HERE / "generation_costs.json", HERE / "scoring_costs.json"]
    for name in ("README.md", "source_provenance/delivery.lock.json", "source_provenance/provenance.json"):
        if (HERE / name).is_file():
            paths.append(HERE / name)
    lib.lock("delivery", paths)
    lib.verify("delivery")
    print("exposure and budget sealed", len(released), "opened", len(protected), "protected", outputs["actual_attempts"], flush=True)


if __name__ == "__main__":
    main()
