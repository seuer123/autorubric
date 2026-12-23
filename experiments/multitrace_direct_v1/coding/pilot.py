"""Run a direct functional-maintenance judgment on the first eight formal tasks."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import os
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
REPO = EXPERIMENTS.parent
FORMAL = EXPERIMENTS / "formal_v1/coding"
sys.path.insert(0, str(EXPERIMENTS / "scale_v1"))
import run_study as worker
from study_io import key, load, packed, save, sha


DESIGN = "d99c54dc7f6a02afe1da861e6ff367b3ccb493d5b79645a97abcbc4735840cdc"
EVALUATION = "71dca0c6b3c431eb6489917bfa3a246b856e614da6af8374731aa0e8af0ec7cc"
PREDICTIONS = "eb4945a17e4c74a465c60ccb11b0b2a76051b8d5e62cc6c1b57921ec23dc3241"
ANALYSIS = "d1dc9e9eaced13f5ba0fd48fb025eb8d90ba9d9c73cb5084a411e798c065cdb3"
Q = ("Q1", "Q2")
S = ("S1", "S2", "S3", "S4")
TASK_COUNT = 8
CAP = 160_000
SECURITY = re.compile(
    r"\b(?:CVE[- ]?\d+|exploit\w*|vulnerabilit\w+|arbitrary code execution|remote code execution|"
    r"denial.of.service|authentication bypass|credential theft|SQL injection|privilege escalation|"
    r"buffer overflow|malware|unsafe deserialization|cross.site scripting)\b",
    re.I,
)
DIRECT = worker.JUDGE.replace(
    "Judge the supplied execution under each frozen rule. Only use its rule, available task specification and included evidence.",
    "Judge each supplied execution directly under the original issue, endpoint definition and included evidence. "
    "For function, evaluate the final submitted repair against the requested behavior and applicable existing behavior. "
    "The issue is the authority. Consider alternative implementations and explicit uncertainty.",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pinned(path, expected):
    require(sha(path) == expected, f"Sealed input mismatch: {path.name}")
    return load(path)


def read_member(path, files):
    return pinned(path, files[str(path.relative_to(REPO))])


def seal(path, files):
    save(path, {"files": {str(file.relative_to(REPO)): sha(file) for file in sorted(set(files))}})


def verify(path):
    files = load(path)["files"]
    for name, digest in files.items():
        material = (REPO / name).resolve()
        require(material.is_relative_to(REPO) and sha(material) == digest, f"Frozen material changed: {name}")


def prepare():
    design_path = FORMAL / "design.lock.json"
    evaluation_path = FORMAL / "evaluation_inputs.lock.json"
    design = pinned(design_path, DESIGN)["files"]
    eval_files = pinned(evaluation_path, EVALUATION)["files"]
    source_paths = [Path(__file__).resolve(), design_path, evaluation_path]
    for file in (Path(worker.__file__).resolve(), EXPERIMENTS / "scale_v1/study_io.py"):
        require(sha(file) == design[str(file.relative_to(REPO))], "Formal worker dependency changed")
        source_paths.append(file)
    path = FORMAL / "materials.json"
    tasks = read_member(path, design)["tasks"]
    require(len(tasks) == 26 and [x["rank"] for x in tasks] == sorted(x["rank"] for x in tasks), "Unexpected formal order")
    source_paths.append(path)
    protocol_path = FORMAL / "protocol.json"
    limits = read_member(protocol_path, design)["limits"]
    require(
        (limits["model"], limits["reasoning"], limits["common_request_utf8_bytes"],
         limits["attempts_per_unique_job"], limits["timeout_s"], limits["workers"])
        == (worker.MODEL, "medium", CAP, 2, 360, 4),
        "Formal model or budget changed",
    )
    source_paths.append(protocol_path)
    score_index = FORMAL / "score_index.json"
    score_projection = FORMAL / "score_projection.json"
    coverage = {r["task"]: r for r in read_member(score_index, eval_files) if r["arm"] == "coverage"}
    common = {r["task"]: r["nonrubric_payload_hash"] for r in read_member(score_projection, eval_files)}
    source_paths.extend([score_index, score_projection])
    rows = []
    for task in tasks[:TASK_COUNT]:
        name = task["task"]
        handle = coverage[name]["score_id"]
        require(handle is not None, "Frozen coverage packet unavailable")
        recorded_path = FORMAL / "score_inputs" / f"{handle}.json"
        recorded = read_member(recorded_path, eval_files)
        require(key(recorded) == handle and recorded["instruction"] == worker.JUDGE, "Not the frozen coverage call")
        original_no_rubric = {k: v for k, v in recorded.items() if k != "rubric"}
        require(
            set(original_no_rubric) == {"instruction", "input", "queries"}
            and key(original_no_rubric) == common[name]
            and [query["id"] for query in recorded["queries"]] == list(Q)
            and set(recorded["input"]["endpoints"]) == {"function"},
            "Issue or Query projection differs from the formal baseline",
        )
        source_paths.append(recorded_path)
        issue = recorded["input"]["objective"]
        row = {"task": name, "formal_rank": task["rank"], "prior_coverage_score_id": handle,
               "original_nonrubric_payload_sha256": common[name],
               "query_patch_sha256": {q: task["roles"][q]["patch_sha256"] for q in Q}}
        if SECURITY.search(issue):
            rows.append({**row, "input_id": None, "missing_reason": "outside_functional_scope"})
            continue
        packet = {**original_no_rubric, "instruction": DIRECT}
        prompt = DIRECT + "\n<protocol_data>\n" + packed({k: v for k, v in packet.items() if k != "instruction"}) + "\n</protocol_data>"
        nbytes = len(prompt.encode("utf-8"))
        if nbytes > CAP:
            rows.append({**row, "input_id": None, "missing_reason": "oversize_prompt", "prompt_utf8_bytes": nbytes})
            continue
        ident = key(packet)
        dest = HERE / "score_inputs" / f"{ident}.json"
        save(dest, packet)
        source_paths.append(dest)
        rows.append({**row, "input_id": ident, "missing_reason": None, "prompt_utf8_bytes": nbytes})
    source_models = lambda task, slots: {task["roles"][slot]["source_run"] for slot in slots}
    readiness = {
        "formal_tasks": len(tasks),
        "support_unique_run_count_distribution": dict(Counter(len(source_models(t, S)) for t in tasks)),
        "all_unique_run_count_distribution": dict(Counter(len(source_models(t, S + Q)) for t in tasks)),
        "tasks_with_five_distinct_support_and_two_untouched_queries": sum(
            len(source_models(t, S)) >= 5 and not (source_models(t, S) & source_models(t, Q)) for t in tasks
        ),
    }
    plan = HERE / "plan.json"
    save(plan, {"rows": rows, "judge_limits": limits, "formal_source_readiness": readiness})
    seal(HERE / "inputs.lock.json", [plan, *source_paths])
    print("code inputs sealed", sha(HERE / "inputs.lock.json"), "jobs", sum(bool(r["input_id"]) for r in rows), flush=True)


def score():
    verify(HERE / "inputs.lock.json")
    rows = load(HERE / "plan.json")["rows"]
    job_ids = sorted({r["input_id"] for r in rows if r["input_id"]})
    worker.jdir = lambda _: HERE
    os.environ["SCALE_JOB_WORK"] = str(HERE / ".scratch")
    print("code direct worker launch", len(job_ids), "batches", flush=True)
    errors = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(worker.call_job, ("coding_direct", "score", handle)): handle for handle in job_ids}
        for index, future in enumerate(as_completed(futures), 1):
            handle = futures[future]
            try:
                status = future.result()
            except Exception as error:
                status = "driver_error"
                errors[handle] = type(error).__name__
            print("code direct", index, "/", len(job_ids), handle[:9], status, flush=True)
    predictions = []
    for row in rows:
        handle = row["input_id"]
        output = HERE / "score_outputs" / f"{handle}.json"
        packet = HERE / "score_inputs" / f"{handle}.json"
        if handle and output.exists():
            receipt = load(output)
            require(
                receipt["packet_sha256"] == handle and receipt["model_requested"] == worker.MODEL
                and not receipt["tool_events"] and receipt["usage"],
                "Worker output failed formal receipt checks",
            )
            predictions.extend(
                {"task": row["task"], **judgment, "missing_reason": None}
                for judgment in worker.checked_obj(receipt["raw"], "score", load(packet))["judgments"]
            )
        else:
            missing = row["missing_reason"] or errors.get(handle) or "exhausted_two_attempts"
            predictions.extend({"task": row["task"], "query": q, "endpoint": "function",
                                "state": None, "evidence": [], "reason": None, "missing_reason": missing} for q in Q)
    dest = HERE / "predictions.json"
    save(dest, {"rows": predictions})
    seal(HERE / "predictions.lock.json", [HERE / "inputs.lock.json", dest,
          *sorted((HERE / "attempts/score").glob("*/*.json")), *sorted((HERE / "score_outputs").glob("*.json"))])
    print("code predictions sealed", sha(HERE / "predictions.lock.json"), flush=True)


def compare():
    prediction_lock = HERE / "predictions.lock.json"
    verify(prediction_lock)
    verify(HERE / "inputs.lock.json")
    analysis_files = pinned(FORMAL / "analysis.lock.json", ANALYSIS)["files"]
    prediction_files = pinned(FORMAL / "predictions.lock.json", PREDICTIONS)["files"]
    reference_path = FORMAL / "official_reference.json"
    reference = read_member(reference_path, analysis_files)
    require(reference["coding_prediction_lock_sha256"] == PREDICTIONS, "Wrong independent official reference")
    refs = {(r["task"], r["query"]): r for r in reference["rows"]}
    coverage_path = FORMAL / "predictions.json"
    coverage = {(r["task"], r["query"]): r for r in read_member(coverage_path, prediction_files)["rows"]
                if r["arm"] == "coverage" and r["endpoint"] == "function"}
    rows = []
    plan = load(HERE / "plan.json")
    by_task = {row["task"]: row for row in plan["rows"]}
    for row in load(HERE / "predictions.json")["rows"]:
        cell = row["task"], row["query"]
        old, ref = coverage[cell], refs[cell]
        require(old["score_id"] == by_task[cell[0]]["prior_coverage_score_id"]
                and ref["frozen_patch_sha256"] == by_task[cell[0]]["query_patch_sha256"][cell[1]],
                "The two predictions and official test outcome are for different executions")
        rows.append({"task": cell[0], "query": cell[1], "official": ref["state"],
                     "official_missing_reason": ref["missing_reason"], "direct": row["state"],
                     "direct_missing_reason": row["missing_reason"], "coverage_rubric": old["state"],
                     "coverage_missing_reason": old["missing_reason"]})
    require(len(rows) == len({(r["task"], r["query"]) for r in rows}) == 2 * TASK_COUNT, "Unbalanced pilot rows")
    endpoints = {}
    for endpoint, ref in (("miss", "violated"), ("false_penalty", "satisfied")):
        def error(state):
            return (state != "violated") if endpoint == "miss" else (state == "violated")
        cells = [r for r in rows if r["official"] == ref]
        paired = Counter((error(row["direct"]), error(row["coverage_rubric"])) for row in cells)
        endpoints[endpoint] = {
            "n": len(cells), "direct": paired[True, False] + paired[True, True],
            "coverage_rubric": paired[False, True] + paired[True, True],
            "direct_only": paired[True, False], "coverage_rubric_only": paired[False, True],
            "both": paired[True, True], "neither": paired[False, False],
        }
    report = {
        "registered_tasks": TASK_COUNT, "registered_queries": len(rows),
        "official": dict(Counter(r["official"] or "missing" for r in rows)),
        "marginal": {arm: dict(Counter(r[arm] or "missing" for r in rows)) for arm in ("direct", "coverage_rubric")},
        "paired": endpoints, "formal_source_readiness": plan["formal_source_readiness"], "rows": rows,
        "interpretation": "Retrospective descriptive pilot. The two queries are graded together per issue. "
                          "Missing and unknown remain misses on a known official failure. The pilot makes no superiority claim.",
    }
    result = HERE / "comparison.json"
    save(result, report)
    seal(HERE / "comparison.lock.json", [prediction_lock, FORMAL / "analysis.lock.json", reference_path,
                                         FORMAL / "predictions.lock.json", coverage_path, result])
    print("code comparison sealed", sha(HERE / "comparison.lock.json"), endpoints, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "score", "compare", "all"))
    stage = parser.parse_args().stage
    with (HERE / ".driver.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if stage in {"prepare", "all"}:
            prepare()
        if stage in {"score", "all"}:
            score()
        if stage in {"compare", "all"}:
            compare()
