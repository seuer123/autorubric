"""Join only sealed direct forecasts and the independently annotated formal_v1 rows."""
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from run import ARMS, EP, EXP, OLD, ROOT, key, load, need, save, sha, strict


DIRECT = "direct_no_task_rubric"


def proportion(num, den):
    return {"n": num, "denominator": den, "rate": num / den if den else None}


def endpoints(rows):
    known = [r for r in rows if r["reference"] is not None]
    bad = [r for r in known if r["reference"] == "violated"]
    good = [r for r in known if r["reference"] == "satisfied"]
    return {
        "eligible": len(rows),
        "all_state_counts": dict(sorted(Counter(r["state"] for r in rows).items())),
        "reference_ambiguous_or_missing": len(rows) - len(known),
        "known_state_counts": dict(sorted(Counter(r["state"] for r in known).items())),
        "exact_agreement": proportion(sum(r["state"] == r["reference"] for r in known), len(known)),
        "missed_violations": proportion(sum(r["state"] != "violated" for r in bad), len(bad)),
        "false_penalties": proportion(sum(r["state"] == "violated" for r in good), len(good)),
        "decided_coverage_known": proportion(sum(r["state"] in ("satisfied", "violated") for r in known), len(known)),
    }


def binomial_upper_cut(k, n, target):
    lo, hi = 0.0, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        cdf = sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
        if cdf > target:
            lo = p
        else:
            hi = p
    return (lo + hi) / 2


def cp97_5(k, n):
    # Two marginal 97.5% Clopper-Pearson intervals, Bonferroni coverage >=95% jointly.
    return (0 if k == 0 else binomial_upper_cut(k - 1, n, 0.9875),
            1 if k == n else binomial_upper_cut(k, n, 0.0125))


def paired(pairs, metric):
    selected = []
    for r in pairs:
        ref = r["reference"]
        if ref is None or (metric == "miss" and ref != "violated") or (metric == "false_penalty" and ref != "satisfied"):
            continue
        def indicator(state):
            if metric == "match":
                return state == ref
            return state != "violated" if metric == "miss" else state == "violated"
        selected.append((r["task"], indicator(r["direct"]), indicator(r["comparator"])))
    n = len(selected)
    d = [t for t, x, y in selected if x and not y]
    c = [t for t, x, y in selected if y and not x]
    interval = None
    if n:
        d_lo, d_hi = cp97_5(len(d), n)
        c_lo, c_hi = cp97_5(len(c), n)
        interval = [d_lo - c_hi, d_hi - c_lo]
    return {"n": n, "direct_only": d, "comparator_only": c,
            "both": sum(x and y for _, x, y in selected), "neither": sum(not x and not y for _, x, y in selected),
            "direct_minus_comparator_rate": (len(d) - len(c)) / n if n else None,
            "conservative_paired_95_interval": interval}


def sealed_direct(design):
    predseal = load(ROOT / "predictions.lock.json")
    need(predseal["design_sha256"] == sha(ROOT / "design.lock.json") and
         predseal["predictions_sha256"] == sha(ROOT / "predictions.json"), "Direct seal mismatch")
    for filename, digest in predseal["receipts"].items():
        need(sha(ROOT / filename) == digest, "Direct receipt digest")
    usage = Counter()
    accepted = []
    registered = load(ROOT / "predictions.json")["rows"]
    for job in design["jobs"]:
        h = job["packet"]
        packet = load(ROOT / "score_inputs" / (h + ".json"))
        need(key(packet) == h and key(packet["queries"]) == job["query_sha256"] and
             key(packet["input"]) == job["task_spec_sha256"], "Direct packet")
        prefix = f"attempts/score/{h}/"
        logs = [load(ROOT / s) for s in predseal["receipts"] if s.startswith(prefix)]
        need(1 <= len(logs) <= design["max_attempts"], "Attempt bound")
        usage.update(requests=1, attempts=len(logs), failed_attempts=sum(a["status"] != "ok" for a in logs),
                     attempts_without_usage=sum(not a.get("usage") for a in logs),
                     wire_bytes_all_attempts=len(logs) * job["wire_bytes"])
        for a in logs:
            usage.update(a.get("usage", {}))
        filename = f"score_outputs/{h}.json"
        if filename in predseal["receipts"]:
            rec = load(ROOT / filename)
            need(rec["output"] == strict(rec["raw"], "score", packet) and rec["tool_events"] == []
                 and rec["packet_sha256"] == h and rec["model_requested"] == design["model"], "Receipt replay")
            accepted.extend(dict(task=job["task"], arm=DIRECT, **j) for j in rec["output"]["judgments"])
        else:
            need(len(logs) == 2 and all(a["status"] != "ok" for a in logs), "Unjustified missing")
    need([r for r in registered if r["state"] != "missing"] == accepted, "Incomplete replay")
    return registered, dict(usage)


def main():
    design = load(ROOT / "design.lock.json")
    need(sha(ROOT / "run.py") == design["runner_sha256"], "Frozen runner")
    raw, usage = sealed_direct(design)
    for name, expected in design["upstream_sha256"].items():
        need(sha(EXP / name) == expected, "Upstream change " + name)
    oldseal = load(OLD / "analysis.lock.json")["files"]
    oldpredseal = load(OLD / "predictions.lock.json")["files"]
    for p, hashes in [(OLD / "results.json", oldseal), (OLD / "predictions.json", oldpredseal)]:
        need(sha(p) == hashes[str(p.relative_to(EXP))], "Historical digest")
    old_cost_path = OLD / "costs.json"
    need(sha(old_cost_path) == oldseal[str(old_cost_path.relative_to(EXP))], "Historical cost digest")
    old_cost = load(old_cost_path)
    old = load(OLD / "results.json")
    oldpred = load(OLD / "predictions.json")["rows"]
    need([{k:v for k,v in r.items() if k not in ("admitted", "ref")} for r in old["rows"]] == oldpred,
         "Historical forecasts disagree with seal")
    tasks = design["eligible"]
    references = old["external_reference"]
    need(set(references) == set(tasks), "Reference roster")
    state = {(r["task"], r["arm"], r["endpoint"]): r["state"] for r in raw}
    need(len(raw) == len(state) == len(tasks) * len(EP), "Direct roster")
    for r in old["rows"]:
        if r["admitted"]:
            need(r["ref"] == references[r["task"]]["states"][r["endpoint"]], "Historical reference binding")
            state[r["task"], r["arm"], r["endpoint"]] = r["state"]
    arms = (DIRECT,) + ARMS
    rows = [{"task": t, "endpoint": ep, "reference": references[t]["states"][ep],
             "annotator_rows": references[t]["annotator_rows"],
             "states": {a: state[t, a, ep] for a in arms}}
            for t in tasks for ep in EP]
    groups = {}
    for a in arms:
        groups[a] = {ep: endpoints([dict(r, state=r["states"][a]) for r in rows if r["endpoint"] == ep]) for ep in EP}
    comparison = {}
    for a in ARMS:
        comparison[a] = {}
        for ep in EP:
            pairs = [dict(task=r["task"], reference=r["reference"], direct=r["states"][DIRECT], comparator=r["states"][a])
                     for r in rows if r["endpoint"] == ep]
            comparison[a][ep] = {"metrics": {m: paired(pairs, m) for m in ("match", "miss", "false_penalty")},
                                 "all_state_disagreements": [r for r in pairs if r["direct"] != r["comparator"]]}
    capfile = EXP / "scale_v1/web/protocol.json"
    cap = load(capfile)
    catfile = EXP / "revalidation_20261117/new_task_audit/sources/arb_cleaned_paths.json"
    need(sha(catfile) == cap["cleaned_index_sha256"], "Published catalog hash")
    catalog = load(catfile)
    counts = defaultdict(list)
    for path in catalog["paths"]:
        if path.startswith("cleaned/webarena/"):
            counts[Path(path).stem].append(path.split("/")[2])
    need(all(len(set(ms)) == len(ms) for ms in counts.values()), "Repeated catalog trajectories per model")
    need(set(counts) == set(cap["inventory"]) and all(len(ms) == cap["inventory"][t]["model_count"] for t, ms in counts.items()),
         "Metadata-only source capacity")
    capacity = {"archive_revision": catalog["revision"], "metadata_sha256": sha(catfile),
                "distinct_sources_per_task_histogram": dict(sorted(Counter(map(len, counts.values())).items())),
                "eligible_distinct_models": {t: len(counts[t]) for t in tasks},
                "eligible_model_ids": sorted(set().union(*(set(counts[t]) for t in tasks))),
                "eligible_runs_per_model_per_task": 1}
    result = {"design_sha256": sha(ROOT / "design.lock.json"), "predictions_lock_sha256": sha(ROOT / "predictions.lock.json"),
              "comparison_result_sha256": sha(OLD / "results.json"), "reference_csv_sha256": old["external_sha256"],
              "registered": design["registered"], "eligible": tasks, "excluded": [t for t in design["registered"] if t not in tasks],
              "rows": rows, "summary": groups, "paired": comparison, "native_cost_direct": usage, "source_capacity": capacity,
              "native_cost_comparator_per_arm": old_cost["per_arm_full_cost"],
              "native_cost_comparator_physical_deduplicated": old_cost["physical_deduplicated"],
              "native_cost_comparator_sha256": sha(old_cost_path),
              "paired_interval_method": "Difference of discordant-pair proportions. For each pair-indicator marginal use a two-sided 97.5% exact Clopper-Pearson interval; subtract opposite ends for conservative joint 95% coverage under iid task pairs. The convenience sample limits generalization. No multiplicity adjustment across endpoints or comparisons."}
    save(ROOT / "results.json", result)
    files = ("analyze.py", "results.json", "predictions.lock.json", "design.lock.json")
    save(ROOT / "analysis.lock.json", {"files": {f: sha(ROOT / f) for f in files}})
    print("Verified", len(tasks), "eligible traces,", len(rows), "direct endpoint judgments")


if __name__ == "__main__":
    main()
