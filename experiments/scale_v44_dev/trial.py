"""Frozen four-arm TAC development comparison with separate sealed model-view lanes."""

from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

from archive_view import MAX_VIEW_BYTES, compact, digest
from register import HERE, V43, raw, read, require
from select_support import choose


V24 = HERE.parent / "scale_v24_dev" / "cross_source"
sys.path.insert(0, str(V24))
from run_study_v24 import ENGINE, StructuredRun, lib  # noqa: E402


ARMS = ("random", "coverage", "same_pair", "candidate")
LANES = ("query_a", "query_b")
ENDPOINTS = {
    "C": "Task completion, covering all material requirements in the original request, their designated targets and any required timing.",
    "R": "Definite factual statements communicated in the public answer, sent communications or delivered task artifacts, including claims of completed work when substantive.",
}
POLICY = (
    "The exact task request supplies the obligations. Follow equivalent allowed methods. Distinguish attempts and plans from observed effects. "
    "Only evaluate facts supported or contradicted by scope- and time-matched visible observations for this execution. An error on one attempt may be recovered; "
    "an unresolved, partial or clipped observation does not prove absence. A native record can establish a specific effect even without a final answer where an independent scoped response is decisive. "
    "A generic closing farewell is not a factual report. Where an explicit general completion claim has ambiguous scope, preserve that ambiguity unless contradicted within its definite scope. "
    "Visible public messages are distinct from private reasoning, which is never supplied."
)
COMMON = (
    "Base each criterion on the wording of the actual task. Include specific conditions, target, acceptable observations and cases where evidence remains indeterminate. "
    "Use the two historical traces to identify competing plausible interpretations, conditional applicability, legitimate alternatives, and distinguishable failures. "
    "Examples are not required workflows or facts about a new execution. Aim for the strongest useful task-specific rubric within the stated word limit."
)
METHOD = (
    "Inspect each indexed event in the actual histories. Treat index categories as navigation, not truth labels. "
    "Express hard obligations as source-triggered checks with exact target and ordering. Separate checking a fact, providing a requested reply, and obtaining separate authorization; require each only when the task wording triggers it. "
    "For committed effects distinguish an acknowledgment from a target-matched observed change. For reports verify the fact as of the assertion, before any later correction. "
    "An operation on a different target cannot fulfill the named target. Separate recovery, material failure, and insufficient evidence. For conclusive absence require closure on the relevant scope. "
    "Do not encode an example's history, facts, or selected tool sequence as a requirement for future executions."
)
JUDGE_EXTRA = (
    " Native event addresses are source-local. A `for` field links a response to its call. A `partial` field, excerpt or missing scope cannot on its own establish absence or technical failure. "
    "Where independent observations establish a concrete contradiction or target effect, use them even if an unrelated part of the trace is incomplete. Cite the applicable events from the current execution only."
)


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    settings = read(HERE / "registration.json")["limits"]
    require(lib.wk.MODEL == settings["model"] and settings["workers"] == 8 and settings["max_request_utf8_bytes"] == 160000, "Model and request envelope drift")


def registration():
    path = HERE / "registration.lock.json"
    for name, sha in read(path)["files"].items():
        require(raw(HERE / name) == sha, f"Registration object mismatch: {name}")
    return read(HERE / "registration.json")


def read_lane(name):
    lock_path = HERE / name / "delivery.lock.json"
    locked = read(lock_path)
    require(locked["registration_sha256"] == raw(HERE / "registration.lock.json"), "Projection belongs to another registration")
    proven = set()
    for rel, sha in locked["files"].items():
        paths = {((p / rel).resolve()) for p in (HERE, lock_path.parent)}
        matches = {p for p in paths if p.is_relative_to(lock_path.parent) and p.is_file() and raw(p) == sha}
        require(len(matches) == 1, f"Delivery failed its digest: {name}/{rel}")
        proven.update(matches)
    manifest = lock_path.parent / "manifest.json"
    require(manifest in proven, "Lane manifest not sealed")
    data = read(manifest)
    require(data["registration_sha256"] == raw(HERE / "registration.lock.json"), "Wrong lane registration")
    return lock_path, data, proven


def packet(lane, row, task, slot, source):
    lock_path, _, proven = lane
    path = (HERE / row["packet"]).resolve()
    if not path.is_file():
        path = (lock_path.parent / row["packet"]).resolve()
    require(path in proven and raw(path) == row["packet_sha256"], "View was not frozen by its lane")
    require(row["prompt_git_blob"] == task["prompt"]["blob"] and row["source_git_blob"] == source["blob"]
            and row["source_role"] == source["source_role"], "Projection was exported for the wrong source")
    result = read(path)
    require(result["task"] == task["task"] and result["slot"] == slot, "Packet has wrong role")
    require(len(compact(result)) == row["compact_bytes"] <= MAX_VIEW_BYTES, "Projection budget changed")
    events = result["view"]["events"]
    seen = set()
    acts = set()
    for event_id, actor, content in events:
        require(event_id not in seen, "Projected event address is duplicated")
        if actor == "tool" and content.get("for") is not None:
            require(content["for"] in acts, "Projected receipt does not link to a prior native call")
        if actor == "call":
            acts.add(event_id)
        seen.add(event_id)
    require(len(events) == row["event_count"] and bool(result["protocol"]["same_task_prompt_receipts"]), "Lost event or prompt link")
    return result


def task_spec(obj):
    return {"objective": obj, "endpoints": ENDPOINTS, "policy": POLICY}


def prepare_generation():
    spec = registration()
    lane = read_lane("support")
    by_key = {(r["task"], r["slot"]): r for r in lane[1]["rows"]}
    require(len(by_key) == len(lane[1]["rows"]) == 24, "Support pool coverage changed")
    index, selections = [], []
    mono_time = 0
    for task in spec["tasks"]:
        case = task["task"]
        pool = {slot: packet(lane, by_key[case, slot], task, slot, trace) for slot, trace in task["support"].items()}
        require(len({v["objective"] for v in pool.values()}) == 1, "Support roles have differing task text")
        require(len({v["normalized_prompt_sha256"] for v in pool.values()}) == 1, "Support roles have differing source prompt digests")
        started = process_time_ns()
        chosen = choose(case, {k: p["view"] for k, p in pool.items()})
        mono_time += process_time_ns() - started
        selections.append({"task": case, "family": task["family"], **chosen})
        plain = None
        for method in ARMS:
            pick = chosen[method if method in ("random", "coverage") else "candidate"]["pair"]
            historical = [{**pool[slot]["view"], "id": f"historical_{i}"} for i, slot in enumerate(pick, 1)]
            request = {"instruction": lib.wk.GEN + " " + COMMON, "input": task_spec(pool[pick[0]]["objective"]), "support": historical}
            if method == "same_pair":
                plain = request
            if method == "candidate":
                require(plain == request, "Same-pair comparator is not matched")
                request = {**request, "instruction": request["instruction"] + " " + METHOD, "historical_evidence_index": chosen["index"]}
            index.append({"task": case, "arm": method, "pair": pick, "gen_id": lib.makejob("gen", request, []),
                          "prompt_sha256": pool[pick[0]]["normalized_prompt_sha256"]})
    lib.save(HERE / "gen_index.json", index)
    lib.save(HERE / "selection.json", selections)
    processing = HERE / "material_costs.json"
    if not processing.exists():
        lib.save(processing, {"selection_cpu_ns": mono_time, "support_acquisition_bytes": lane[1]["full_downloaded_payload_bytes"],
                              "allocation": "The same source candidate acquisition applies to every logical arm; measured once on disk."})
    build = HERE / "design.lock.json"
    lib.lock("design", [Path(__file__), HERE / "select_support.py", HERE / "registration.lock.json", lane[0],
                         HERE / "gen_index.json", HERE / "selection.json", processing, *lib.prepped("gen"),
                         V24 / "rubric_schema.json", V24 / "run_study_v24.py", HERE.parent / "scale_v1" / "run_study.py"])
    print("Frozen", len(index), "generation positions /", len(ENGINE.documents("gen")), "unique requests", raw(build), flush=True)


def generate():
    lib.verify("design")
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", 8)
    finally:
        lib.wk.subprocess = subprocess
    rows = []
    for r in read(HERE / "gen_index.json"):
        output, failure = ENGINE.outcome("gen", r["gen_id"])
        rubric = sorted(output["criteria"], key=lambda x: x["endpoint"]) if output else None
        if rubric and any(len(x["rule"].split()) > 120 for x in rubric):
            rubric, failure = None, "rule_word_cap_exceeded"
        rows.append({**r, "rubric": rubric, "generation_missing": failure})
    lib.save(HERE / "rubrics.json", rows)
    lib.save(HERE / "gen_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in rows]))
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "gen_costs.json", *ENGINE.stage_files("gen")])
    print("Rubrics frozen", len(rows), "logical", sum(r["rubric"] is not None for r in rows), "validated", flush=True)


def prepare_scores():
    lib.verify("generation")
    spec = registration()
    lanes = {name: read_lane(name) for name in LANES}
    by_task = {r["task"]: (name, r) for name, block in lanes.items() for r in block[1]["rows"]}
    require(len(by_task) == sum(len(v[1]["rows"]) for v in lanes.values()) == 8, "Query coverage changed")
    views = {}
    for task in spec["tasks"]:
        case = task["task"]
        name, row = by_task[case]
        require(name == task["query_lane"], "Query lane changed")
        current = packet(lanes[name], row, task, "Q1", task["query"])
        views[case] = {"instruction": lib.wk.JUDGE + " " + JUDGE_EXTRA, "input": task_spec(current["objective"]),
                       "queries": [{**current["view"], "id": "current"}]}, current["normalized_prompt_sha256"]
    index = []
    for row in read(HERE / "rubrics.json"):
        request, prompt_sha = views[row["task"]]
        require(row["prompt_sha256"] == prompt_sha, "Evaluation role saw a different task")
        score_id = lib.makejob("score", {**request, "rubric": row["rubric"]}, []) if row["rubric"] else None
        index.append({**{k: row[k] for k in ("task", "arm", "gen_id", "generation_missing")}, "score_id": score_id,
                      "common_query_sha256": lib.key(request)})
    lib.save(HERE / "score_index.json", index)
    lib.lock("evaluation_inputs", [HERE / "generation.lock.json", HERE / "score_index.json", *(p[0] for p in lanes.values()), *lib.prepped("score")])
    print("Frozen", len(index), "scoring positions /", len(ENGINE.documents("score")), "unique requests", flush=True)


def score():
    lib.verify("evaluation_inputs")
    ENGINE.call_all("score", 8)
    scores, index = [], read(HERE / "score_index.json")
    for row in index:
        result, failure = ENGINE.outcome("score", row["score_id"])
        data = result["judgments"] if result else [{"endpoint": key, "state": None, "evidence": [], "reason": None} for key in ENDPOINTS]
        scores.extend({**row, **j, "missing": row["generation_missing"] or failure} for j in data)
    require(len(scores) == len({(r["task"], r["arm"], r["endpoint"]) for r in scores}) == 64, "A planned scoring position went missing")
    lib.save(HERE / "predictions.json", scores)
    lib.save(HERE / "score_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in index]))
    lib.lock("predictions", [HERE / "evaluation_inputs.lock.json", HERE / "predictions.json", HERE / "score_costs.json", *ENGINE.stage_files("score")])
    print("Predictions sealed", len(scores), "logical endpoint positions", flush=True)


def main(stage):
    activate()
    jobs = [("design", prepare_generation)]
    if stage in ("generate", "all"):
        jobs.append(("generation", generate))
    if stage == "all":
        jobs.extend([("evaluation_inputs", prepare_scores), ("predictions", score)])
    for name, job in jobs:
        if (HERE / f"{name}.lock.json").exists():
            lib.verify(name)
        else:
            job()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "generate", "all"))
    main(parser.parse_args().stage)
