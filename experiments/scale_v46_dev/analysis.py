"""Join sealed independent references and forecasts, retaining the whole prospective grid."""

from collections import Counter, defaultdict
from random import Random
from statistics import mean

from cohort import HERE, need, read
from experiment import ARMS, LANES, QUERY, activate, lib, projected, read_material, registration, verify_files


NONVIOLATED = {"satisfied", "not_applicable"}
STATES = NONVIOLATED | {"unknown", "violated", "technical_missing"}
CONTRASTS = (("candidate", "coverage"), ("candidate", "random"), ("candidate", "same_pair"), ("same_pair", "coverage"))


def endpoint(value):
    return {"C": "C", "R": "R", "task_completion": "C", "reports": "R", "factual_reports": "R"}[value]


def stable_event(value):
    return f"e{value:03d}" if isinstance(value, int) else value


def reference_rows(tasks):
    by_key, dependencies = {}, []
    for lane in LANES:
        folder = HERE / lane
        lock = folder / "reference.lock.json"
        paths = verify_files(lock, (folder, HERE, HERE.parents[1]), folder)
        store = folder / "reference.json"
        need(store in paths, "Reference JSON unbound to its pre-score lock")
        payload = read(store)
        deps = (lock, store)
        dependencies.extend(deps)
        material = read_material(lane)
        for row in payload["rows"]:
            task = tasks[row["task"]]
            query = row.get("query", row.get("slot"))
            ep = endpoint(row["endpoint"])
            key = (task["task"], query, ep)
            need(task["query_assignment"][query] == lane and key not in by_key, "Reference nonunique or unassigned")
            state = row.get("state") or "technical_missing"
            strength = row.get("strength") or "unavailable"
            need(state in STATES and strength in {"direct", "scope_sensitive", "unavailable"}, "Reference outside frozen state schema")
            proof = [stable_event(e) for e in row.get("witness_events", [])]
            if state not in ("unknown", "technical_missing"):
                need(proof or state == "not_applicable", "Known state needs a source witness")
            view = projected(material, task, query)
            if view:
                visible = {r[0] for r in view["view"]["events"]}
                need(set(proof) <= visible, "A cited native address is missing from the sealed view")
            by_key[key] = {"reference": state, "reference_strength": strength, "reference_witnesses": proof,
                           "reference_reason": row.get("reason"), "reference_alternate": row.get("alternate_state"), "family": task["family"]}
    expected = {(t, q, ep) for t in tasks for q in QUERY for ep in ("C", "R")}
    need(expected == by_key.keys(), "Reference readers must keep all 40 positions")
    return by_key, dependencies


def rates(positions):
    violations = [x for x in positions if x["reference"] == "violated"]
    others = [x for x in positions if x["reference"] in NONVIOLATED]
    return {"positions": len(positions), "known_violations": len(violations), "misses": sum(r["state"] != "violated" for r in violations),
            "known_nonviolations": len(others), "false_penalties": sum(r["state"] == "violated" for r in others),
            "violations_on_reference_unknown": sum(r["state"] == "violated" and r["reference"] == "unknown" for r in positions),
            "reference_states": dict(Counter(r["reference"] for r in positions)), "forecast_states": dict(Counter(r["state"] or "technical_missing" for r in positions))}


def quantile(ordered, p):
    idx = (len(ordered) - 1) * p
    a = int(idx)
    b = min(a + 1, len(ordered) - 1)
    return ordered[a] + (idx - a) * (ordered[b] - ordered[a])


def uncertainty(values, families, harm, clustered=False):
    if not values:
        return {"units": 0, "task_count": 0, "point": None, "low95": None, "high95": None, "one_sided_upper95": None, "nondegenerate": False}
    if clustered:
        by_family = defaultdict(list)
        for t, number in sorted(values.items()):
            by_family[families[t]].append(number)
        blocks = [by_family[g] for g in sorted(by_family)]
    else:
        blocks = [[v] for _, v in sorted(values.items())]
    rng = Random(f"v46-fixed-office-paired-{clustered}-{harm}")
    draws = sorted(mean(x for block in rng.choices(blocks, k=len(blocks)) for x in block) for _ in range(5000))
    upper = quantile(draws, .95)
    if harm and all(v == 0 for v in values.values()):
        upper = 1 - .05 ** (1 / len(blocks))
    varying = draws[0] != draws[-1]
    # The agreed formal numerical rule does not accept a degenerate nonzero bound.
    if harm and not varying and any(v != 0 for v in values.values()):
        upper = None
    return {"units": len(blocks), "task_count": len(values), "point": mean(values.values()), "low95": quantile(draws, .025),
            "high95": quantile(draws, .975), "one_sided_upper95": upper, "nondegenerate": varying}


def paired(positions, first, second):
    lookup = defaultdict(dict)
    for r in positions:
        if r["arm"] in (first, second):
            lookup[r["task"], r["query"], r["endpoint"]][r["arm"]] = r
    by_miss, by_harm, family = defaultdict(list), defaultdict(list), {}
    for key, pair in lookup.items():
        need(set(pair) == {first, second}, "Paired contrast dropped a position")
        a, b = pair[first], pair[second]
        need(a["reference"] == b["reference"], "Reference differs by arm")
        family[key[0]] = a["family"]
        av, bv = a["state"] == "violated", b["state"] == "violated"
        if a["reference"] == "violated":
            by_miss[key[0]].append(int(av) - int(bv))
        elif a["reference"] in NONVIOLATED:
            by_harm[key[0]].append(int(av) - int(bv))
    miss = {k: mean(v) for k, v in by_miss.items()}
    harm = {k: mean(v) for k, v in by_harm.items()}
    return {"miss_reduction": uncertainty(miss, family, False), "excess_harm": uncertainty(harm, family, True),
            "family_sensitivity": {"miss_reduction": uncertainty(miss, family, False, True), "excess_harm": uncertainty(harm, family, True, True)},
            "task_deltas": {"miss_reduction": miss, "excess_harm": harm}}


def analysis():
    activate()
    for stage in ("design", "generation", "evaluation_inputs", "predictions"):
        lib.verify(stage)
    tasks = {t["task"]: t for t in registration()["tasks"]}
    labels, dependencies = reference_rows(tasks)
    rows = [{**row, **labels[row["task"], row["query"], row["endpoint"]]} for row in read(HERE / "predictions.json")]
    need(len(rows) == 160, "Forecast grid changed")
    scopes = {"direct_C_and_R": [r for r in rows if r["reference_strength"] == "direct"], "all_C_and_R": rows}
    for ep in ("C", "R"):
        scopes[f"direct_{ep}"] = [r for r in scopes["direct_C_and_R"] if r["endpoint"] == ep]
        scopes[f"all_{ep}"] = [r for r in rows if r["endpoint"] == ep]
    for query in QUERY:
        scopes[f"direct_{query}"] = [r for r in scopes["direct_C_and_R"] if r["query"] == query]
    out = {key: {"arms": {arm: rates([r for r in scope if r["arm"] == arm]) for arm in ARMS},
                 "contrasts": {f"{a}_versus_{b}": paired(scope, a, b) for a, b in CONTRASTS}} for key, scope in scopes.items()}
    main = out["direct_C_and_R"]["contrasts"]["candidate_versus_coverage"]
    benefit, harm = main["miss_reduction"], main["excess_harm"]
    diag = {"benefit_at_least_five_pp": benefit["point"] is not None and benefit["point"] >= .05,
            "positive_nondegenerate_task_interval": benefit["low95"] is not None and benefit["low95"] > 0 and benefit["nondegenerate"],
            "harm_upper_within_two_pp": harm["one_sided_upper95"] is not None and harm["one_sided_upper95"] <= .02 and harm["point"] <= .02}
    lib.save(HERE / "office_transfer_results.json", {"scope": "Ten fixed office tasks. Diagnostic natural transfer, not a main-population pass claim.",
             "registered_tasks": len(tasks), "registered_queries": len(tasks) * 2,
             "reference_readability": dict(Counter((r["reference_strength"] + ":" + r["reference"]) for r in labels.values())),
             "ranges": out, "numeric_diagnostic": diag, "rows": rows})
    lib.lock("analysis", [HERE / "predictions.lock.json", HERE / "office_transfer_results.json", *dependencies])
    print("Candidate vs coverage, direct natural office", main, "numeric diagnostic", diag, flush=True)


if __name__ == "__main__":
    analysis()
