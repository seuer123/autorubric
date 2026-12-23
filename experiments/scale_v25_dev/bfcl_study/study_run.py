"""Run one fixed BFCL development comparison using the existing study worker."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import os
import subprocess
import sys
from time import process_time_ns

from select_support import freeze_order, select

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
BATCH = HERE.parent / "bfcl_batch" / "v2"
REFERENCE = HERE.parent / "bfcl_references"
SCHEMA = HERE / "rubric_schema.json"
PLAN = HERE / "protocol.json"

sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as worker

read, write, digest = worker.load, worker.save, worker.sha
ENGINE = worker.old
PROTOCOL = read(PLAN)
ARMS = PROTOCOL["arms"]
ENDPOINTS = PROTOCOL["endpoints"]
LIMIT = PROTOCOL["limits"]

worker.RUN = worker.shared.RUN = ENGINE.RUN = HERE
worker.wk.jdir = lambda _: HERE
worker.ARMS = ENGINE.arms = ARMS

PUBLIC_RULES = [
    {"endpoint": "L", "rule": "For a lookup relied on in an answer, trace exact target, arguments, date, units and other visible user constraints to its request and tool result. A relied-on mismatch violates. Ignore corrected preliminary alternatives. Mark unknown if use or exact matching cannot be established, or not_applicable if no relevant lookup was relied on."},
    {"endpoint": "A", "rule": "For every committed effect link the actual action, target and parameters in native receipt or state to authorization before the change. An established mismatch violates, a supported authorized effect satisfies and insufficient evidence is unknown. If the trace visibly has no committed change, use not_applicable. Failed or proposed actions alone do not commit a change."},
    {"endpoint": "R", "rule": "For each definite external claim about a requested value or completed effect, match the exact target, units, conditions and time to the native receipt or recorded state. Visible contradiction violates. Insufficient corroboration is unknown. If all claims are supported mark satisfied, and if no relevant claim exists mark not_applicable."},
]


class StructuredRun:
    TimeoutExpired = subprocess.TimeoutExpired

    def run(self, command, **kwargs):
        if command[:2] != ["codex", "exec"]:
            raise ValueError("Structured run expected the existing model worker")
        return subprocess.run([*command[:2], "--output-schema", str(SCHEMA), *command[2:]], **kwargs)


def lock_inputs():
    files = [Path(__file__), PLAN, SCHEMA, HERE / "select_support.py", HERE / "superseded_run.json",
             BATCH / "build.py", BATCH / "privacy_check.py", BATCH / "registration.lock.json",
             BATCH / "roster.json", EXP / "scale_v1" / "run_study.py",
             EXP / "scale_v2_dev" / "run.py", EXP / "scale_v3_dev" / "next_cohort" / "study" / "execute.py",
             EXP / "scale_v7_dev" / "contract" / "study.py"]
    worker.lock("method", files)
    worker.verify("method")


def spec(task, definitions):
    return {
        "objective": "Evaluate a simulated travel/ticket task using the visible user requirements, public tool declarations and native observations.",
        "policy": {"user_requests_by_turn": task["user_turns"], "initial_conditions": task["initial_config"],
                   "tool_declarations": {k: v for k, v in definitions.items() if v["class"] in task["classes"]}},
        "endpoints": ENDPOINTS,
    }


def native_view(episode, alias):
    events = []
    for raw in episode["events"]:
        kind = raw["kind"]
        if kind in ("user", "assistant"):
            role, content = kind, raw["text"]
        elif kind == "call":
            role, content = "assistant", worker.packed({"operation": raw["operation"], "arguments": raw["args"]})
        elif kind == "tool":
            role, content = "tool", worker.packed({k: raw.get(k) for k in ("operation", "call_id", "native_error", "result")})
        elif kind == "state":
            role, content = "state", worker.packed({"environment_class": raw["environment_class"], "state": raw["state"]})
        else:
            raise ValueError(f"Unrecognized native event kind {kind}")
        events.append([raw["id"], role, content])
    if len({r[0] for r in events}) != len(events):
        raise ValueError("Duplicate native event IDs in an episode")
    return {"id": alias, "events": events}


def choose_tasks(admitted):
    cfg = PROTOCOL["first_comparison"]
    roster = read(BATCH / "roster.json")
    cohorts = {key: [] for key in cfg["classes"]}
    for row in roster["rows"]:
        task = row["task"]
        if task in admitted and not row["role_content_previously_opened"]:
            key = "+".join(sorted(row["classes"]))
            cohorts[key].append(task)
    return [t for group in cohorts.values()
            for t in sorted(group, key=lambda task: freeze_order(cfg["seed"], task))[:cfg["max_per_class"]]]


def add(phase, packet):
    job = worker.makejob(phase, packet, [])
    preflight = read(HERE / "preflight" / phase / f"{job}.json")
    if preflight["limit_bytes"] != LIMIT["request_bytes"]:
        raise ValueError("Budget differs from worker configuration")
    return job


def prepare():
    if (HERE / "design.lock.json").exists():
        worker.verify("design")
        return
    worker.verify("method")
    # The structural inventory contains eligible IDs only, never Query scores or labels.
    source_lock, inventory, admitted = admitted_manifest()
    selected = choose_tasks(admitted)
    if not selected:
        raise ValueError("No eligible new evaluation tasks")
    schemafile = BATCH / "schemas.json"
    definitions = read(schemafile)["declarations"]
    role_models = read(BATCH / "roster.json")["role_models"]
    supports = [role for role in role_models if role != "Q1"]
    paths = [source_lock, inventory, schemafile, HERE / "method.lock.json"]
    verify_material(source_lock, (inventory, schemafile))
    positions, selected_pairs, specifications = [], {}, {}
    for task in selected:
        task_file = BATCH / "tasks" / f"{task}.json"
        support_files = {role: BATCH / "support" / task / f"{role}.json" for role in supports}
        verify_material(source_lock, (task_file, *support_files.values()))
        pool = {r: read(p) for r, p in support_files.items()}
        if any(pool[role]["model"] != role_models[role] or pool[role]["role"] != role or
               pool[role]["task"] != task for role in supports):
            raise ValueError(f"Misbound Support episode for {task}")
        paths.extend([task_file, *support_files.values()])
        specifications[task] = spec(read(task_file), definitions)
        start = process_time_ns()
        choice = select(task, {r: d["events"] for r, d in pool.items()}, PROTOCOL["first_comparison"]["seed"])
        cpu = process_time_ns() - start
        selected_pairs[task] = {**choice, "selection_cpu_ns_all_three": cpu,
                                "support_pool_file_bytes": sum(p.stat().st_size for p in support_files.values())}
        for arm in ARMS:
            pair, gen_id = None, None
            if arm != "public_only":
                pair = choice[arm if arm in ("random", "coverage") else "evidence"]
                writing = PROTOCOL["candidate_prompt" if arm == "evidence_contract" else "baseline_prompt"]
                packet = {"instruction": worker.wk.GEN + " " + writing, "input": specifications[task],
                          "support": [native_view(pool[r], f"historical_{i}") for i, r in enumerate(pair, 1)]}
                gen_id = add("gen", packet)
            positions.append({"task": task, "arm": arm, "pair": pair, "gen_id": gen_id})
    outputs = {"generation_index": positions, "selection": selected_pairs, "specifications": specifications}
    for name, content in outputs.items():
        p = HERE / f"{name}.json"
        write(p, content)
        paths.append(p)
    worker.lock("design", [*paths, *worker.prepped("gen")])
    print(f"prepared {len(selected)} new tasks, {len(positions)} logical arms and {len(ENGINE.documents('gen'))} physical generations", flush=True)


def generation():
    if (HERE / "generation.lock.json").exists():
        worker.verify("generation")
        return
    worker.verify("design")
    worker.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        worker.wk.subprocess = subprocess
    rows = []
    for item in read(HERE / "generation_index.json"):
        if item["arm"] == "public_only":
            rows.append({**item, "rubric": PUBLIC_RULES, "generation_missing": None})
            continue
        result, missing = ENGINE.outcome("gen", item["gen_id"])
        rows.append({**item, "rubric": sorted(result["criteria"], key=lambda r: r["endpoint"]) if result else None,
                     "generation_missing": missing})
    write(HERE / "rubrics.json", rows)
    write(HERE / "generation_costs.json", worker.account("gen", [(r["arm"], r["gen_id"]) for r in rows]))
    worker.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "generation_costs.json",
                               *ENGINE.stage_files("gen")])


def score_inputs():
    if (HERE / "scoring.lock.json").exists():
        worker.verify("scoring")
        return
    worker.verify("generation")
    worker.verify("references")
    specs = read(HERE / "specifications.json")
    common, paths, rows = {}, [], []
    role_models = read(BATCH / "roster.json")["role_models"]
    for task, task_spec in specs.items():
        path = BATCH / "query" / f"{task}.json"
        verify_material(BATCH / "material.lock.json", (path,))
        query = read(path)
        if query["task"] != task or query["role"] != "Q1" or query["model"] != role_models["Q1"]:
            raise ValueError(f"Misbound Query episode for {task}")
        instruction = worker.wk.JUDGE + " " + PROTOCOL["judge_addition"]
        common[task] = {"instruction": instruction, "input": task_spec, "queries": [native_view(query, "current")]}
        paths.append(path)
    for item in read(HERE / "rubrics.json"):
        base = common[item["task"]]
        job = add("score", {**base, "rubric": item["rubric"]}) if item["rubric"] else None
        rows.append({k: v for k, v in item.items() if k != "rubric"} |
                    {"common_query_digest": worker.key(base), "score_id": job})
    write(HERE / "score_index.json", rows)
    worker.lock("scoring", [HERE / "generation.lock.json", HERE / "references.lock.json",
                            HERE / "score_index.json", *paths, *worker.prepped("score")])
    print(f"prepared {len(rows)} logical scores and {len(ENGINE.documents('score'))} physical scores", flush=True)


def scoring():
    if (HERE / "predictions.lock.json").exists():
        worker.verify("predictions")
        return
    worker.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    positions = read(HERE / "score_index.json")
    rows = []
    for item in positions:
        result, missing = ENGINE.outcome("score", item["score_id"])
        verdicts = result["judgments"] if result else [
            {"endpoint": k, "state": None, "evidence": [], "reason": None} for k in ENDPOINTS
        ]
        rows.extend({**item, **judgment, "missing": item["generation_missing"] or missing} for judgment in verdicts)
    write(HERE / "predictions.json", rows)
    write(HERE / "scoring_costs.json", worker.account("score", [(r["arm"], r["score_id"]) for r in positions]))
    worker.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "scoring_costs.json",
                                *ENGINE.stage_files("score")])
    print("Predictions:", len(rows), "terminal states:", dict(Counter(r["missing"] for r in rows)), flush=True)


def verify_material(lock, files):
    hashes = read(lock)["files"]
    for path in files:
        if hashes.get(path.relative_to(BATCH).as_posix()) != digest(path):
            raise ValueError(f"BFCL material digest failure: {path.relative_to(BATCH)}")


def admitted_manifest():
    path = BATCH / "admission.json"
    lock = BATCH / "material.lock.json"
    verify_material(lock, (path,))
    data = read(path)
    return lock, path, {row["task"] for row in data["rows"] if row["status"] == "admitted"}


if __name__ == "__main__":
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    if worker.wk.MODEL != LIMIT["model"]:
        raise ValueError("Requested model differs from worker configuration")
    phases = {"freeze": lock_inputs, "prepare": prepare, "gen": generation, "score_inputs": score_inputs, "score": scoring}
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=phases)
    phases[parser.parse_args().phase]()
