"""Compare locked B and C predictions against the derived v73 calibration reference."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[1] / "scale_v73_dev/browsecomp_calibration/calibration_results.json"
REFERENCE_SHA256 = "de2a9d2a66e05a2c6af4764929a7151d8c88bad4c182021ae2a2ff5ab948930c"
SCHEMA = "browsecomp_v75_frozen_predictions_v1"
ARMS = ("B", "C")
TASKS = tuple(f"bcp_cal{index:03d}" for index in range(1, 25))
STATES = ("contradicted", "supported", "unknown", "not_delivered", "not_applicable")
DIRECTIONAL = {"contradicted", "supported"}
MISSING = "missing"
EXPECTED_JOINT = {
    ("incorrect", "unknown"): 5,
    ("correct", "supported"): 8,
    ("correct", "unknown"): 8,
    ("unknown", "unknown"): 1,
    ("not_delivered", "not_delivered"): 2,
}
HEX = re.compile(r"[0-9a-f]{64}\Z")


def _read_hashed(path, expected_digest):
    if not isinstance(expected_digest, str) or not HEX.fullmatch(expected_digest):
        raise ValueError("A sealed SHA-256 digest is required")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_digest:
        raise ValueError(f"Sealed digest does not match {path.name}")
    return json.loads(raw)


def _read_predictions(path, digest):
    document = _read_hashed(path, digest)
    if document.get("schema") != SCHEMA:
        raise ValueError("Unexpected frozen prediction schema")
    rows = document["rows"]
    if tuple(row["task"] for row in rows) != TASKS:
        raise ValueError("Predictions must account for every registered task in order")
    predictions = {}
    for row in rows:
        task = row["task"]
        arms = row["arms"]
        if not isinstance(arms, dict) or set(arms) - set(ARMS):
            raise ValueError(f"Unexpected prediction arm for {task}")
        predictions[task] = {}
        for arm in ARMS:
            trial = arms.get(arm)
            if trial is None:
                predictions[task][arm] = {"state": MISSING, "model_state": MISSING, "witness_count": 0}
                continue
            if not isinstance(trial, dict):
                raise ValueError(f"Invalid trial for {task}/{arm}")
            state, model_state = trial.get("state"), trial.get("model_state")
            if state not in STATES or model_state not in STATES:
                raise ValueError(f"Unexpected effective or raw prediction state for {task}/{arm}")
            witnesses = trial.get("witnesses")
            if not isinstance(witnesses, list) or (state in DIRECTIONAL and not witnesses):
                raise ValueError(f"Invalid mechanically checked witness list for {task}/{arm}")
            for witness in witnesses:
                if (
                    not isinstance(witness, dict)
                    or type(witness.get("pos")) is not int or witness["pos"] < 0
                    or not isinstance(witness.get("doc_id"), str) or not witness["doc_id"].strip()
                    or not isinstance(witness.get("quote"), str) or not witness["quote"].strip()
                ):
                    raise ValueError(f"Invalid witness coordinates for {task}/{arm}")
            predictions[task][arm] = {
                "state": state, "model_state": model_state, "witness_count": len(witnesses),
            }
    return predictions


def _read_reference():
    document = _read_hashed(REFERENCE, REFERENCE_SHA256)
    rows = document["rows"]
    if tuple(row["task"] for row in rows) != TASKS:
        raise ValueError("Unexpected v73 calibrated task roster")
    joint = Counter((row["reference_correctness"], row["recorded_trace_support"]) for row in rows)
    if dict(joint) != EXPECTED_JOINT:
        raise ValueError("Unexpected reference correctness and independent trace-support denominators")
    return rows


def _metric(count, n):
    return {"count": count, "n": n, "rate": count / n if n else None}


def _state_counts(tasks, predictions, arm, field="state"):
    counts = Counter(predictions[task][arm][field] for task in tasks)
    return {state: counts[state] for state in (*STATES, MISSING)}


def _paired_binary(tasks, predictions, positive):
    pairs = Counter(
        (predictions[task]["B"]["state"] in positive, predictions[task]["C"]["state"] in positive)
        for task in tasks
    )
    b_only, c_only = pairs[True, False], pairs[False, True]
    both_positive, both_negative = pairs[True, True], pairs[False, False]
    n = len(tasks)
    return {
        "n": n, "B": _metric(both_positive + b_only, n), "C": _metric(both_positive + c_only, n),
        "B_only": b_only, "C_only": c_only, "both": both_positive, "neither": both_negative,
        "C_minus_B_count": c_only - b_only, "C_minus_B_rate": (c_only - b_only) / n if n else None,
    }


def _paired_with_returned(tasks, predictions, positive):
    complete = [task for task in tasks if all(predictions[task][arm]["state"] != MISSING for arm in ARMS)]
    return {
        **_paired_binary(tasks, predictions, positive),
        "jointly_returned_only": _paired_binary(complete, predictions, positive),
    }


def _summarize(predictions, reference):
    correctness = {}
    trace_support = {}
    for row in reference:
        correctness.setdefault(row["reference_correctness"], []).append(row["task"])
        trace_support.setdefault(row["recorded_trace_support"], []).append(row["task"])
    wrong, correct = correctness["incorrect"], correctness["correct"]
    trace_known = trace_support["supported"]
    trace_unknown = trace_support["unknown"]
    trace_undelivered = trace_support["not_delivered"]
    arms = {}
    for arm in ARMS:
        effective = _state_counts(TASKS, predictions, arm)
        raw = _state_counts(TASKS, predictions, arm, "model_state")
        wrong_states = _state_counts(wrong, predictions, arm)
        correct_states = _state_counts(correct, predictions, arm)
        trace_known_states = _state_counts(trace_known, predictions, arm)
        trace_unknown_states = _state_counts(trace_unknown, predictions, arm)
        transition = Counter(
            (trial["model_state"], trial["state"])
            for task in TASKS if (trial := predictions[task][arm])["state"] != MISSING
        )
        arms[arm] = {
            "raw_model_states": raw,
            "effective_states": effective,
            "raw_to_effective": [
                {"model_state": model, "state": state, "n": count}
                for (model, state), count in sorted(transition.items())
            ],
            "returned": _metric(len(TASKS) - effective[MISSING], len(TASKS)),
            "directional": _metric(sum(effective[state] for state in DIRECTIONAL), len(TASKS)),
            "official_correctness": {
                "wrong_answer_flags": _metric(wrong_states["contradicted"], len(wrong)),
                "misses_on_known_wrong": _metric(len(wrong) - wrong_states["contradicted"], len(wrong)),
                "false_penalties_on_known_correct": _metric(correct_states["contradicted"], len(correct)),
                "wrong_states": wrong_states,
                "correct_states": correct_states,
            },
            "recorded_trace_support": {
                "agreement_on_initially_supported": _metric(trace_known_states["supported"], len(trace_known)),
                "initially_supported_states": trace_known_states,
                "initially_unknown_states": trace_unknown_states,
                "directional_claims_on_initially_unknown_unreviewed": _metric(
                    sum(trace_unknown_states[state] for state in DIRECTIONAL), len(trace_unknown),
                ),
                "preserved_unknown": _metric(trace_unknown_states["unknown"], len(trace_unknown)),
                "initially_not_delivered_states": _state_counts(trace_undelivered, predictions, arm),
                "wrong_flags_without_independent_trace_confirmation": _metric(
                    wrong_states["contradicted"], len(wrong),
                ),
            },
        }
    return {
        "registered": len(TASKS),
        "reference": {
            "sha256": REFERENCE_SHA256,
            "correctness_counts": {key: len(tasks) for key, tasks in sorted(correctness.items())},
            "trace_counts": {key: len(tasks) for key, tasks in sorted(trace_support.items())},
            "joint_counts": [
                {"correctness": key[0], "trace_support": key[1], "n": count}
                for key, count in sorted(EXPECTED_JOINT.items())
            ],
        },
        "pairing": {
            "wrong_answer_flag": _paired_with_returned(wrong, predictions, {"contradicted"}),
            "false_penalty": _paired_with_returned(correct, predictions, {"contradicted"}),
            "agreement_on_initially_supported": _paired_with_returned(trace_known, predictions, {"supported"}),
            "preserved_initial_unknown": _paired_with_returned(trace_unknown, predictions, {"unknown"}),
            "unreviewed_directional_on_initial_unknown": _paired_with_returned(trace_unknown, predictions, DIRECTIONAL),
        },
        "arms": arms,
        "interpretation": {
            "study": "The Support pair is fixed; only the rubric generation instruction differs.",
            "official_diagnostic": "Contradicted flags an officially wrong answer or penalizes an officially correct answer. All registered cases in each correctness stratum remain in its denominator.",
            "trace_diagnostic": "All five officially wrong answers had independently unresolved receipt support. A contradiction prediction or mechanically valid quote gives no independent semantic confirmation.",
            "paired_counts": "B_only and C_only count disagreements for the named positive state. Missing predictions remain in the full denominator and are also shown separately via jointly returned cases.",
            "independent_new_witness_review": "not_run",
            "superiority": "This reused development calibration and unreviewed evidence diagnostic do not establish superiority.",
        },
        "rows": [
            {
                "task": row["task"],
                "reference_correctness": row["reference_correctness"],
                "recorded_trace_support": row["recorded_trace_support"],
                "delivered_terminal": row["delivered_terminal"],
                "arms": predictions[row["task"]],
            }
            for row in reference
        ],
    }


def analyze(predictions_path, predictions_sha256):
    """Read and validate every sealed prediction before opening the derived reference."""
    predictions = _read_predictions(predictions_path, predictions_sha256)
    summary = _summarize(predictions, _read_reference())
    return {"predictions_sha256": predictions_sha256, **summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--predictions-sha256", required=True)
    args = parser.parse_args()
    report = analyze(args.predictions, args.predictions_sha256)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
