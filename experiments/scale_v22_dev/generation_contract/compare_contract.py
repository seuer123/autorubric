"""Recompute quality and availability without changing any reference label."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from contract_run import ARMS, HERE, LENGTH_ONLY, PLAN, SOURCES, STRUCTURED, activate, lib, load, save


def metrics(rows, state_key):
    reference = Counter(r["reference"] for r in rows)
    output = Counter(r[state_key] for r in rows)
    return {
        "exact": [sum(r[state_key] == r["reference"] for r in rows), len(rows)],
        "miss": [sum(r["reference"] == "violated" and r[state_key] != "violated" for r in rows), reference["violated"]],
        "false_penalty": [sum(r["reference"] == "satisfied" and r[state_key] == "violated" for r in rows), reference["satisfied"]],
        "unknown_to_violation": [sum(r["reference"] == "unknown" and r[state_key] == "violated" for r in rows), reference["unknown"]],
        "abstention": [output["unknown"], len(rows)],
        "missing": [output[None], len(rows)],
        "resolved_applicable": [sum(r["reference"] in ("violated", "satisfied") and r[state_key] in ("violated", "satisfied")
                                    for r in rows), reference["violated"] + reference["satisfied"]],
    }


def paired_differences(rows, candidate, control):
    grid = defaultdict(dict)
    for row in rows:
        grid[(row["task"], row["query"], row["endpoint"])][row["arm"]] = row
    reduction, penalties, changes = defaultdict(list), defaultdict(list), []
    for ident, arms in sorted(grid.items()):
        assert set(arms) == set(ARMS)
        b, a = arms[control], arms[candidate]
        assert a["reference"] == b["reference"]
        delta = int(a["state"] == "violated") - int(b["state"] == "violated")
        if a["reference"] == "violated":
            reduction[ident[0]].append(delta)
        if a["reference"] == "satisfied":
            penalties[ident[0]].append(delta)
        if a["state"] != b["state"]:
            changes.append({"task": ident[0], "query": ident[1], "endpoint": ident[2], "reference": a["reference"],
                            "strength": a["strength"], "control": b["state"], "candidate": a["state"]})
    return {"miss_reduction": interval(reduction), "false_penalty_increase": interval(penalties), "changes": changes}


def interval(values):
    means = {key: sum(v) / len(v) for key, v in sorted(values.items())}
    if not means:
        return {"estimate": None, "interval95": None, "tasks": 0}
    sequence = list(means.values())
    n = len(sequence)
    rng = Random(221204)
    empirical = sorted(sum(rng.choices(sequence, k=n)) / n for _ in range(10000))
    return {"estimate": sum(sequence) / n, "interval95": [empirical[250], empirical[9749]],
            "tasks": n, "by_task": means}


def row_key(r):
    return r["task"], r["query"], r["endpoint"], r["arm"]


def source_rows(domain):
    src = SOURCES[domain]
    path = src / ("comparison.json" if domain == "primary" else "results.json")
    lock = src / ("comparison.lock.json" if domain == "primary" else "results.lock.json")
    lib.shared.verify(lock)
    rows = load(path)["rows"]
    mapped = {row_key(r): r for r in rows}
    assert len(mapped) == len(rows)
    return mapped


def states_by_arm(rows, which):
    return {a: metrics([r for r in rows if r["arm"] == a], which) for a in ARMS}


def generation_summary(new):
    source_index = {d: load(SOURCES[d] / "rubrics.json") for d in SOURCES}
    old_success = Counter()
    recovered, introduced = [], []
    for row in new:
        domain, task, arm, ident = (row[k] for k in ("source", "task", "arm", "prior_gen"))
        old = source_index[domain][task][arm]
        assert old["gen_id"] == ident
        returned = old["rubric"] is not None
        old_success[domain, arm] += int(returned)
        if returned != (row["rubric"] is not None):
            (introduced if returned else recovered).append([domain, task, arm, ident, row["gen_id"]])
    old = {d: {a: old_success[d, a] for a in ARMS} for d in SOURCES}
    current = {d: {a: sum(r["rubric"] is not None for r in new if r["source"] == d and r["arm"] == a)
                   for a in ARMS} for d in SOURCES}
    return {"before_valid": old, "after_valid": current, "recovered": recovered, "newly_missing": introduced}


def diagnostic(new, control):
    structured = {r["gen_id"]: r for r in new if r["source"] == "primary"}
    rows = []
    for legacy in control:
        mate = structured[legacy["gen_id"]]
        assert mate["prior_gen"] == legacy["prior_gen"]
        a = HERE / STRUCTURED / "gen_inputs" / f"{legacy['gen_id']}.json"
        b = HERE / LENGTH_ONLY / "gen_inputs" / f"{legacy['gen_id']}.json"
        assert a.read_bytes() == b.read_bytes()
        rows.append({"old_outcome": legacy["arm"], "prior_id": legacy["prior_gen"], "same_packet": legacy["gen_id"],
                     "length_only": legacy["missing"], "structured": mate["missing"],
                     "length_only_words": [len(r["rule"].split()) for r in legacy["rubric"] or []],
                     "structured_words": [len(r["rule"].split()) for r in mate["rubric"] or []]})
    return rows


def freeze():
    source_locks = [SOURCES[d] / stage for d, stage in
                    (("primary", "comparison.lock.json"), ("expanded", "results.lock.json"))]
    for path in source_locks:
        lib.shared.verify(path)
    lib.old.register0(HERE / "analysis_plan.lock.json", [Path(__file__), HERE / "protocol.json", *source_locks])


def analyze():
    structured = activate(STRUCTURED)
    lib.verify("predictions")
    lib.shared.verify(HERE / "analysis_plan.lock.json")
    control = HERE / LENGTH_ONLY
    lib.shared.verify(control / "generation.lock.json")
    attempted = load(structured / "rubrics.json")
    rows = load(structured / "predictions.json")
    result = {"scope": PLAN["scope"], "generation": generation_summary(attempted),
              "transport_diagnostic": diagnostic(attempted, load(control / "rubrics.json")), "cohorts": {}}
    for domain in SOURCES:
        prior = source_rows(domain)
        relevant = [r for r in rows if r["source"] == domain]
        assert len(relevant) == len(prior) == len({row_key(r) for r in relevant})
        combined = []
        for current in relevant:
            historical = prior[row_key(current)]
            combined.append({**current, "archived_state": historical["state"], "archived_missing": historical["missing"],
                             "reference": historical["reference"], "strength": historical["strength"]})
        grid = defaultdict(list)
        for row in combined:
            grid[row_key(row)[:3]].append(row)
        common = [r for cell in grid.values() if all(r["state"] is not None for r in cell) for r in cell]
        direct = [r for r in combined if r["strength"] == "direct"]
        result["cohorts"][domain] = {
            "before": states_by_arm(combined, "archived_state"), "after": states_by_arm(combined, "state"),
            "new_common_returns": states_by_arm(common, "state"), "new_direct_only": states_by_arm(direct, "state"),
            "new_whole_method": paired_differences(combined, "evidence_boundary", "coverage"),
            "new_selection_only": paired_differences(combined, "evidence_generic", "coverage"),
            "new_boundary_only": paired_differences(combined, "evidence_boundary", "evidence_generic"),
            "new_random_vs_coverage": paired_differences(combined, "random", "coverage"),
            "rows": combined,
        }
        print(domain, "before", result["cohorts"][domain]["before"])
        print(domain, "after", result["cohorts"][domain]["after"])
    result["costs"] = {
        "new_generation": load(structured / "generation_costs.json"),
        "new_scoring": load(structured / "scoring_costs.json"),
        "transport_diagnostic": load(control / "generation_costs.json"),
        "archived": {d: load(src / "costs.json") for d, src in SOURCES.items()},
    }
    output = HERE / "comparison.json"
    save(output, result)
    lib.old.register0(HERE / "comparison.lock.json", [output, HERE / "analysis_plan.lock.json",
                      structured / "predictions.lock.json", control / "generation.lock.json"])
    print("generation", result["generation"])
    print("transport", [(r["old_outcome"], r["length_only"], r["structured"])
                        for r in result["transport_diagnostic"]])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("freeze", "analyze"))
    {"freeze": freeze, "analyze": analyze}[parser.parse_args().phase]()
