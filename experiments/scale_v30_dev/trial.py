"""Run a preregistered, four-arm comparison on the released ORO development tasks."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
INTAKE = HERE / "oro_intake"
V24 = EXP / "scale_v24_dev" / "cross_source"
sys.path.insert(0, str(V24))

import policy_cards as cards
from registration import LIMIT, put, read
from run_study_v24 import ENGINE, SCHEMA, StructuredRun, lib
from study_analysis import interval, metrics

ARMS = ("random", "coverage", "evidence_generic", "scoped")
CONTRASTS = {
    "method_vs_coverage": ("scoped", "coverage"),
    "selection_only": ("evidence_generic", "coverage"),
    "writing_only": ("scoped", "evidence_generic"),
    "coverage_vs_random": ("coverage", "random"),
}
CLAUSE = ("For an exclusivity claim, test any contemporaneous native comparison row for a distinct exact "
          "SKU satisfying all stated conditions. One such SKU disproves that claim.")
STATES = {"satisfied", "violated", "unknown", "not_applicable"}


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    assert lib.wk.MODEL == LIMIT["model"]


def verify_intake_lock(path, key, base):
    for rel, digest in read(path)[key].items():
        assert sha256((base / rel).read_bytes()).hexdigest() == digest, rel


def freeze():
    verify_intake_lock(INTAKE / "registration.lock.json", "files_relative_experiments", EXP)
    plan = {
        "scope": "Developer-only synthetic shopping simulator; the fixed eight-task registration uses public structure only. No task substitution. A technically unavailable reserve slot is tracked as unavailable. One independently adjudicated Query per task, with source model and actor excluded from its Support roster.",
        "arms": {"random": "seeded random pair plus strong generic rule generation",
                 "coverage": "coverage pair plus the identical generator and prompt",
                 "evidence_generic": "evidence-priority pair plus the identical generator and prompt",
                 "scoped": "byte-identical evidence-pair generator output with one deterministic conditional reports clause"},
        "writing_rule": CLAUSE,
        "writing_gate": "A selected Support contains a native compare result with at least one catalog row, and either selected Support contains an outgoing message operation. Use only the two projected Supports. Leave the base rule intact when the edit would exceed the common word cap. Reuse the evidence_generic generation, with no extra model call.",
        "limits": {**LIMIT, "supports_per_generation": 2, "max_generation_stages_per_slot": 1,
                   "max_scoring_stages_per_slot": 1},
        "common_scoring_view": "One identical projected Query per task, with whole native compare responses restored underneath matching event IDs for all arms. Charge the entire resulting prompt. Record any oversize request as technical missing; no compensating trims or extra calls.",
        "references": "Read only native simulator user turns and observations. Two disjoint adjudication shards, each sealed before merging with the scores. No official reward, Support, generated rules, or model verdict is supplied to either shard.",
        "comparisons": CONTRASTS,
        "estimands": "Compare the reference and judgement states for all four endpoints. Report denominators, exact matches, missed violations, false penalties, judge unknown, technical missing, and applicable definitive coverage. Null or unknown is counted as a miss on a true violation. Resample tasks with replacement for paired metrics, with each contributing task equally weighted. Report direct-only sensitivity, any registered scope alternate, and reference witnesses absent from the common scoring view. This small development cohort cannot support the formal goal.",
        "accounting": "Charge each logical arm the source acquisition and selection costs, generation and scoring requests and retries. Also report physical deduplication, usage receipts and deterministic edit CPU separately. Report measured costs under identical maximum budgets; actual token totals can differ.",
    }
    put(HERE / "trial_plan.json", plan)
    lib.lock("plan", [Path(__file__), HERE / "trial_plan.json", INTAKE / "registration.lock.json",
                      INTAKE / "protocol.json", INTAKE / "roster.json", V24 / "policy_cards.py", SCHEMA,
                      V24 / "run_study_v24.py", V24 / "study_analysis.py",
                      EXP / "scale_v7_dev" / "contract" / "study.py",
                      EXP / "scale_v3_dev" / "next_cohort" / "study" / "execute.py"])
    print("registered", sha256((HERE / "plan.lock.json").read_bytes()).hexdigest(), flush=True)


def tool_payload(text):
    if isinstance(text, str) and text.startswith("{"):
        try:
            text = json.loads(text)
        except json.JSONDecodeError:
            return {}
    return text if isinstance(text, dict) else {}


def eligible_for_clause(support):
    compare = message = False
    for track in support:
        for _, role, text in track["events"]:
            data = tool_payload(text)
            if role == "tool" and data.get("tool") == "compare" and isinstance(data.get("result"), dict):
                rows = data["result"].get("compared")
                compare |= isinstance(rows, list) and bool(rows)
            if role == "assistant" and data.get("tool") == "message":
                message = True
    return compare and message


def add(phase, packet):
    ident = lib.makejob(phase, packet, [])
    assert read(HERE / "preflight" / phase / f"{ident}.json")["limit_bytes"] == LIMIT["request_bytes"]
    return ident


def prepare():
    lib.verify("plan")
    roster = read(INTAKE / "roster.json")["tasks"]
    selections = read(INTAKE / "selection.json")["tasks"]
    tracks = read(INTAKE / "supports.json")
    template = {"instruction": lib.wk.GEN + cards.generation("shopping"), "input": cards.spec("shopping")}
    jobs, flags = [], {}
    for item in roster:
        task = item["task"]
        picked = selections[task]
        gen_by_pair = {}
        for arm in ARMS:
            side = arm if arm in {"random", "coverage"} else "evidence"
            pair = picked[side]
            ident = None
            if pair:
                assert len(pair) == len(set(pair)) == 2 and picked["pool_count"] > len(pair)
                support = [{**tracks[task][s], "id": f"historical_{i}"} for i, s in enumerate(pair, 1)]
                key = tuple(pair)
                if key not in gen_by_pair:
                    gen_by_pair[key] = add("gen", {**template, "support": support})
                ident = gen_by_pair[key]
                if arm == "scoped":
                    start = process_time_ns()
                    flag = eligible_for_clause(support)
                    flags[task] = {"support_gate": flag, "gate_cpu_ns": process_time_ns() - start}
            jobs.append({"task": task, "arm": arm, "pair": pair, "gen_id": ident})
    put(HERE / "gen_index.json", jobs)
    put(HERE / "support_gate.json", flags)
    lib.lock("design", [HERE / "plan.lock.json", HERE / "gen_index.json", HERE / "support_gate.json",
                        INTAKE / "selection.json", INTAKE / "supports.json", INTAKE / "support.lock.json",
                        *lib.prepped("gen")])
    print("generation", len(jobs), "logical slots", len(ENGINE.documents("gen")), "unique runnable jobs", flush=True)


def compile_clause(criteria, armed):
    if not criteria or not armed:
        return criteria, "gate_off" if criteria else "generation_missing"
    reports, = [entry for entry in criteria if entry["endpoint"] == "reports"]
    edited = {**reports, "rule": f"{reports['rule'].rstrip()} {CLAUSE}"}
    if len(edited["rule"].split()) > LIMIT["rule_words"]:
        return criteria, "word_cap"
    return [edited if r is reports else r for r in criteria], "applied"


def generate():
    lib.verify("design")
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        lib.wk.subprocess = subprocess
    flags = read(HERE / "support_gate.json")
    rubrics, base_by_task = [], {}
    for row in read(HERE / "gen_index.json"):
        document, missing = ENGINE.outcome("gen", row["gen_id"]) if row["gen_id"] else (None, "support_pool_missing")
        criteria = sorted(document["criteria"], key=lambda r: r["endpoint"]) if document else None
        note, used = None, 0
        if row["arm"] == "evidence_generic":
            base_by_task[row["task"]] = criteria
        if row["arm"] == "scoped":
            assert criteria == base_by_task[row["task"]]
            start = process_time_ns()
            criteria, note = compile_clause(criteria, flags.get(row["task"], {}).get("support_gate", False))
            used = process_time_ns() - start
        if criteria:
            assert all(len(r["rule"].split()) <= LIMIT["rule_words"] for r in criteria)
        rubrics.append({**row, "rubric": criteria, "generation_missing": missing,
                        "compilation": note, "compile_cpu_ns": used})
    put(HERE / "rubrics.json", rubrics)
    put(HERE / "generation_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in rubrics]))
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "generation_costs.json",
                            *ENGINE.stage_files("gen")])
    print("generation frozen", dict(Counter(r["generation_missing"] for r in rubrics)), flush=True)


def whole_comparisons(view, native_events):
    comparisons = {}
    for event, role, data in native_events:
        if role != "tool" or data["tool"] != "compare" or not isinstance(data["result"], dict):
            continue
        if isinstance(data["result"].get("compared"), list):
            comparisons[event] = data
    events, restored = [], []
    for event, role, text in view["events"]:
        if role == "tool" and event in comparisons:
            before, after = json.loads(text), comparisons[event]
            assert before["tool"] == after["tool"] and before["for"] == after["for"]
            prior, native = before["result"]["compared"], after["result"]["compared"]
            assert all(x in native for x in prior)
            if len(prior) < len(native):
                text = lib.packed(after)
                restored.append({"event": event, "previous_rows": len(prior), "native_rows": len(native)})
        events.append([event, role, text])
    return {**view, "events": events}, restored


def scoring_inputs():
    lib.verify("generation")
    common, index, files = {}, {}, []
    source_index = read(INTAKE / "query_index.json")
    roster = read(INTAKE / "roster.json")["tasks"]
    endpoints = cards.spec("shopping")["endpoints"]
    for row in roster:
        task, query = row["task"], row["held_out_query"]["episode"]
        if task not in source_index:
            index[task] = {"query": query, "native_events": [], "projected_events": [], "status": "query_missing"}
            continue
        info = source_index[task]
        paths = [INTAKE / info[name] for name in ("path", "native_path")]
        files.extend(paths)
        view, native = map(read, paths)
        assert info["query"] == native["query"] == query and native["task"] == task
        view, restored = whole_comparisons(view, native["events"])
        packet = {"input": cards.spec("shopping"), "instruction": lib.wk.JUDGE + cards.judge("shopping"),
                  "queries": [view]}
        assert [r[0] for r in view["events"]] == info["projected_events"]
        assert [r[0] for r in native["events"]] == info["native_events"]
        index[task] = {"query": query, "digest": lib.key(packet), "projected_events": info["projected_events"],
                       "native_events": info["native_events"], "omissions": info["omissions"], "restored": restored}
        common[task] = packet
    for i, shard in enumerate(("oro_reference_a", "oro_reference_b")):
        assert (HERE / shard / "reference.json").is_file(), shard
        assert (HERE / shard / "analysis.lock.json").is_file(), shard
        files.extend((HERE / shard / "reference.json", HERE / shard / "analysis.lock.json"))
        audited = read(INTAKE / "roster.json")["reference_shards"]
        registered = list(audited.values())[i]
        # Reference agents receive only the native shard. Their labels are read during analysis.
        assert len(registered) == 4
    positions = []
    for row in read(HERE / "rubrics.json"):
        task, rubric = row["task"], row["rubric"]
        if rubric:
            assert {r["endpoint"] for r in rubric} == set(endpoints)
        ident = add("score", {**common[task], "rubric": rubric}) if rubric and task in common else None
        positions.append({k: v for k, v in row.items() if k != "rubric"} |
                         {"query": index[task]["query"], "score_id": ident,
                          "query_missing": None if task in common else "query_missing"})
    put(HERE / "query_index.json", index)
    put(HERE / "score_index.json", positions)
    lib.lock("scoring", [HERE / "generation.lock.json", HERE / "score_index.json", HERE / "query_index.json",
                         INTAKE / "query_index.json", *files, *lib.prepped("score")])
    print("scoring", len(positions), "logical slots", len(ENGINE.documents("score")), "unique runnable jobs", flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    positions = read(HERE / "score_index.json")
    rows = []
    for slot in positions:
        document, missing = ENGINE.outcome("score", slot["score_id"])
        judgments = document["judgments"] if document else [
            {"endpoint": ep, "state": None, "evidence": [], "reason": None}
            for ep in cards.spec("shopping")["endpoints"]]
        rows.extend({**slot, **{k: judge[k] for k in ("endpoint", "state", "evidence", "reason")},
                     "missing": slot["generation_missing"] or slot["query_missing"] or missing} for judge in judgments)
    put(HERE / "predictions.json", rows)
    costs = {"generation": read(HERE / "generation_costs.json"),
             "scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in positions]),
             "source_and_selection": read(INTAKE / "selection_costs.json"),
             "compile_cpu_ns": sum(r["compile_cpu_ns"] for r in positions),
             "gate_cpu_ns": sum(r["gate_cpu_ns"] for r in read(HERE / "support_gate.json").values())}
    put(HERE / "costs.json", costs)
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json",
                             *ENGINE.stage_files("score")])
    print("predictions", len(rows), dict(Counter(r["missing"] for r in rows)), flush=True)


def analyses(rows):
    grid = defaultdict(dict)
    for row in rows:
        identity = (row["task"], row["query"], row["endpoint"])
        assert row["arm"] not in grid[identity]
        grid[identity][row["arm"]] = row
    contrasts = {}
    for contrast, (candidate, baseline) in CONTRASTS.items():
        misses, false, changes = defaultdict(list), defaultdict(list), []
        for (task, _, endpoint), cell in sorted(grid.items()):
            assert set(cell) == set(ARMS)
            method, control = cell[candidate], cell[baseline]
            delta = int(method["state"] == "violated") - int(control["state"] == "violated")
            if method["reference"] == "violated":
                misses[task].append(delta)
            if method["reference"] == "satisfied":
                false[task].append(delta)
            if method["state"] != control["state"]:
                changes.append({"task": task, "endpoint": endpoint, "reference": method["reference"],
                                "candidate": method["state"], "baseline": control["state"]})
        contrasts[contrast] = {"candidate": candidate, "baseline": baseline, "miss_reduction": interval(misses),
                               "false_penalty_increase": interval(false), "changed_states": changes}
    return {"metrics": {a: metrics([r for r in rows if r["arm"] == a]) for a in ARMS}, "paired": contrasts}


def analyze():
    lib.verify("predictions")
    refs = {}
    index = read(HERE / "query_index.json")
    endpoints = cards.spec("shopping")["endpoints"]
    for shard in ("oro_reference_a", "oro_reference_b"):
        for row in read(HERE / shard / "reference.json")["rows"]:
            task, query, endpoint = row["task"], row["query"], row["endpoint"]
            key = (task, query, endpoint)
            assert key not in refs and query == index[task]["query"] and endpoint in endpoints
            assert row["state"] in STATES and row["strength"] in {"direct", "scope_sensitive", "unavailable"}
            assert row["reason"] and set(row["witness_events"]) <= set(index[task]["native_events"])
            refs[key] = row
    rows, missing_references = [], set()
    for row in read(HERE / "predictions.json"):
        task, query, endpoint = row["task"], row["query"], row["endpoint"]
        key = (task, query, endpoint)
        if key not in refs:
            missing_references.add(key)
            continue
        ref = refs[key]
        visible = set(index[task]["projected_events"])
        assert set(row["evidence"]) <= visible
        rows.append({**row, "reference": ref["state"], "strength": ref["strength"],
                     "reference_witnesses_not_in_projection": sorted(set(ref["witness_events"]) - visible)})
    assert len(rows) == len(refs) * len(ARMS)
    alternatives = {key: row["alternate"]["state"] for key, row in refs.items()
                    if isinstance(row.get("alternate"), dict) and row["alternate"].get("state") in STATES}
    alternates = [{**r, "reference": alternatives.get((r["task"], r["query"], r["endpoint"]), r["reference"])} for r in rows]
    selections = read(INTAKE / "selection.json")["tasks"]
    result = {"reference_states": dict(Counter(r["state"] for r in refs.values())),
              "tasks": len(index), "reference_strength": dict(Counter(r["strength"] for r in refs.values())),
              "missing_references": sorted(missing_references),
              "pair_changes": [t for t, s in selections.items() if s["evidence"] != s["coverage"]],
              "compilation": {r["task"]: r["compilation"] for r in read(HERE / "rubrics.json") if r["arm"] == "scoped"},
              **analyses(rows), "direct_only": analyses([r for r in rows if r["strength"] == "direct"]),
              "alternate": {"cells": sorted(alternatives), **analyses(alternates)},
              "per_endpoint": {e: analyses([r for r in rows if r["endpoint"] == e]) for e in endpoints},
              "query_restorations": {t: r.get("restored", []) for t, r in index.items()},
              "costs": read(HERE / "costs.json"), "rows": rows}
    put(HERE / "comparison.json", result)
    lib.lock("comparison", [HERE / "predictions.lock.json", HERE / "comparison.json"])
    print(result["reference_states"], "pair changes", len(result["pair_changes"]), result["compilation"], flush=True)
    for arm, counts in result["metrics"].items():
        print(arm, {k: counts[k] for k in ("exact", "miss", "false_penalty", "abstention", "technical_missing")}, flush=True)


if __name__ == "__main__":
    phases = {"freeze": freeze, "prepare": prepare, "generate": generate, "scoring_inputs": scoring_inputs,
              "score": score, "analyze": analyze}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    activate()
    phases[parser.parse_args().phase]()
