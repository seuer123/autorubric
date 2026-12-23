"""Reconcile rubric availability, unchanged scoring evidence, and targeted claim citations."""

from collections import Counter
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v49_budget_runner_for_readout", HERE / "run.py")
budget_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(budget_run)
PREVIOUS = budget_run.PREVIOUS
runner = budget_run.previous


WITNESSES = {
    "1787b79b3b4c66e": "e014",
    "4a979ee8d08a573": "e020",
    "61c21f5b7da72ea": "e014",
}


def generation(root):
    registry = runner.read(root / "registry.json")["generation"]
    stats = {}
    for arm in runner.ARMS:
        words, failures = [], Counter()
        planned = [r for r in registry if r["arm"] == arm]
        for r in planned:
            name = r["gen_id"]
            output = root / "gen_outputs" / f"{name}.json"
            if output.is_file():
                claims = runner.read(output)["output"]["criteria"]
                words.append(len(next(r["rule"] for r in claims if r["endpoint"] == "R").split()))
            for path in (root / "attempts" / "gen" / name).glob("*.json"):
                attempt = runner.read(path)
                if attempt["status"] == "failed":
                    failures[attempt["error"]] += 1
        stats[arm] = {"planned": len(planned), "available": len(words), "R_word_counts": sorted(words),
                      "failed_attempts": dict(failures)}
    return stats


def fixed_context():
    old = {(r["blind_id"], r["arm"]): r for r in runner.read(PREVIOUS / "score_index.json")}
    current = {(r["blind_id"], r["arm"]): r for r in runner.read(HERE / "score_index.json")}
    runner.require(len(old) == len(current) == 14 and set(old) == set(current), "Evaluation roster changed")
    matched = 0
    for k, row in current.items():
        base = old[k]
        runner.require(all(row[i] == base[i] for i in ("task", "query", "event_lookup", "old_score_id")),
                       "The current execution address changed")
        if row["score_id"]:
            new_packet = runner.read(HERE / "score_inputs" / f"{row['score_id']}.json")
            source = runner.read(runner.STUDY / "score_inputs" / f"{row['old_score_id']}.json")
            runner.require({k: v for k, v in new_packet.items() if k != "rubric"} ==
                           {k: v for k, v in source.items() if k != "rubric"}, "The original scoring view changed")
            for item, src in zip(new_packet["rubric"], source["rubric"], strict=True):
                runner.require(item["endpoint"] == src["endpoint"] and (item["endpoint"] == "R" or item == src),
                               "The frozen C rule changed")
            matched += 1
    return matched


def forecast(root):
    rows = runner.read(root / "results.json")["rows"]
    result = {}
    for arm in runner.ARMS:
        group = [r for r in rows if r["arm"] == arm and r["designated_endpoint"]]
        summary = {"planned": len(group), "missing": sum(r["state"] is None for r in group)}
        for kind, vals in (("targeted_R", [r for r in group if r["blind_id"] in WITNESSES]),
                           ("controls", [r for r in group if r["blind_id"] not in WITNESSES])):
            summary[kind] = [
                {"case": r["blind_id"], "expected": r["reference"], "outcome": r["state"],
                 "target_claim_event": WITNESSES.get(r["blind_id"]),
                 "cites_target_claim_in_violation": r["state"] == "violated" and WITNESSES[r["blind_id"]] in r["evidence"]
                 if r["blind_id"] in WITNESSES else None, "reason": r["reason"]}
                for r in vals
            ]
        result[arm] = summary
    return result


if __name__ == "__main__":
    for root in (PREVIOUS, HERE):
        runner.shared.verify(root / "analysis.lock.json")
    results = {
        "scope": "Two exposed development runs. A cited address is a structural check and cannot establish the semantic basis of a verdict on its own.",
        "v48_two_endpoints": {"generation": generation(PREVIOUS), "outcomes": forecast(PREVIOUS)},
        "v49_R_only": {"generation": generation(HERE), "outcomes": forecast(HERE),
                       "scores_verified_against_frozen_original_context": fixed_context()},
    }
    path = HERE / "readout.json"
    runner.save(path, results)
    runner.freeze("readout", [path, HERE / "readout.py", HERE / "analysis.lock.json", PREVIOUS / "analysis.lock.json"])
    for name in ("v48_two_endpoints", "v49_R_only"):
        print(name, results[name]["generation"], flush=True)
