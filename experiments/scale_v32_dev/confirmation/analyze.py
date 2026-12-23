"""Audit source roles and compare sealed communication judgments to blinded references."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from runpy import run_path

here = Path(__file__).resolve().parent
study = run_path(str(here / "study.py"))
lib, read, put = (study[k] for k in ("lib", "read", "put"))
INTAKE, NATURAL, CONTROLS = (study[k] for k in ("INTAKE", "NATURAL", "CONTROLS"))


def verify_roles():
    sources = read(INTAKE / "support_sources.json")["tasks"]
    known_queries = {r["query_identity_metadata_only"]["episode"] for r in sources.values()}
    assert len(known_queries) == len(sources) == 8
    for slot in read(here / "generation_index.json"):
        r = sources[slot["task"]]
        q = r["query_identity_metadata_only"]
        candidates = r["tracks"]
        assert len(candidates) > 2
        pair = [candidates[k]["identity"] for k in slot["pair"]]
        assert len({x["agent"] for x in pair}) == 2 and len({x["episode"] for x in pair}) == 2
        models = [set(x["models_observed"]) for x in pair]
        assert all(len(s) == 1 and not s.intersection(q["models_observed"]) for s in models)
        assert not (models[0] & models[1])
        assert all(x["episode"] not in known_queries and x["agent"] != q["agent"] for x in pair)
    return len(known_queries)


def generation_cost():
    data = read(here / "generation_costs.json")
    return data["usage"]["physical_union"]["counts"].get("attempts", 0)


def main():
    study["activate"]()
    for stage in ("design", "generation", "scoring", "predictions"):
        lib.verify(stage)
    verify = study["verify_intake_lock"]
    verify(CONTROLS / "delivery.lock.json", "files", CONTROLS)
    verify(NATURAL / "v30_reference.lock.json", "files", NATURAL)
    assert verify_roles() == 8
    control_doc = read(CONTROLS / "reference.json")
    assert control_doc["cases_lock_sha256"] == sha256((CONTROLS / "cases.lock.json").read_bytes()).hexdigest()
    closure = read(NATURAL / "release_closure.json")["tasks"]
    natural = read(NATURAL / "v30_reference.json")["rows"]
    selected = {r["task"] for r in natural}
    assert len(selected) == 8 and selected <= closure.keys()
    assert all(closure[t]["terminal_state_digest_present"] and closure[t]["source_artifact_digest_present"] for t in selected)
    refs = {("natural", r["task"]): r for r in natural}
    refs.update({("control", r["id"]): r for r in control_doc["rows"]})
    assert len(refs) == 8 + len(control_doc["rows"])
    slots = {(r["kind"], r["task"], r["arm"]): r for r in read(here / "score_index.json")}
    gen = {(r["task"], r["arm"]): r for r in read(here / "rubrics.json")}
    for (task, arm), scoped in gen.items():
        original = {"coverage_scoped": "coverage", "evidence_scoped": "evidence_basic"}.get(arm)
        if original:
            source = gen[task, original]
            assert scoped["id"] == source["id"] and scoped["pair"] == source["pair"]
            assert (scoped["rubric"], scoped["edit"]) == study["patch_criterion"](source["rubric"])
    rows, sensitivity = [], []
    common_hashes = {}
    for r in read(here / "predictions.json"):
        ref = refs[r["kind"], r["task"]]
        slot = slots[r["kind"], r["task"], r["arm"]]
        candidate = gen[r["task"] if r["kind"] == "natural" else study["ANCHOR"], r["arm"]]
        assert ref["endpoint"] == r["endpoint"] == "C" and ref["state"] in study["STATES"]
        assert set(ref["evidence"]) <= set(slot["allowed_events"])
        if r["score_id"] and r["preflight"]["status"] == "eligible":
            packet = read(here / "score_inputs" / f"{r['score_id']}.json")
            assert lib.key(packet) == r["score_id"] and packet["rubric"] == candidate["rubric"]
            context = lib.key({k: v for k, v in packet.items() if k != "rubric"})
            assert common_hashes.setdefault((r["kind"], r["task"]), context) == context
        if r["kind"] == "natural":
            native_path = INTAKE / "query_native" / f"{r['task']}.json"
            native = read(native_path)
            assert ref["query"] == native["query"]
            assert len([e for e in native["events"] if e[1] == "assistant" and isinstance(e[2], dict) and "tool" in e[2]]) == closure[r["task"]]["published_step_count"]
        entry = {**r, "reference": ref["state"], "reference_strength": ref.get("strength", "constructed"),
                 "reference_events": ref["evidence"], "reference_reason": ref["reason"], "edit": candidate["edit"]}
        rows.append(entry)
        alternate = ref.get("alternate", {})
        sensitivity.append({**entry, "reference": alternate["state"] if isinstance(alternate, dict) and "state" in alternate else entry["reference"]})
    assert len(rows) == len(slots) and len({(r["kind"], r["task"], r["arm"]) for r in rows}) == len(rows)
    primary, changes = study["compare"](rows)
    alt, alt_changes = study["compare"](sensitivity)
    score = read(here / "scoring_costs.json")["new_scoring"]["physical_union"]["counts"]
    result = {"metrics": primary, "paired_changes": changes, "alternate_reference": {"metrics": alt, "paired_changes": alt_changes},
              "references": {kind: dict(Counter(v["state"] for (k, _), v in refs.items() if k == kind)) for kind in ("natural", "control")},
              "explicitly_satisfied_denominator": {kind: sum(v["state"] == "satisfied" for (k, _), v in refs.items() if k == kind) for kind in ("natural", "control")},
              "edit_status": {arm: dict(Counter(r["edit"] for r in gen.values() if r["arm"] == arm)) for arm in ("coverage_scoped", "evidence_scoped")},
              "matching_scoring_contexts": len(common_hashes),
              "physical_model_attempts": {"generation": generation_cost(), "scoring": score.get("attempts", 0)},
              "rows": rows}
    put(here / "comparison.json", result)
    lib.lock("comparison", [Path(__file__), here / "comparison.json", here / "predictions.lock.json", CONTROLS / "delivery.lock.json",
                             NATURAL / "v30_reference.lock.json", CONTROLS / "reference.json", NATURAL / "v30_reference.json"])
    print("references", result["references"], "edit", result["edit_status"], flush=True)
    for kind, arms in primary.items():
        for arm, r in arms.items():
            print(kind, arm, r, flush=True)


if __name__ == "__main__":
    main()
