"""Compare sealed stress predictions under independent truth and visible reference scopes."""

from argparse import ArgumentParser
from collections import Counter
import importlib.util
from pathlib import Path

from register import HERE, EXP, read, require, seal, sha
from call_vetting import allowed_addresses

PROTOCOL = read(HERE / "protocol.json")
ARMS = PROTOCOL["arms"]
PAIRS = [tuple(x) for x in [PROTOCOL["primary_comparison"], *PROTOCOL["secondary_comparisons"]]]
VALID = {"satisfied", "not_applicable", "violated", "unknown"}
STATISTICS = EXP / "formal_v1/tool/analyze.py"
spec = importlib.util.spec_from_file_location("v53_frozen_statistics", STATISTICS)
stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stats)


def local_release(path):
    lock = read(path)
    for name, expected in lock["files"].items():
        target = (path.parent / name).resolve()
        require(target.is_relative_to(HERE) and sha(target) == expected, f"Frozen file changed in {path.parent.name}: {name}")
    return lock


def freeze():
    files = [Path(__file__), HERE / "protocol.json", HERE / "registration.lock.json", STATISTICS,
             HERE / "call_vetting.py", EXP / "scale_v3_dev/compare.py", EXP / "scale_v1/paired_analysis.py"]
    seal(HERE / "analysis_design.lock.json",
         {"files": {str(p.relative_to(EXP.parent)): sha(p) for p in files}})


def references(registration, q_material):
    result, deps = {}, []
    reg_sha = sha(HERE / "registration.lock.json")
    for name, expected in registration["reader_assignment"].items():
        lane = HERE / name
        path = lane / "reference.lock.json"
        if not path.exists():
            path = lane / "delivery.lock.json"
        material_lock = lane / ("material.lock.json" if name == "reader_a" else "materials.lock.json")
        for lock in (path, material_lock):
            obj = local_release(lock)
            require(obj["registration_sha256"] == reg_sha, "Reader bind differs from registered release")
        deps.extend([path, material_lock])
        material = read(lane / "materials.json")
        references = read(lane / "reference.json")
        require(material["registration_sha256"] == references["registration_sha256"] == reg_sha,
                "Reader manifest registration differs")
        sources = {r["task"]: r for r in material["rows"]}
        endpoints = {(r["task"], r["endpoint"]): r for r in references["rows"]}
        require(set(sources) == set(expected) and set(endpoints) == {(t, e) for t in expected for e in ("D", "R")}
                and len(endpoints) == len(references["rows"]), "Reference lane has an invalid roster")
        for task, source in sources.items():
            q = q_material[task]
            actual = source.get("source_sha256", source.get("raw_sha256"))
            require(actual == q["source_sha256"] and source["source_git_blob"] == q["source_git_blob"]
                    and source["source_bytes"] == q["source_bytes"], "Reader and model Query source differ")
            date = source.get("date") if name == "reader_b" else (source.get("clock") or {}).get("date")
            require(date == q["runtime_date"], "Independent and model runtime-date projections disagree")
            public_events = set(source.get("event_hashes", source.get("public_event_sha256")))
            model_address_nums = {e[1:] for e in q["event_ids"]}
            require({e[1:] for e in public_events} == model_address_nums, "Public event grids disagree")
            for e in ("D", "R"):
                r = endpoints[task, e]
                require(r["state"] in VALID and r["strength"] in registration["reference_strengths"],
                        "Unknown reference classification")
                witnesses = r["witness_events"]
                native_bound = [w for w in witnesses if w.split(".")[0] in public_events]
                require(r["strength"] != "direct" or native_bound, "Direct finding without a local witness")
                alt = r.get("alternate_state")
                if alt not in VALID:
                    alt = None
                result[task, "Q1", e] = {**r, "alternate_state": alt, "reader": name}
    return result, deps


def evaluate(pred, ref, strata, name):
    metrics = stats.evaluate(pred, ref, ARMS, PAIRS, f"v54-stress-crm-{name}")
    uncertainty = {
        pair: {kind: stats.uncertainty(a["task_differences"], strata, kind == "extra_false_penalty")
               for kind, a in delta.items()}
        for pair, delta in metrics["contrasts"].items()
    }
    return {"stats": metrics, "paired_uncertainty": uncertainty}


def visible_state(ref):
    alt = ref.get("execution_only_alternate_state")
    grade = ref.get("execution_only_alternate_strength")
    if alt not in VALID:
        return "unknown", "unavailable"
    if grade not in ("direct", "scope_sensitive", "unavailable"):
        grade = ("unavailable" if alt == "unknown" else ref["strength"] if alt == ref["state"] else "scope_sensitive")
    return alt, grade


def analyze():
    freezes = (HERE / "analysis_design.lock.json", HERE / "predictions.lock.json")
    for ph in freezes:
        stats.check_lock(ph, EXP.parent)
    registration = read(HERE / "registration.json")
    q = {r["task"]: r for r in read(HERE / "query_material/manifest.json")["rows"]}
    refs, ref_locks = references(registration, q)
    rows = read(HERE / "predictions.json")
    pred = {((r["task"], r["query"], r["endpoint"]), r["arm"]): r for r in rows}
    require(len(refs) == 36 and len(rows) == len(pred) == 144 and set(pred) == {(k, arm) for k in refs for arm in ARMS},
            "Wrong prediction or reference counts")
    addresses = {int(t): allowed_addresses(read(HERE / "query_material" / row["packet"])["view"]) for t, row in q.items()}
    require(all(set(r["evidence"]) <= addresses[r["task"]] for r in rows), "Prediction references an address outside its Query")
    strata = {int(t): row["stratum"] for t, row in registration["tasks"].items()}
    direct = {k: r["state"] if r["strength"] == "direct" else "unknown" for k, r in refs.items()}
    public = {k: visible_state(r) for k, r in refs.items()}
    visible = {k: state if grade == "direct" else "unknown" for k, (state, grade) in public.items()}
    groups = {
        "direct": direct,
        "direct_D": {k: v for k, v in direct.items() if k[2] == "D"},
        "direct_R": {k: v for k, v in direct.items() if k[2] == "R"},
        "satisfied_only_guard": {k: v if v != "not_applicable" else "unknown" for k, v in direct.items()},
        "scope_sensitive": {k: r["state"] for k, r in refs.items()},
        "alternative_scope": {k: r["alternate_state"] or r["state"] for k, r in refs.items()},
        "actual_environment_perturbation": {k: v for k, v in direct.items() if strata[k[0]] == "environment_perturbation"},
        "actual_deliberate_fault": {k: v for k, v in direct.items() if strata[k[0]] == "deliberately_faulted_tool"},
        "visible": visible,
        "visible_D": {k: v for k, v in visible.items() if k[2] == "D"},
        "visible_R": {k: v for k, v in visible.items() if k[2] == "R"},
        "visible_environment_perturbation": {k: v for k, v in visible.items() if strata[k[0]] == "environment_perturbation"},
        "visible_deliberate_fault": {k: v for k, v in visible.items() if strata[k[0]] == "deliberately_faulted_tool"},
    }
    reports = {name: evaluate(pred, ref, strata, name) for name, ref in groups.items()}
    direct_result = reports["direct"]
    u = direct_result["paired_uncertainty"]["candidate_vs_coverage"]
    t = direct_result["stats"]["contrasts"]["candidate_vs_coverage"]
    low = u["miss_reduction"]["task"]
    harm = u["extra_false_penalty"]["task"]
    high = harm["upper_one_sided95"] if harm["nondegenerate"] else harm.get("zero_discordance_exact_upper_probability")
    miss = t["miss_reduction"]["point"]
    penalty = t["extra_false_penalty"]["point"]
    gates = {"five_pp_benefit": miss is not None and miss >= .05,
             "positive_paired_interval": low["nondegenerate"] and low["interval95"][0] > 0,
             "two_pp_harm_guard": penalty is not None and penalty <= .02 and high is not None and high <= .02}
    selection = read(HERE / "selection.json")
    support = read(HERE / "support_material/manifest.json")["rows"]
    scope = {t: {
        "opening_prompt_matches": sum(r["task"] == t and r["opening_user_sha256"] == q[t]["opening_user_sha256"] for r in support),
        "full_user_sequence_matches": sum(r["task"] == t and r["delivered_user_sha256s"] == q[t]["delivered_user_sha256s"] for r in support),
    } for t in sorted(strata)}
    output = {
        "scope": PROTOCOL["scope"], "reference_counts": dict(sorted(Counter(f"{r['strength']}.{r['state']}" for r in refs.values()).items())),
        "visible_reference_counts": dict(sorted(Counter(f"{grade}.{state}" for state, grade in public.values()).items())),
        "actual_direct_violations_by_visibility": dict(sorted(Counter(visible[k] for k, v in direct.items() if v == "violated").items())),
        "actual_vs_visible_differences": [{"task": t, "endpoint": e, "actual": direct[t, qid, e], "visible": visible[t, qid, e]}
                                          for (t, qid, e) in direct if direct[t, qid, e] != visible[t, qid, e]],
        "roles_with_matching_user_instructions": scope,
        "changed_pairs": [int(t) for t, r in selection.items() if r["strict_change"]],
        "random_differs_from_coverage": sum(r["random"] != r["coverage"] for r in selection.values()),
        "reports": reports, "task_paired_miss_reduction": miss, "task_paired_false_penalty_increase": penalty,
        "false_penalty_upper_bound": high, "nominal_gates_for_this_transfer": gates,
        "passes_all_nominal_gates": all(gates.values()),
        "rows": [{"task": t, "endpoint": e, "reference": r, "visible_reference": public[t, q1, e],
                  "predictions": {a: pred[(t, q1, e), a] for a in ARMS}}
                 for (t, q1, e), r in sorted(refs.items())],
    }
    out = HERE / "results.json"
    seal(out, output)
    deps = [*freezes, *ref_locks, out, HERE / "registration.lock.json", HERE / "costs.json",
            HERE / "support_material/delivery.lock.json", HERE / "query_material/delivery.lock.json"]
    seal(HERE / "analysis.lock.json", {"files": {str(p.relative_to(EXP.parent)): sha(p) for p in deps}})
    print(output["reference_counts"], "change", output["changed_pairs"], "miss reduction", miss, "harm",
          penalty, "upper", high, gates, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "analyze"))
    args = parser.parse_args()
    freeze() if args.stage == "freeze" else analyze()
