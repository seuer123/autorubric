"""Run frozen ORO generation and evaluation without joining any reference labels."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

from material_gate import QUERY, SUPPORT, verify
from register import EXP, HERE, REPO, digest, put, read


V24 = EXP / "scale_v24_dev" / "cross_source"
sys.path.insert(0, str(V24))
import policy_cards as cards
from run_study_v24 import ENGINE, SCHEMA, StructuredRun, lib


ARMS = ("random", "coverage", "evidence_plain", "evidence_indexed")
V31 = EXP / "scale_v31_dev" / "readable_view"
sys.path.insert(0, str(V31))
from tables import restore, wire

method_spec = importlib.util.spec_from_file_location("oro_prospective_method", HERE / "method.py")
method = importlib.util.module_from_spec(method_spec)
method_spec.loader.exec_module(method)


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    policy = read(HERE / "protocol.json")
    assert set(policy["arms"]) == set(ARMS) and lib.wk.MODEL == policy["limits"]["model"]


def seal(name, *files):
    lib.lock(name, list(files))


def request(phase, packet):
    ident = lib.makejob(phase, packet, [])
    receipt = read(HERE / "preflight" / phase / f"{ident}.json")
    assert receipt["limit_bytes"] == 160000
    return ident, receipt


def prepare_generation():
    lib.verify("material")
    material = read(HERE / "material.json")["tasks"]
    selections = read(SUPPORT / "selection.json")["tasks"]
    supports = read(SUPPORT / "admission.json")["tasks"]
    template = {"instruction": lib.wk.GEN + cards.generation("shopping"), "input": cards.spec("shopping")}
    rows, timings = [], {}
    for record in read(HERE / "roster.json")["tasks"]:
        task = record["task"]
        pick = selections[task]
        started = process_time_ns()
        for arm in ARMS:
            side = "evidence" if arm.startswith("evidence_") else arm
            pair = pick[side] if material[task]["admitted"] else []
            status, ident, size, reason, added = "material_unavailable", None, None, "material_unavailable", 0
            if pair:
                assert len(set(pair)) == 2 and pick["pool_count"] > len(pair)
                actual = []
                for slot, j in zip(pair, (1, 2), strict=True):
                    m = supports[task]["roles"][slot]
                    p = SUPPORT / m["file"]
                    assert digest(p) == m["sha256"]
                    old = read(p)
                    source_role = record["support_pool"][int(slot[1:]) - 1]
                    assert old["source_binding"]["identity"] == source_role
                    actual.append({**old["view"], "id": f"historical_{j}"})
                packet = {**template, "support": actual}
                reason = "plain"
                if arm == "evidence_indexed":
                    candidate = next(c for c in pick["pairs"] if c["pair"] == pair)
                    ordinary = packet
                    packet, reason = method.with_index(packet, candidate)
                    assert packet["input"] == ordinary["input"] and packet["support"] == ordinary["support"]
                    added = len(lib.packed(packet).encode()) - len(lib.packed(ordinary).encode())
                ident, receipt = request("gen", packet)
                status, size = receipt["status"], receipt["prompt_utf8_bytes"]
            rows.append({"task": task, "arm": arm, "pair": pair, "gen_id": ident, "generation_preflight": status,
                         "bytes": size, "index_status": reason, "additional_index_bytes": added})
        timings[task] = process_time_ns() - started
    assert len(rows) == 76 and len({(p["task"], p["arm"]) for p in rows}) == len(rows)
    for task in material:
        selected = [p for p in rows if p["task"] == task]
        a, b = selected[-2:]
        assert a["pair"] == b["pair"]
        if b["index_status"] != "verified_index":
            assert a["gen_id"] == b["gen_id"]
    ledger = HERE / "compile_costs.json"
    if not ledger.exists():
        put(ledger, {"compile_cpu_ns_by_task": timings, "support_costs_sha256": digest(SUPPORT / "selection_costs.json"),
                     "fresh_downloads": 0})
    put(HERE / "gen_index.json", {"rows": rows})
    seal("generation_design", Path(__file__), HERE / "protocol.json", HERE / "material.lock.json", HERE / "gen_index.json", ledger,
         HERE / "method.py", SUPPORT / "support.lock.json", SCHEMA, V24 / "policy_cards.py", V24 / "run_study_v24.py",
         EXP / "scale_v7_dev/contract/study.py", EXP / "scale_v1/run_study.py", *lib.prepped("gen"))
    print("Generation preflight", dict(Counter(x["generation_preflight"] for x in rows)),
          "new physical jobs", len(ENGINE.documents("gen")),
          "verified index pairs", sum(x["index_status"] == "verified_index" for x in rows), flush=True)


def generate():
    lib.verify("generation_design")
    workers = read(HERE / "protocol.json")["limits"]["workers"]
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", workers)
    finally:
        lib.wk.subprocess = subprocess
    endpoints = set(cards.spec("shopping")["endpoints"])
    rubrics = []
    for r in read(HERE / "gen_index.json")["rows"]:
        value, failure = ENGINE.outcome("gen", r["gen_id"])
        rules = sorted(value["criteria"], key=lambda x: x["endpoint"]) if value else None
        if rules:
            assert {c["endpoint"] for c in rules} == endpoints and all(len(c["rule"].split()) <= 120 for c in rules)
        rubrics.append({**r, "rubric": rules, "generation_missing": failure})
    put(HERE / "rubrics.json", {"rows": rubrics})
    put(HERE / "generation_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in rubrics]))
    seal("generation", HERE / "generation_design.lock.json", HERE / "rubrics.json", HERE / "generation_costs.json",
         *ENGINE.stage_files("gen"))
    print("Frozen rubrics", dict(Counter(x["generation_missing"] for x in rubrics)), flush=True)


def prepare_scoring():
    lib.verify("generation")
    reference_lock = HERE / "oro_reference" / "primary.lock.json"
    verify(reference_lock, REPO)
    s = read(HERE / "material.json")["tasks"]
    scope = {"input": cards.spec("shopping"), "instruction": lib.wk.JUDGE + cards.judge("shopping")}
    views, slots, paths = {}, [], []
    for r in read(HERE / "rubrics.json")["rows"]:
        task = r["task"]
        m = s[task]
        if m["admitted"] and task not in views:
            admission = read(QUERY / "admission" / f"{task}.json")
            path = QUERY / "scoring" / f"{task}.json"
            assert digest(path) == m["view_budget"]["scoring_sha256"]
            view = read(path)
            content = wire(restore(view)).encode()
            assert sha256(content).hexdigest() == admission["restored_common_wire_sha256"]
            views[task] = {**scope, "queries": [view]}
            paths.append(path)
        ident, size, common_hash = None, None, None
        reason = r["generation_missing"] or "material_unavailable"
        if task in views:
            common_hash = lib.key(views[task])
            if r["rubric"]:
                ident, receipt = request("score", {**views[task], "rubric": r["rubric"]})
                reason, size = receipt["status"], receipt["prompt_utf8_bytes"]
        slots.append({"task": task, "query": m["query"], "arm": r["arm"], "gen_id": r["gen_id"], "score_id": ident,
                      "preflight": reason, "bytes": size, "common_query_sha256": common_hash})
    put(HERE / "score_index.json", {"rows": slots})
    seal("scoring", HERE / "generation.lock.json", reference_lock, QUERY / "delivery.lock.json", HERE / "score_index.json",
         V31 / "tables.py", *paths, *lib.prepped("score"))
    print("Scoring preflight", dict(Counter(r["preflight"] for r in slots)), "unique jobs", len(ENGINE.documents("score")), flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", read(HERE / "protocol.json")["limits"]["workers"])
    slots = read(HERE / "score_index.json")["rows"]
    rows = []
    for slot in slots:
        result, failure = ENGINE.outcome("score", slot["score_id"])
        fallback = [{"endpoint": e, "state": None, "evidence": [], "reason": None} for e in cards.spec("shopping")["endpoints"]]
        for judgment in result["judgments"] if result else fallback:
            rows.append({**slot, **{k: judgment[k] for k in ("endpoint", "state", "evidence", "reason")},
                         "missing": None if result else slot["preflight"] if slot["preflight"] != "eligible" else failure})
    assert len(rows) == 304 and len({(r["task"], r["query"], r["arm"], r["endpoint"]) for r in rows}) == 304
    put(HERE / "predictions.json", {"rows": rows})
    put(HERE / "scoring_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    seal("predictions", HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json", *ENGINE.stage_files("score"))
    print("Predictions locked", dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "generate", "score"))
    option = parser.parse_args()
    activate()
    jobs = (("generation_design", prepare_generation),)
    if option.stage in {"generate", "score"}:
        jobs += (("generation", generate),)
    if option.stage == "score":
        jobs += (("scoring", prepare_scoring), ("predictions", score))
    for state, job in jobs:
        if (HERE / f"{state}.lock.json").exists():
            lib.verify(state)
        else:
            job()
