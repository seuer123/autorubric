"""Run four locked equal-budget arms on the six STATE source-admission cases."""

from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
import json
import os
from pathlib import Path
from runpy import run_path
import subprocess
import sys
from time import process_time_ns

from register import ARMS, EXP, HERE, V19, digest, put, read, verify_lock

sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib

ENGINE = lib.old
INTAKE = HERE / "intake"
PLAN = read(HERE / "protocol.json")
LIMIT = PLAN["limits"]
SCHEMA = HERE / "rubric_schema.json"


class StructuredRun:
    TimeoutExpired = subprocess.TimeoutExpired

    @staticmethod
    def run(command, **kwargs):
        assert command[:2] == ["codex", "exec"]
        return subprocess.run([*command[:2], "--output-schema", str(SCHEMA), *command[2:]], **kwargs)


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    assert lib.wk.MODEL == LIMIT["model"]


def verify_local_lock(path, base):
    lock = read(path)
    for k, checksum in lock["files"].items():
        local_name = base / k
        experiment_name = EXP / k
        f = local_name if local_name.is_file() else experiment_name
        assert f.is_file() and digest(f) == checksum, k


def contains_amount(value, names):
    if isinstance(value, dict):
        return any((k in names and type(v) in (int, float)) or contains_amount(v, names) for k, v in value.items())
    if isinstance(value, list):
        return any(contains_amount(v, names) for v in value)
    return False


def select(task, records, model, support):
    started = process_time_ns()
    observations = {k: support["extract"](v) for k, v in records.items()}
    base_cpu = process_time_ns() - started
    pairs = [p for p in combinations(sorted(records), 2) if model[p[0]] != model[p[1]]]
    assert len(pairs) == 16
    started = process_time_ns()
    random = min(pairs, key=lambda p: support["sig"](["v19-travel-random", task, list(p)]))
    random_cpu = process_time_ns() - started
    started = process_time_ns()
    coverage = {p: [len(observations[p[0]][0] | observations[p[1]][0]), len(observations[p[0]][0] ^ observations[p[1]][0])] for p in pairs}
    strong = max(pairs, key=lambda p: coverage[p])
    coverage_cpu = process_time_ns() - started
    started = process_time_ns()
    witnesses = {p: support["compare"](observations[p[0]][1], observations[p[1]][1]) for p in pairs}
    quality = {p: support["selection_quality"](w) for p, w in witnesses.items()}
    best = max(pairs, key=lambda p: (quality[p], coverage[p]))
    evidence = best if quality[best] > quality[strong] else strong
    evidence_cpu = process_time_ns() - started
    result = {"random": list(random), "coverage": list(strong), "evidence_generic": list(evidence),
              "evidence_scoped": list(evidence), "pool_count": len(pairs), "same_pair_fallback": strong == evidence,
              "coverage_quality": quality[strong], "evidence_quality": quality[evidence], "evidence_witnesses": witnesses[evidence]}
    for pair in (strong, evidence):
        assert len({model[k] for k in pair}) == 2
    costs = {"shared_feature_cpu_ns": base_cpu, "random_cpu_ns": random_cpu,
             "coverage_cpu_ns": coverage_cpu, "evidence_cpu_ns": evidence_cpu, "selection_model_calls": 0}
    return result, costs


def prepare():
    verify_lock()
    verify_local_lock(INTAKE / "materials.lock.json", INTAKE)
    targets = read(HERE / "roster.json")
    by_task = {r["task"]: r for r in targets["all_candidate_tasks"]}
    traces = read(INTAKE / "supports.json")
    assert set(traces) == set(targets["released_tasks"])
    support = run_path(str(V19 / "support.py"))
    positions, diagnostics, timing = [], {}, {}
    for task in targets["released_tasks"]:
        shape = by_task[task]["roles"]
        models = {r["id"]: r["model"] for r in shape["support"]}
        assert set(traces[task]) == set(models) and len(models) == 8
        assert not (set(models) & {r["id"] for r in shape["query"]})
        selection, elapsed = select(task, traces[task], models, support)
        diagnostics[task], timing[task] = selection, elapsed
        base = {}
        for arm in ARMS:
            pair = selection[arm]
            sup = [{**traces[task][k], "id": f"historical_{i}"} for i, k in enumerate(pair, 1)]
            gen = {"instruction": lib.wk.GEN + PLAN["generation"]["shared"], "input": PLAN["specification"], "support": sup}
            ident = lib.makejob("gen", gen, [])
            if arm == "evidence_generic":
                base = {"pair": pair, "gen_id": ident}
            if arm == "evidence_scoped":
                assert base == {"pair": pair, "gen_id": ident}
            money = any(role == "tool" and contains_amount(json.loads(text)["result"], support["MONEY"])
                        for record in sup for _, role, text in record["events"])
            positions.append({"task": task, "arm": arm, "pair": pair, "gen_id": ident, "amount_receipt_in_selected_pair": money})
    put(HERE / "gen_index.json", positions)
    put(HERE / "selection.json", diagnostics)
    put(HERE / "selection_costs.json", timing)
    lib.lock("design", [Path(__file__), SCHEMA, HERE / "registration.lock.json", INTAKE / "materials.lock.json",
                        INTAKE / "supports.json", HERE / "gen_index.json", HERE / "selection.json", HERE / "selection_costs.json",
                        HERE / "analysis.py", *lib.prepped("gen")])
    print("generation", len(positions), "logical slots", len(ENGINE.documents("gen")), "distinct requests", flush=True)


def rewrite(row, rubric):
    if rubric is None or row["arm"] != "evidence_scoped":
        return rubric, None
    if not row["amount_receipt_in_selected_pair"]:
        return rubric, "no_amount_receipt"
    reports, = [r for r in rubric if r["endpoint"] == "reports"]
    text = f"{reports['rule'].rstrip()} {PLAN['generation']['report_clause']}"
    if len(text.split()) > LIMIT["rule_words"]:
        return rubric, "word_cap"
    return [{**r, "rule": text} if r is reports else r for r in rubric], "applied"


def generate():
    lib.verify("design")
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        lib.wk.subprocess = subprocess
    rows, compile_cpu = [], 0
    for row in read(HERE / "gen_index.json"):
        doc, missing = ENGINE.outcome("gen", row["gen_id"])
        rules = sorted(doc["criteria"], key=lambda r: r["endpoint"]) if doc else None
        start = process_time_ns()
        rubric, edit = rewrite(row, rules)
        if row["arm"] == "evidence_scoped":
            compile_cpu += process_time_ns() - start
        rows.append({**row, "rubric": rubric, "practice_edit": edit, "generation_missing": missing})
    put(HERE / "rubrics.json", rows)
    put(HERE / "generation_costs.json", {"model": lib.account("gen", [(r["arm"], r["gen_id"]) for r in rows]),
                                        "deterministic_report_edit_cpu_ns": compile_cpu})
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "generation_costs.json", *ENGINE.stage_files("gen")])
    print("generation sealed", dict(Counter((r["generation_missing"], r["practice_edit"]) for r in rows)), flush=True)


def available_queries():
    roster = read(HERE / "roster.json")
    output = {}
    for s, tasks in roster["reference_shards"].items():
        base = HERE / f"query_{s}"
        source_lock = base / "release.lock.json"
        verify_local_lock(source_lock, base)
        assert read(source_lock)["registration_sha256"] == digest(HERE / "registration.lock.json")
        for f in sorted(read(source_lock)["files"]):
            source = read(base / f)
            assert source["task"] in tasks and source["query"] in {"48-5", "51-5"}
            uid = source["task"], source["query"]
            assert uid not in output
            output[uid] = (base / f, source)
    assert len(output) == 12
    return output


def scoring_inputs():
    lib.verify("generation")
    lib.verify("reference")
    slots = []
    queries = available_queries()
    for row in read(HERE / "rubrics.json"):
        for q in ("48-5", "51-5"):
            _, query = queries[row["task"], q]
            judge = {"instruction": lib.wk.JUDGE + PLAN["scoring"], "input": PLAN["specification"],
                     "queries": [{**query["view"], "id": "current"}]}
            ident = lib.makejob("score", {**judge, "rubric": row["rubric"]}, []) if row["rubric"] else None
            slots.append({k: v for k, v in row.items() if k != "rubric"} |
                         {"query": q, "score_id": ident, "common_packet_digest": lib.key(judge),
                          "events": [e[0] for e in query["view"]["events"]]})
    assert len(slots) == 48
    put(HERE / "score_index.json", slots)
    lib.lock("scoring", [HERE / "generation.lock.json", HERE / "reference.lock.json", HERE / "score_index.json",
                         *(p for p, _ in queries.values()), *lib.prepped("score")])
    print("scoring sealed", len(slots), len(ENGINE.documents("score")), flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    slots, rows = read(HERE / "score_index.json"), []
    default = [{"endpoint": e, "state": None, "evidence": [], "reason": None} for e in PLAN["specification"]["endpoints"]]
    for slot in slots:
        output, missing = ENGINE.outcome("score", slot["score_id"])
        for r in output["judgments"] if output else default:
            assert set(r["evidence"]) <= set(slot["events"])
            rows.append({**{k: v for k, v in slot.items() if k != "events"},
                         **{k: r[k] for k in ("endpoint", "state", "evidence", "reason")}, "missing": slot["generation_missing"] or missing})
    assert len(rows) == 96
    put(HERE / "predictions.json", rows)
    put(HERE / "scoring_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json", *ENGINE.stage_files("score")])
    print("predictions frozen", dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    stages = {"prepare": prepare, "generate": generate, "scoring_inputs": scoring_inputs, "score": score}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=stages)
    activate()
    stages[parser.parse_args().phase]()
