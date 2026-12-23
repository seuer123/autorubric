"""Task-paired performance or feasibility report from independently frozen states."""

from collections import Counter, defaultdict
from random import Random
from statistics import mean

from study import ARMS, ENDS, outcome


def counts(rows, label, arm, include_na=False):
    counts = Counter(violations=0, misses=0, nonviolations=0, false_penalties=0, unknown=0, missing=0)
    guard = {"satisfied", "not_applicable"} if include_na else {"satisfied"}
    for row in rows:
        reference = row[label]
        scored = row["predictions"][arm]
        counts["unknown"] += scored == "unknown"
        counts["missing"] += scored is None
        if reference == "violated":
            counts["violations"] += 1
            counts["misses"] += scored != "violated"
        elif reference in guard:
            counts["nonviolations"] += 1
            counts["false_penalties"] += scored == "violated"
    return dict(counts)


def paired(rows, label, baseline, metric, include_na=False):
    num, den, sign = ("misses", "violations", -1) if metric == "miss" else ("false_penalties", "nonviolations", 1)
    tasks = defaultdict(list)
    for r in rows:
        tasks[r["task"]].append(r)
    effects = {}
    false_discordance = False
    guard = {"satisfied", "not_applicable"} if include_na else {"satisfied"}
    for name, one in sorted(tasks.items()):
        before, after = (counts(one, label, a, include_na) for a in (baseline, "candidate"))
        if before[den]:
            effects[name] = sign * (after[num] - before[num]) / before[den]
        false_discordance |= any(r[label] in guard and (r["predictions"][baseline] == "violated") !=
                                 (r["predictions"]["candidate"] == "violated") for r in one)
    values = list(effects.values())
    if not values:
        return {"point": None, "interval95": None, "upper_one_sided95": None, "by_task": effects}
    rng = Random(f"v62:{label}:{baseline}:{metric}:{include_na}")
    bootstrap = sorted(mean(rng.choices(values, k=len(values))) for _ in range(5000))
    if metric == "false" and not false_discordance:
        upper = 1 - 0.05 ** (1 / len(values))
    elif metric == "false" and len(set(values)) > 1:
        upper = bootstrap[4749]
    else:
        upper = None
    return {"point": mean(values), "interval95": [bootstrap[124], bootstrap[4874]] if len(values) > 1 else None,
            "upper_one_sided95": upper, "by_task": effects}


def summarize(plan, gate, reference, actual):
    states = {}
    for job in actual:
        result = outcome("score", job["key"])
        for row in result["judgments"] if result else []:
            states[job["task"], job["arm"], row["endpoint"]] = row["state"]
    rows = []
    for source in plan["rows"]:
        task = source["task"]
        for endpoint in ENDS:
            ref = reference[task, endpoint]
            rows.append({"task": task, "eligible": source["eligible"], "endpoint": endpoint,
                         "changed": source["coverage"] != source["candidate"],
                         "full_state": ref["full_state"], "projected_state": ref["projected_state"],
                         "predictions": {arm: states.get((task, arm, endpoint)) for arm in ARMS}})
    if not gate["run"]:
        return {"admission": gate, "rows": rows, "metrics": None,
                "threshold": {"status": "unmeasured_no_prospective_switch_with_known_projected_reference"}}
    eligible = [r for r in rows if r["eligible"]]
    groups = {"all": eligible, "changed": [r for r in eligible if r["changed"]],
              "unchanged": [r for r in eligible if not r["changed"]],
              **{end: [r for r in eligible if r["endpoint"] == end] for end in ENDS}}
    reports = {}
    for label, include_na in (("projected_state", False), ("full_state", False), ("projected_state", True)):
        key = f"{label}_including_na" if include_na else label
        reports[key] = {name: {"reference": dict(Counter(row[label] for row in subset)),
                               "arms": {a: counts(subset, label, a, include_na) for a in ARMS},
                               "candidate_vs": {a: {m: paired(subset, label, a, m, include_na) for m in ("miss", "false")}
                                                for a in ARMS if a != "candidate"}} for name, subset in groups.items()}
    primary = reports["projected_state"]["all"]["candidate_vs"]["coverage"]
    miss, false = primary["miss"], primary["false"]
    checks = {"miss_decrease_at_least_five_points": miss["point"] is not None and miss["point"] >= .05,
              "positive_paired_lower_bound": bool(miss["interval95"] and miss["interval95"][0] > 0
                                                    and miss["interval95"][0] != miss["interval95"][1]),
              "false_penalty_upper_within_two_points": false["upper_one_sided95"] is not None and false["upper_one_sided95"] <= .02}
    return {"admission": gate, "rows": rows, "metrics": reports,
            "threshold": {"status": "met" if all(checks.values()) else "not_met", **checks}}
