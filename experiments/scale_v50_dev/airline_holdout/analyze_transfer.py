"""Join frozen predictions to the independent source references for all registered cases."""

from collections import Counter
import importlib.util
from pathlib import Path

from register import HERE, digest, read, require, save

EXP = HERE.parents[1]
PROTOCOL = read(HERE / "protocol.json")
ARMS = PROTOCOL["arms"]
PAIRS = [tuple(pair) for pair in [PROTOCOL["primary_comparison"], *PROTOCOL["other_comparisons"]]]
VALID = {"satisfied", "violated", "not_applicable", "unknown"}
SCOPE = {"direct", "scope_sensitive", "unavailable"}

spec = importlib.util.spec_from_file_location("v50_formal_statistics", EXP / "formal_v1/tool/analyze.py")
stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stats)


def local_lock(lock):
    for name, expected in read(lock)["files"].items():
        path = (lock.parent / name).resolve()
        require(path.is_relative_to(HERE) and digest(path) == expected, f"Reference delivery drift: {path.name}")


def reference(registration, views):
    sources = {r["task"]: r["roles"]["Q1"] for r in registration["tasks"]}
    result, locks, secondary = {}, [], {}
    registration_sha = digest(HERE / "registration.lock.json")
    for reader, expected_tasks in registration["reader_assignment"].items():
        lane = HERE / reader
        reader_a = reader == "reader_a"
        lock = lane / ("reference.lock.json" if reader_a else "delivery.lock.json")
        doc = read(lane / "reference.json")
        local_lock(lock)
        require(read(lock)["registration_sha256"] == registration_sha, "Wrong independent read release")
        material = lane / ("source_bindings.json" if reader_a else "materials.json")
        mat_lock = lane / ("material.lock.json" if reader_a else "materials.lock.json")
        local_lock(mat_lock)
        if reader_a:
            require(doc["source_bindings_sha256"] == digest(material), "Reader A source binding differs")
        else:
            require(doc["materials_lock_sha256"] == digest(mat_lock), "Reader B source binding differs")
        attestation = {r["task"]: r for r in read(material)["rows"]}
        require(set(attestation) == set(expected_tasks), "Wrong independent material assignment")
        for task, row in attestation.items():
            expected = sources[task]
            require(all(row[k] == expected[k] for k in ("record_id", "archive_sha256", "position", "trial",
                                                       "visible_sha256", "policy_sha256")), "Independent Query identity differs")
            addresses = row["event_ids"] if reader_a else [f"e{i:03}" for i in range(1, row["events"] + 1)]
            require(set(addresses) == views[task], "Independent and model evidence addresses differ")
        optional_alts = lane / "alternate_states.json"
        alts = {}
        if not reader_a and optional_alts.is_file():
            alternate = read(optional_alts)
            require(alternate["reference_sha256"] == digest(lane / "reference.json"), "Alternate source drift")
            alt_lock = lane / "alternate_states.lock.json"
            local_lock(alt_lock)
            alts = {(r["task"], r["endpoint"]): r["alternate_state"] for r in alternate["rows"]}
            for r in alternate["rows"]:
                other = [a["state"] for a in r["alternatives"] if a["state"] != r["alternate_state"]]
                if len(other) == 1 and other[0] in VALID:
                    secondary[r["task"], "Q1", r["endpoint"]] = other[0]
            locks.extend([optional_alts, alt_lock])
        rows = doc["rows"]
        require(len(rows) == len({(r["task"], r["endpoint"]) for r in rows}) == len(expected_tasks) * 2,
                "Wrong independent reference grid")
        for row in rows:
            task, ep = row["task"], row["endpoint"]
            expected = sources[task]
            require(task in expected_tasks and ep in ("C", "R") and row["query"] == expected["record_id"],
                    "Independent role or endpoint leaked across assignments")
            require(row["visible_sha256"] == expected["visible_sha256"] and row["policy_sha256"] == expected["policy_sha256"],
                    "Reference policy or visible events changed")
            require(row["state"] in VALID and row["strength"] in SCOPE
                    and set(row["witness_events"]) <= views[task] and (row["witness_events"] or row["strength"] != "direct"),
                    "Reference classification or witness is invalid")
            alt = row.get("alternate_state", alts.get((task, ep)))
            require(alt is None or alt in VALID, "Alternate reference state invalid")
            result[task, "Q1", ep] = {**row, "alternate_state": alt, "reader": reader}
        locks.extend([lock, mat_lock])
    return result, locks, secondary


def summarize(pred, ref, families, scope):
    a = stats.evaluate(pred, ref, ARMS, PAIRS, f"v50-airline-{scope}")
    uncertainty = {
        name: {metric: stats.uncertainty(delta["task_differences"], families, metric == "extra_false_penalty")
               for metric, delta in contrast.items()}
        for name, contrast in a["contrasts"].items()
    }
    return {"stats": a, "paired_task_and_cluster_uncertainty": uncertainty}


def view_index():
    root = HERE / "query_material"
    rows = read(root / "manifest.json")["rows"]
    return {r["task"]: {e[0] for e in read(root / r["packet"])["view"]["events"]} for r in rows}


def main():
    predictions_lock = HERE / "predictions.lock.json"
    stats.check_lock(predictions_lock, EXP.parent)
    analysis_design = HERE / "analysis_design.lock.json"
    stats.check_lock(analysis_design, EXP.parent)
    reg = read(HERE / "registration.json")
    views = view_index()
    ref, seals, secondary_alternates = reference(reg, views)
    rows = read(HERE / "predictions.json")
    pred = {((r["task"], r["query"], r["endpoint"]), r["arm"]): r for r in rows}
    families = {r["task"]: r["goal_sequence_sha256"] for r in reg["tasks"]}
    require(len(ref) == len(families) * 2 == 36 and len(pred) == len(rows) == 144
            and set(pred) == {(k, a) for k in ref for a in ARMS}, "Fixed prediction grid differs")
    require(all(set(r["evidence"]) <= views[r["task"]] for r in rows), "A score cites an event outside its own Query")
    direct = {k: r["state"] if r["strength"] == "direct" else "unknown" for k, r in ref.items()}
    scenarios = {
        "direct": direct,
        "direct_C": {k: v for k, v in direct.items() if k[2] == "C"},
        "direct_R": {k: v for k, v in direct.items() if k[2] == "R"},
        "direct_excluding_not_applicable_from_guard": {k: ("unknown" if v == "not_applicable" else v) for k, v in direct.items()},
        "include_scope_sensitive": {k: r["state"] for k, r in ref.items()},
        "alternate_scope": {k: r["alternate_state"] or r["state"] for k, r in ref.items()},
    }
    if secondary_alternates:
        scenarios["secondary_alternate_scope"] = {**scenarios["alternate_scope"], **secondary_alternates}
    reports = {scope: summarize(pred, labels, families, scope) for scope, labels in scenarios.items()}
    primary = reports["direct"]
    contrast = primary["stats"]["contrasts"]["candidate_vs_coverage"]
    u = primary["paired_task_and_cluster_uncertainty"]["candidate_vs_coverage"]
    miss = contrast["miss_reduction"]["point"]
    harm = contrast["extra_false_penalty"]["point"]
    interval = u["miss_reduction"]["task"]
    upper = u["extra_false_penalty"]["task"]
    harm_bound = upper["upper_one_sided95"] if upper["nondegenerate"] else upper.get("zero_discordance_exact_upper_probability")
    gates = {"minimum_five_pp_reduction": miss is not None and miss >= .05,
             "positive_lower_bound": interval["nondegenerate"] and interval["interval95"][0] > 0,
             "false_penalty_max_two_pp": harm is not None and harm <= .02 and harm_bound is not None and harm_bound <= .02}
    sel = read(HERE / "support_material/selection.json")["tasks"]
    material = read(HERE / "query_material/manifest.json")
    comparisons = {k: {"reference_state": r["state"], "strength": r["strength"], "alternate_state": r["alternate_state"],
                       "reference_evidence": r["witness_events"], "reader": r["reader"],
                       "predictions": {arm: {x: pred[k, arm][x] for x in ("state", "evidence", "reason", "missing_reason")}
                                       for arm in ARMS}} for k, r in ref.items()}
    summary = {
        "scope": PROTOCOL["scope"], "distinct_task_count": len(families), "sequence_count": len(set(families.values())),
        "same_pair_evidence": {"different_from_coverage": sum(s["evidence"] != s["coverage"] for s in sel.values()),
                               "different_from_random": sum(s["random"] != s["coverage"] for s in sel.values()),
                               "selector_increment_identifiable_if_any_pair_differs": any(s["evidence"] != s["coverage"] for s in sel.values())},
        "reference_strength_and_states": {f"{a}.{b}": n for (a, b), n in sorted(Counter((r["strength"], r["state"]) for r in ref.values()).items())},
        "numerical_gates": gates, "joint_numerical_pass_in_this_transfer": all(gates.values()),
        "cross_sequence_generalization_claim": False,
        "Query_source_and_projection_bytes": {"unique": material["source_bytes_unique"], "projection": material["projection_bytes"]},
        "reports": reports,
        "rows": [{"task": task, "query": query, "endpoint": endpoint, **r} for (task, query, endpoint), r in sorted(comparisons.items())],
    }
    path = HERE / "transfer_results.json"
    save(path, summary)
    dependencies = (Path(__file__), predictions_lock, analysis_design, HERE / "registration.lock.json", HERE / "query_material/material.lock.json",
                    HERE / "support_material/delivery.lock.json", EXP / "formal_v1/tool/analyze.py",
                    EXP / "scale_v3_dev/compare.py", EXP / "scale_v1/paired_analysis.py", *seals, path)
    save(HERE / "analysis.lock.json", {"files": {str(p.relative_to(EXP.parent)): digest(p) for p in dependencies}})
    print("Direct reference counts", summary["reference_strength_and_states"], flush=True)
    print("Primary reduction, added penalties, upper 95%", miss, harm, harm_bound, "gates", gates, flush=True)


if __name__ == "__main__":
    main()
