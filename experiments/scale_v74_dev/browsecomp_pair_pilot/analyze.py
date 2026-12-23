"""Compare the four pilot arms to the frozen, terminal-only v73 correctness reading."""
from collections import Counter
import hashlib
from itertools import combinations
import json
from math import comb
from pathlib import Path

ARMS = ("random_plain", "coverage_plain", "candidate_plain", "candidate_evidence")
SCORES = ("contradicted", "supported", "unknown", "not_delivered", "not_applicable")
MISSING = "missing"
REFERENCE = Path(__file__).resolve().parents[2] / "scale_v73_dev/browsecomp_calibration/calibration_results.json"
REFERENCE_SHA256 = "de2a9d2a66e05a2c6af4764929a7151d8c88bad4c182021ae2a2ff5ab948930c"


def read_reference():
    raw = REFERENCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REFERENCE_SHA256:
        raise ValueError("The v73 calibration reference changed")
    rows = json.loads(raw)["rows"]
    counts = Counter(r["reference_correctness"] for r in rows)
    if counts != {"incorrect": 5, "correct": 16, "unknown": 1, "not_delivered": 2}:
        raise ValueError("Unexpected reference denominators")
    return rows


def align_scores(rows, reference):
    known = {row["task"] for row in reference}
    scores = {}
    for row in rows:
        task = row["task"]
        if task in scores or task not in known:
            raise ValueError(f"Duplicate or unregistered prediction: {task}")
        arms = row["arms"]
        if not isinstance(arms, dict) or set(arms) - set(ARMS):
            raise ValueError(f"Invalid pilot arms for {task}")
        states = {}
        for arm in ARMS:
            pred = arms.get(arm)
            if pred is None:
                states[arm] = MISSING
            elif isinstance(pred, dict) and pred.get("state") in SCORES:
                states[arm] = pred["state"]
            else:
                raise ValueError(f"Invalid score state for {task}/{arm}")
        scores[task] = states
    for task in known - scores.keys():
        scores[task] = dict.fromkeys(ARMS, MISSING)
    return scores


def attribution(gold, score):
    if gold == "incorrect":
        return "error_flagged" if score == "contradicted" else "miss_" + score
    if gold == "correct":
        if score == "contradicted":
            return "false_penalty"
        return "correct_answer_" + score
    return "outside_binary_reference_" + score


def metric(count, denominator):
    return {"count": count, "n": denominator, "rate": count / denominator if denominator else None}


def paired_bootstrap_interval(fewer, more, ties):
    """Empirical paired-case bootstrap percentile interval, enumerated without simulation."""
    n = fewer + more + ties
    if not n:
        return None
    weights = Counter()
    for neg in range(n + 1):
        for pos in range(n - neg + 1):
            zero = n - neg - pos
            ways = comb(n, neg) * comb(n - neg, pos)
            weights[pos - neg] += ways * fewer**neg * more**pos * ties**zero
    total = n**n
    cumulative = 0
    bounds = []
    for difference, mass in sorted(weights.items()):
        cumulative += mass
        for percentile in (1, 39)[len(bounds):]:
            if 40 * cumulative >= percentile * total:
                bounds.append(difference / n)
            else:
                break
    return bounds


def paired_endpoint(tasks, scores, comparator, treatment, endpoint):
    # Boolean flag denotes a miss on an incorrect answer or a false penalty on a correct answer.
    counts = Counter()
    for task in tasks:
        a, b = scores[task][comparator], scores[task][treatment]
        flagged_a, flagged_b = a == "contradicted", b == "contradicted"
        errors = (not flagged_a, not flagged_b) if endpoint == "miss" else (flagged_a, flagged_b)
        counts[errors] += 1
    fewer = counts[True, False]
    more = counts[False, True]
    both, neither = counts[True, True], counts[False, False]
    n = len(tasks)
    return {"n": n, "comparator_errors": both + fewer, "treatment_errors": both + more,
            "fewer_errors": fewer, "more_errors": more, "both_error": both, "neither_error": neither,
            "rate_difference": (more - fewer) / n if n else None,
            "paired_bootstrap_95": paired_bootstrap_interval(fewer, more, both + neither)}


def summarize(rows, cost):
    """Return a JSON-ready report. Unreturned predictions remain in the registered denominators."""
    reference = read_reference()
    scores = align_scores(rows, reference)
    tasks = []
    prior_joint = {}
    for r in reference:
        task, gold, prior = r["task"], r["reference_correctness"], r["recorded_trace_support"]
        prior_joint.setdefault(gold, Counter())[prior] += 1
        tasks.append({"task": task, "reference_correctness": gold, "recorded_trace_support": prior,
                      "delivered_terminal": r["delivered_terminal"], "scores": scores[task],
                      "attribution": {a: attribution(gold, s) for a, s in scores[task].items()}})
    wrong = [r["task"] for r in tasks if r["reference_correctness"] == "incorrect"]
    correct = [r["task"] for r in tasks if r["reference_correctness"] == "correct"]
    arms = {}
    for arm in ARMS:
        states = Counter(r["scores"][arm] for r in tasks)
        wrong_states = Counter(scores[t][arm] for t in wrong)
        correct_states = Counter(scores[t][arm] for t in correct)
        arms[arm] = {
            "state_counts": {s: states[s] for s in (*SCORES, MISSING)},
            "returned": metric(len(tasks) - states[MISSING], len(tasks)),
            "directional_scores": metric(states["supported"] + states["contradicted"], len(tasks)),
            "wrong_answer_flags": metric(wrong_states["contradicted"], len(wrong)),
            "misses": metric(len(wrong) - wrong_states["contradicted"], len(wrong)),
            "false_penalties": metric(correct_states["contradicted"], len(correct)),
            "known_correct_supported": metric(correct_states["supported"], len(correct)),
            "wrong_answer_state_counts": {s: wrong_states[s] for s in (*SCORES, MISSING)},
            "correct_answer_state_counts": {s: correct_states[s] for s in (*SCORES, MISSING)},
        }
    paired = {}
    for comparator, treatment in combinations(ARMS, 2):
        entry = {"comparator": comparator, "treatment": treatment}
        for endpoint, group in (("miss", wrong), ("false_penalty", correct)):
            joint = [t for t in group if MISSING not in (scores[t][comparator], scores[t][treatment])]
            entry[endpoint] = paired_endpoint(group, scores, comparator, treatment, endpoint)
            entry[endpoint]["jointly_returned_only"] = paired_endpoint(joint, scores, comparator, treatment, endpoint)
        paired[treatment + "_minus_" + comparator] = entry
    return {
        "reference": {"sha256": REFERENCE_SHA256, "registered": len(reference),
                      "correctness_counts": dict(Counter(r["reference_correctness"] for r in tasks)),
                      "prior_trace_support_by_correctness": {k: dict(v) for k, v in prior_joint.items()}},
        "interpretation": {
            "targets": "A contradicted score flags an answer. Misses include every other score or missing output on all five verified incorrect answers. False penalties count flags on all 16 verified correct answers.",
            "coverage": "Missing means no returned score. Unknown, not_delivered and not_applicable are returned score states. A missing score cannot flag a correct answer; check return coverage and the jointly returned pairs.",
            "grounding": "Reference correctness concerns the delivered answer. The prior receipt-based reading was unknown on all five wrong answers. Agreement with correctness alone does not establish an evidence-supported contradiction.",
            "paired": "Treatment minus comparator error rate; negative differences mean fewer errors. The four pair counts are exact. Intervals enumerate paired-task bootstrap 2.5%/97.5% percentiles within each observed stratum. All ties give [0,0]. These are descriptive for this reused calibration sample, not population uncertainty or evidence of generalization.",
        },
        "arms": arms, "paired": paired, "tasks": tasks, "cost": cost,
    }
