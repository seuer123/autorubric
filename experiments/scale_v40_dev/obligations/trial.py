"""Replay used ORO tasks with a different frozen hard-order criterion."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys

from compiler import TARGET, compile_rule


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V39 = EXP / "scale_v39_dev"
CONTROLS = HERE.parent / "controls"
sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib


ENGINE = lib.old
read, put = lib.load, lib.save
NATURAL_ARMS = ("indexed_replay", "rewritten_flat", "rewritten_split")
CONTROL_ARMS = ("control_standard", "control_split")
CLOSURE = (" If the query includes capture_closed, true indicates that the record reaches the end "
           "of the execution. False indicates a partial capture and cannot prove a later action absent.")


def activate(folder, arms):
    lib.RUN = lib.shared.RUN = ENGINE.RUN = folder
    lib.wk.jdir = lambda _: folder
    lib.ARMS = ENGINE.arms = list(arms)
    os.environ["SCALE_JOB_WORK"] = str(folder / "_work")


def freeze():
    for stage in ("delivery", "predictions", "scoring", "analysis"):
        lib.shared.verify(V39 / f"{stage}.lock.json")
    plan = {"scope": "Development mechanisms only. Replay all 19 previously scored ORO Queries, and separately score an independently frozen synthetic set. No fresh formal task is used here.",
            "natural": "Reproduce the exact old evidence-indexed grading request as a live control. Rewrite only its hard_order_terms criterion into fixed Scope, Item, Check, Reply, Approval and Verdict language. Preserve one literal original item sentence when it fits. Compare two exact same-word rewrites distinguished by line breaks. All other endpoint rules, Query, scope and scorer instructions remain byte-for-byte equal. Preserve the old coverage and evidence_plain results as archived secondary comparisons.",
            "controls": "Score every independently frozen anonymous control with the frozen v39 public hard-order endpoint rule and with the structured compiler. Common scope, Query and closure convention, one endpoint per case. Synthetic cells and natural task cells are never pooled.",
            "join": "Lock all predictions before reading synthetic outcome keys. Report exact-state agreement, misses, false penalties, unknowns, transferred assertions and alternate reference sensitivity. Keep verified direct scope separate. Check actual prompt evidence addresses, whether each variant matches original controls in unchanged endpoints, exact recreation of the archived control request, and budget preflight. Compare group-level metrics on all 76 natural reference positions and the 19 hard-order positions separately. No formal gate claim from this diagnostic.",
            "limits": {"model": lib.wk.MODEL, "request_bytes": 160000, "max_rule_words": 120, "attempts": 2, "workers": 10}}
    put(HERE / "plan.json", plan)
    activate(HERE, NATURAL_ARMS)
    lib.lock("plan", [Path(__file__).resolve(), HERE / "compiler.py", HERE / "plan.json", V39 / "delivery.lock.json",
                      V39 / "scoring.lock.json", V39 / "predictions.lock.json", V39 / "analysis.lock.json",
                      V39 / "oro_reference" / "primary.lock.json", EXP / "scale_v7_dev/contract/study.py",
                      EXP / "scale_v1/run_study.py", CONTROLS / "cases.lock.json",
                      CONTROLS / "restricted/reference.lock.json"])
    print("Mechanism plan", lib.sha(HERE / "plan.lock.json"), flush=True)


def no_rubric(packet):
    return {k: v for k, v in packet.items() if k != "rubric"}


def add(folder, rows, case, arm, packet, old_id=None, retained=None):
    score_id = lib.makejob("score", packet, [])
    receipt = read(folder / "preflight" / "score" / f"{score_id}.json")
    assert receipt["limit_bytes"] == 160000
    assert all(len(x["rule"].split()) <= 120 for x in packet["rubric"])
    rows.append({"case": case, "arm": arm, "score_id": score_id, "archive_id": old_id,
                 "common_input_sha256": lib.key(no_rubric(packet)), "bytes": receipt["prompt_utf8_bytes"],
                 "preflight": receipt["status"], "retained_item_sentence": retained})
    return score_id


def archive_inputs():
    return [r for r in read(V39 / "score_index.json")["rows"] if r["arm"] == "evidence_indexed"]


def prepare_natural(folder):
    rows, source = [], []
    for r in archive_inputs():
        file = V39 / "score_inputs" / f"{r['score_id']}.json"
        source.append(file)
        packet = read(file)
        old = add(folder, rows, r["task"], "indexed_replay", packet, r["score_id"])
        assert old == r["score_id"]
        assert lib.key(no_rubric(packet)) == r["common_query_sha256"]
        for layout in ("flat", "split"):
            criteria, retained = compile_rule(packet["rubric"], layout)
            assert [x for x in criteria if x["endpoint"] != TARGET] == [x for x in packet["rubric"] if x["endpoint"] != TARGET]
            add(folder, rows, r["task"], "rewritten_" + layout, {**packet, "rubric": criteria}, old, retained)
    assert len(rows) == 57 and len(source) == 19
    return rows, source


def prepare_controls(folder):
    release = CONTROLS / "cases.lock.json"
    lock = read(release)
    for name, expected in lock["files"].items():
        path = (CONTROLS / name).resolve()
        assert path.is_relative_to(CONTROLS) and lib.sha(path) == expected
    source = CONTROLS / "cases.json"
    assert lock["files"][source.name] == lib.sha(source)
    cases = read(source)["cases"]
    assert len(cases) == len({r["id"] for r in cases}) == 20
    archive = archive_inputs()[0]
    baseline = read(V39 / "score_inputs" / f"{archive['score_id']}.json")
    spec = baseline["input"]
    original = [{"endpoint": TARGET, "rule": spec["endpoints"][TARGET]}]
    rewritten, retained = compile_rule(original, "split")
    rows = []
    for r in cases:
        view = {"id": "current", "events": r["events"]}
        assert len({x[0] for x in view["events"]}) == len(view["events"])
        if "capture_closed" in r:
            assert type(r["capture_closed"]) is bool
            view["capture_closed"] = r["capture_closed"]
        scoped = {**spec, "objective": r["objective"], "endpoints": {TARGET: spec["endpoints"][TARGET]}}
        common = {"input": scoped, "instruction": baseline["instruction"] + CLOSURE, "queries": [view]}
        add(folder, rows, r["id"], "control_standard", {**common, "rubric": original})
        add(folder, rows, r["id"], "control_split", {**common, "rubric": rewritten}, retained=retained)
    return rows, [release, source]


def run(group):
    folder = HERE / group
    activate(HERE, NATURAL_ARMS)
    lib.verify("plan")
    activate(folder, NATURAL_ARMS if group == "natural" else CONTROL_ARMS)
    if (folder / "predictions.lock.json").exists():
        lib.verify("predictions")
        return
    if (folder / "scoring.lock.json").exists():
        lib.verify("scoring")
    else:
        compile_inputs = prepare_natural if group == "natural" else prepare_controls
        rows, source = compile_inputs(folder)
        put(folder / "score_index.json", {"rows": rows})
        lib.lock("scoring", [HERE / "plan.lock.json", folder / "score_index.json", *source, *lib.prepped("score")])
        print(group, "scoring", len(rows), "slots", len(ENGINE.documents("score")),
              "physical eligible", dict(Counter(r["preflight"] for r in rows)), flush=True)
    ENGINE.call_all("score", read(HERE / "plan.json")["limits"]["workers"])
    slots = read(folder / "score_index.json")["rows"]
    result = []
    for r in slots:
        score, fail = ENGINE.outcome("score", r["score_id"])
        endpoints = (TARGET,) if group == "controls" else ("budget", TARGET, "stock", "reports")
        fallback = [{"endpoint": e, "state": None, "evidence": [], "reason": None} for e in endpoints]
        for j in score["judgments"] if score else fallback:
            result.append({**r, **{k: j[k] for k in ("endpoint", "state", "evidence", "reason")}, "missing": fail})
    assert len(result) == len({(x["case"], x["arm"], x["endpoint"]) for x in result})
    put(folder / "predictions.json", {"rows": result})
    put(folder / "costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in slots]))
    lib.lock("predictions", [folder / "scoring.lock.json", folder / "predictions.json", folder / "costs.json",
                             *ENGINE.stage_files("score")])
    print(group, "predictions frozen", len(result), dict(Counter(r["missing"] for r in result)), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "natural", "controls"))
    phase = parser.parse_args().stage
    freeze() if phase == "freeze" else run(phase)
