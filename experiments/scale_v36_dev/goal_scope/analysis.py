"""Reproduce the blind temporal-scope comparisons from sealed outputs."""

from collections import Counter
from pathlib import Path

from study import ARMS, CONTROLS, HERE, STATES, V35, activate, lib, put, read, verify_case_lock


def metrics(rows):
    applicable = [r for r in rows if r["reference"] in {"violated", "satisfied"}]
    violated = [r for r in rows if r["reference"] == "violated"]
    satisfied = [r for r in rows if r["reference"] == "satisfied"]
    unknown = [r for r in rows if r["reference"] == "unknown"]
    outside = [r for r in rows if r["reference"] == "not_applicable"]
    return {"exact": [sum(r["state"] == r["reference"] for r in rows), len(rows)],
            "miss": [sum(r["state"] != "violated" for r in violated), len(violated)],
            "false_penalty": [sum(r["state"] == "violated" for r in satisfied), len(satisfied)],
            "unknown_to_violation": [sum(r["state"] == "violated" for r in unknown), len(unknown)],
            "outside_to_violation": [sum(r["state"] == "violated" for r in outside), len(outside)],
            "abstention": [sum(r["state"] == "unknown" for r in rows), len(rows)],
            "missing": [sum(r["state"] is None for r in rows), len(rows)],
            "applicable_coverage": [sum(r["state"] in {"violated", "satisfied"} for r in applicable), len(applicable)]}


def summarize(rows):
    def keyed(arm):
        return {r["case"]: r for r in rows if r["arm"] == arm}

    result = {a: metrics(list(keyed(a).values())) for a in ARMS if keyed(a)}
    comparisons = {}
    for a, b in (("indexed_scoped", "coverage_replay"), ("indexed_scoped", "indexed_replay"),
                 ("control_scoped", "control_ordinary")):
        left, right = keyed(a), keyed(b)
        if not left:
            continue
        assert set(left) == set(right)
        comparisons[f"{a}_vs_{b}"] = [{"case": t, "reference": r["reference"], "candidate": r["state"], "baseline": right[t]["state"],
                                         "strength": r["strength"], "candidate_reason": r["reason"], "baseline_reason": right[t]["reason"]}
                                        for t, r in sorted(left.items()) if r["state"] != right[t]["state"]]
    return {"metrics": result, "paired_changes": comparisons}


def main():
    activate()
    for stage in ("plan", "scoring", "predictions"):
        lib.verify(stage)
    ref_lock = verify_case_lock("reference.lock.json")
    case_views = {r["id"]: r["view"]["events"] for r in read(CONTROLS / "cases.json")["cases"]}
    controls = {r["id"]: r for r in read(CONTROLS / "reference.json")["rows"]}
    assert len(controls) == 12 and controls.keys() == case_views.keys()
    natural = {r["task"]: r for s in ("a", "b") for r in read(V35 / f"reference_{s}" / "reference.json")["rows"]}
    assert len(natural) == 6
    old = {(r["task"], r["arm"]): r for r in read(V35 / "predictions.json")}
    context, combined = {}, []
    for r in read(HERE / "predictions.json"):
        tg, ident, arm = r["group"], r["case"], r["arm"]
        truth = (controls if tg == "control" else natural)[ident]
        assert truth["endpoint"] == "goal_state" and truth["state"] in STATES
        assert context.setdefault((tg, ident), r["common_input_sha256"]) == r["common_input_sha256"]
        p = HERE / "score_inputs" / f"{r['score_id']}.json"
        if p.is_file():
            packet = read(p)
            assert lib.key(packet) == r["score_id"] and lib.key({k: v for k, v in packet.items() if k != "rubric"}) == r["common_input_sha256"]
            if tg == "control":
                assert packet["queries"][0]["events"] == case_views[ident]
            witness = truth.get("witness_events", [])
            assert set(witness) <= {e[0] for e in packet["queries"][0]["events"]}
        key = "coverage" if arm == "coverage_replay" else "evidence_indexed"
        prior = old[ident, key]["state"] if tg == "natural" else None
        alt = truth.get("alternate")
        alt = alt.get("state") if isinstance(alt, dict) else alt
        combined.append({**r, "reference": truth["state"], "strength": truth["strength"], "reference_reason": truth["reason"],
                         "alternate_reference": alt if alt in STATES else truth["state"], "archived_original": prior})
    assert len({(r["group"], r["case"], r["arm"]) for r in combined}) == len(combined) == 42 and len(context) == 18
    groups = {g: [r for r in combined if r["group"] == g] for g in ("natural", "control")}
    result = {g: {"all": summarize(rows), "direct_only": summarize([r for r in rows if r["strength"] == "direct"]),
                  "alternate": summarize([{**r, "reference": r["alternate_reference"]} for r in rows]), "rows": rows} for g, rows in groups.items()}
    result["natural"]["replay_same_state"] = {a: [sum(r["state"] == r["archived_original"] for r in groups["natural"] if r["arm"] == a), 6]
                                                 for a in ("coverage_replay", "indexed_replay")}
    result["edit_counts"] = dict(Counter(r["edit_status"] for r in combined))
    put(HERE / "comparison.json", result)
    lib.lock("comparison", [Path(__file__), HERE / "comparison.json", HERE / "predictions.lock.json", ref_lock,
                             CONTROLS / "reference.json", V35 / "reference.lock.json", V35 / "predictions.lock.json"])
    for name in groups:
        print(name, result[name]["all"], flush=True)
    print("archived original versus fresh replay", result["natural"]["replay_same_state"], result["edit_counts"], flush=True)


if __name__ == "__main__":
    main()
