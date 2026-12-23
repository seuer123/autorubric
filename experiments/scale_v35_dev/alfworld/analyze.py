"""Audit budget, role isolation, and paired endpoint decisions in the six-case pilot."""

from collections import Counter
from random import Random

from register import ARMS, ENDPOINT, HERE, put, read
from trial import INTAKE, LIMIT, activate, lib, read_references

CONTRASTS = {"candidate_vs_coverage": ("evidence_indexed", "coverage"),
             "selection_only": ("evidence_generic", "coverage"),
             "index_only": ("evidence_indexed", "evidence_generic"),
             "random_vs_coverage": ("random", "coverage")}


def tally(rows):
    available = [r for r in rows if r["reference"] is not None]
    violations = [r for r in available if r["reference"] == "violated"]
    compliant = [r for r in available if r["reference"] == "satisfied"]
    unknown = [r for r in available if r["reference"] == "unknown"]
    outside = [r for r in available if r["reference"] == "not_applicable"]
    return {"exact": [sum(r["reference"] == r["state"] for r in available), len(available)],
            "miss": [sum(r["state"] != "violated" for r in violations), len(violations)],
            "false_penalty": [sum(r["state"] == "violated" for r in compliant), len(compliant)],
            "unknown_to_violation": [sum(r["state"] == "violated" for r in unknown), len(unknown)],
            "out_of_scope_to_violation": [sum(r["state"] == "violated" for r in outside), len(outside)],
            "abstention": [sum(r["state"] == "unknown" for r in rows), len(rows)],
            "missing": [sum(r["state"] is None for r in rows), len(rows)],
            "applicable_resolved": [sum(r["state"] in {"violated", "satisfied"} for r in violations + compliant), len(violations) + len(compliant)]}


def interval(deltas):
    if not deltas:
        return {"estimate": None, "interval95": None, "tasks": 0}
    source = list(deltas.values())
    n, rng = len(source), Random(356021)
    draws = sorted(sum(rng.choices(source, k=n)) / n for _ in range(10000))
    return {"estimate": sum(source) / n, "interval95": [draws[250], draws[9749]], "tasks": n,
            "nonzero_tasks": sum(x != 0 for x in source), "by_task": deltas}


def summarize(data):
    grid = {a: {r["task"]: r for r in data if r["arm"] == a} for a in ARMS}
    assert len({tuple(sorted(rows)) for rows in grid.values()}) == 1
    comparisons = {}
    for name, (candidate, baseline) in CONTRASTS.items():
        miss, penalty, different = {}, {}, []
        for task, left in sorted(grid[candidate].items()):
            right = grid[baseline][task]
            ref, a, b = left["reference"], left["state"], right["state"]
            assert ref == right["reference"]
            d = int(a == "violated") - int(b == "violated")
            if ref == "violated":
                miss[task] = d
            if ref == "satisfied":
                penalty[task] = d
            if a != b:
                different.append({"task": task, "reference": ref, "candidate": a, "baseline": b})
        comparisons[name] = {"candidate": candidate, "baseline": baseline, "miss_reduction": interval(miss),
                             "false_penalty_increase": interval(penalty), "changed": different}
    return {"metrics": {a: tally(list(g.values())) for a, g in grid.items()}, "comparison": comparisons}


def check_design(gen_grid):
    roster = {r["task"]: r for r in read(HERE / "roster.json")["tasks"]}
    budget = {"gen": [], "score": []}
    for t in roster:
        a, b = gen_grid[t, "evidence_generic"], gen_grid[t, "evidence_indexed"]
        assert a["pair"] == b["pair"]
        if not b["gen_id"]:
            continue
        pair = {r["transcript_id"]: r for r in roster[t]["support_pool"]}
        assert len({pair[x]["published_family"] for x in b["pair"]}) == 2
        assert roster[t]["query"]["published_family"] not in {pair[x]["published_family"] for x in b["pair"]}
        a_input = HERE / "gen_inputs" / f"{a['gen_id']}.json"
        b_input = HERE / "gen_inputs" / f"{b['gen_id']}.json"
        if a_input.is_file() and b_input.is_file():
            left, right = read(a_input), read(b_input)
            assert left["support"] == right["support"] and left["input"] == right["input"]
            assert "historical_native_pointers" not in left
            assert len(right.get("historical_native_pointers", [])) == b["indexed_pointers"]
    for phase in budget:
        for f in (HERE / "preflight" / phase).glob("*.json"):
            preflight = read(f)
            assert preflight["limit_bytes"] == LIMIT["request_utf8_bytes"]
            budget[phase].append(preflight["prompt_utf8_bytes"])
    return {k: {"unique_inputs": len(l), "largest_request_bytes": max(l, default=0)} for k, l in budget.items()}


def main():
    activate()
    for phase in ("design", "generation", "reference", "scoring", "predictions"):
        lib.verify(phase)
    refs, _ = read_references()
    grid = {(r["task"], r["arm"]): r for r in read(HERE / "rubrics.json")}
    common, joined, alternate = {}, [], []
    for row in read(HERE / "predictions.json"):
        task, arm = row["task"], row["arm"]
        t = refs.get(task)
        assert row["state"] is None or (t is not None and row["query"] == t["query"])
        key = row["shared_input_hash"]
        assert common.setdefault(task, key) == key
        f = HERE / "score_inputs" / f"{row['score_id']}.json"
        if f.is_file():
            packet = read(f)
            assert lib.key(packet) == row["score_id"] and packet["rubric"] == grid[task, arm]["rubric"]
            assert lib.key({k: v for k, v in packet.items() if k != "rubric"}) == key
        ref = t["state"] if t else None
        item = {**row, "reference": ref, "strength": t["strength"] if t else None,
                "reference_witnesses": t["witness_events"] if t else [], "reference_reason": t["reason"] if t else None}
        joined.append(item)
        changed = t.get("alternate") if t else None
        label = changed.get("state") if isinstance(changed, dict) else changed
        assert label in {None, "satisfied", "violated", "unknown", "not_applicable"}
        alternate.append({**item, "reference": label if label else ref})
    assert len({(r["task"], r["arm"]) for r in joined}) == len(joined) == 24
    source = read(INTAKE / "admission.json")["counts"]
    result = {"scope": "Six source-admission development cases; no formal effect estimation.",
              "reference_counts": dict(Counter(r["state"] for r in refs.values())),
              "reference_strength": dict(Counter(r["strength"] for r in refs.values())),
              "reference_case_count": len(refs), "source": source, "budget": check_design(grid),
              "pair_changes": [t for t, r in read(HERE / "selection.json").items() if r["changed_pair"]],
              "all": summarize(joined), "direct": summarize([r for r in joined if r["strength"] == "direct"]),
              "alternate": summarize(alternate), "rows": joined}
    put(HERE / "comparison.json", result)
    lib.lock("comparison", [HERE / "comparison.json", HERE / "predictions.lock.json", HERE / "reference.lock.json", Path(__file__)])
    print(result["reference_counts"], result["reference_strength"], flush=True)
    for arm, counts in result["all"]["metrics"].items():
        print(arm, counts, flush=True)


if __name__ == "__main__":
    main()
