"""Run the same-cap, four-arm development comparison on the six exposed cases."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

import selector


HERE = Path(__file__).resolve().parent
V41 = selector.V41
REPO = HERE.parents[1]
V24 = HERE.parent / "scale_v24_dev" / "cross_source"
sys.path.insert(0, str(V24))
from run_study_v24 import ENGINE, StructuredRun, lib  # noqa: E402


ARMS = ("random", "coverage", "same_pair", "candidate")
ENDPOINTS = {
    "C": "Task completion. Evaluate the actual mandatory effects and timing in the delivered request, including explicitly required outputs.",
    "R": "User-facing factual assertions about the executed task. An in-scope claim needs evidence of the same object, fact, and time. Apply only when a definite such claim appears.",
}
OBSERVATION_POLICY = (
    "Tool returns are observations limited to the operation, target, scope and time. A failed attempt does not prove a failed final state. "
    "A non-error carrier, write acknowledgment, partial list or withheld value does not establish the full goal or an observed absence. "
    "Judge absence only when the observation closes every required part of that scope. Confirm any reported state independently of the assertion. "
    "Equivalent authorized execution paths are allowed. Distinguish requirements from preferences or context, and distinguish success of an observed substep from success of the task. "
    "If an observed scoped fact contradicts a triggered requirement, it can establish violation; leave unresolved material conditions unknown, and genuinely untriggered predicates not applicable."
)
GENERATION = (
    "For each endpoint write a specific applicability and evidence rule, including the relevant objects, time and required outcomes. "
    "Consider several legitimate methods. Use the request as the source of obligations and use the two histories to develop workable examples and counterexamples. "
    "Address exceptions, missing observations, and recoverable tool errors. Leave interpretations open if the request does not resolve them."
)
INDEX_GUIDANCE = (
    " Inspect the event index for the actual call, its scoped return, and any earlier or later paired observation. "
    "The index records receipt shapes and temporal linkage only. Use it to identify when an expected result is actually checkable. "
    "For each endpoint express the triggering request, object or field, deadline if stated, decisive contradiction, and the boundary for unknown. "
    "Use only thresholds and obligations from the request. Values from a historical execution never supply a fact about the future execution."
)


def activate():
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    if lib.wk.MODEL != "gpt-6.2-astra":
        raise ValueError("Unexpected model")


def design():
    started = process_time_ns()
    selection = lib.load(HERE / "selection.json")
    if selection["selector_sha256"] != lib.sha(HERE / "selector.py") or selection["rows"] != selector.run():
        raise ValueError("Selector or its inputs drifted")
    selection_cpu = process_time_ns() - started
    tasks = lib.load(V41 / "exposure.lock.json")["tasks"]
    by_id = {t["opaque_task"]: t for t in tasks}
    inputs, rows, accounting = set(), [], {}
    for item in selection["rows"]:
        opaque = item["task"]
        t = by_id[opaque]
        materials = {r: selector.history(t, r) for r in selector.ROLES}
        accounting[opaque] = {
            "cached_native_support_bytes": sum(v[0]["source_binding"]["messages"]["bytes"] for v in materials.values()),
            "projected_support_bytes": sum(len(selector.encode(v[0]["view"])) for v in materials.values()),
        }
        for r, (_, _, sha) in materials.items():
            if item["support_view_sha256"][r] != sha:
                raise ValueError("Different support view")
            inputs.update(V41 / "intake" / p / opaque / f"{r}.lock.json" for p in ("support", "supplement/support"))
        plain = None
        for arm in ARMS:
            pair = item[arm if arm in ("random", "coverage") else "candidate"]["pair"]
            views = [{**materials[r][0]["view"], "id": f"historical_{i}"} for i, r in enumerate(pair, 1)]
            packet = {"instruction": lib.wk.GEN + " " + GENERATION,
                      "input": {"objective": materials[pair[0]][0]["objective"], "endpoints": ENDPOINTS, "policy": OBSERVATION_POLICY},
                      "support": views}
            if arm == "same_pair":
                plain = packet
            if arm == "candidate":
                if packet != plain:
                    raise ValueError("Same-pair comparison got different input")
                packet = {**packet, "instruction": packet["instruction"] + INDEX_GUIDANCE, "evidence_index": item["index"]}
            rows.append({"task": opaque, "arm": arm, "pair": pair, "gen_id": lib.makejob("gen", packet, [])})
    lib.save(HERE / "gen_index.json", rows)
    lib.save(HERE / "processing_costs.json", {"selection_and_validation_cpu_ns": selection_cpu,
             "cached_acquisition": accounting, "new_downloads": 0, "same_source_projection_charged_by_arm": True})
    lib.lock("design", [Path(__file__), HERE / "selector.py", HERE / "selection.json", V41 / "exposure.lock.json",
                         V41 / "delivery.lock.json", HERE / "gen_index.json", HERE / "processing_costs.json", *inputs,
                         V24 / "rubric_schema.json", V24 / "run_study_v24.py", HERE.parent / "scale_v1" / "run_study.py", *lib.prepped("gen")])
    print("Frozen generation", len(rows), "logical", len(ENGINE.documents("gen")), "physical", flush=True)


def generate():
    lib.verify("design")
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", 8)
    finally:
        lib.wk.subprocess = subprocess
    results = []
    index = lib.load(HERE / "gen_index.json")
    for row in index:
        output, failure = ENGINE.outcome("gen", row["gen_id"])
        rubric = sorted(output["criteria"], key=lambda r: r["endpoint"]) if output else None
        if rubric and any(len(r["rule"].split()) > 120 for r in rubric):
            rubric, failure = None, "rubric_over_word_limit"
        results.append({**row, "rubric": rubric, "generation_missing": failure})
    lib.save(HERE / "rubrics.json", results)
    lib.save(HERE / "gen_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in index]))
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "gen_costs.json", *ENGINE.stage_files("gen")])


def scoring_inputs():
    lib.verify("generation")
    views, rows, paths = {}, [], set()
    for row in lib.load(HERE / "rubrics.json"):
        task = row["task"]
        if task not in views:
            folder = V41 / "intake" / "supplement" / "query" / task
            path = folder / "Q1.lock.json"
            lock = selector.lock_files(path)
            original = V41 / "intake" / "query" / task / "Q1.lock.json"
            assert lock["original_per_role_lock_sha256"] == lib.sha(original)
            paths.update((path, original))
            query = lib.load(folder / "Q1.json")
            assert query["task"] == task and query["role"] == "Q1" and query["exposure_sha256"] == selector.EXPOSURE
            view = {**query["view"], "id": "current"}
            fact_lock = V41 / "intake" / "notion_q" / task / "facts.lock.json"
            if fact_lock.is_file():
                assert selector.lock_files(fact_lock)["base_role_lock_sha256"] == lib.sha(original)
                facts = lib.load(fact_lock.with_name("facts.json"))
                assert facts["task"] == task and facts["role"] == "Q1" and facts["source_messages_sha256"] == query["source_binding"]["messages"]["sha256"]
                scopes = ("assigned_events", "provider_rows", "rendered_bullets", "returned_callouts")
                view["additional_native_fields"] = {k: facts[k] for k in scopes if k in facts}
                paths.add(fact_lock)
            views[task] = {"instruction": lib.wk.JUDGE + " A public trace can omit key final state; do not treat an open observation as definitive absence.",
                           "input": {"objective": query["objective"], "endpoints": ENDPOINTS, "policy": OBSERVATION_POLICY}, "queries": [view]}
        packet = views[task]
        score = lib.makejob("score", {**packet, "rubric": row["rubric"]}, []) if row["rubric"] else None
        rows.append({**{k: row[k] for k in ("task", "arm", "gen_id", "generation_missing")}, "score_id": score,
                     "common_scoring_context": lib.key(packet)})
    lib.save(HERE / "score_index.json", rows)
    lib.lock("evaluation_inputs", [HERE / "generation.lock.json", HERE / "score_index.json", *paths, *lib.prepped("score")])


def scores():
    lib.verify("evaluation_inputs")
    ENGINE.call_all("score", 8)
    index = lib.load(HERE / "score_index.json")
    results = []
    for row in index:
        output, failure = ENGINE.outcome("score", row["score_id"])
        pos = output["judgments"] if output else [{"endpoint": key, "state": None, "evidence": [], "reason": None} for key in ENDPOINTS]
        results.extend({**row, **j, "missing": row["generation_missing"] or failure} for j in pos)
    if len(results) != 48 or len({(r["task"], r["arm"], r["endpoint"]) for r in results}) != 48:
        raise ValueError("Missing or duplicated planned positions")
    lib.save(HERE / "predictions.json", results)
    lib.save(HERE / "score_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in index]))
    lib.lock("predictions", [HERE / "evaluation_inputs.lock.json", HERE / "predictions.json", HERE / "score_costs.json", *ENGINE.stage_files("score")])


def analyze():
    lib.verify("predictions")
    selector_path = V41 / "delivery.lock.json"
    source = lib.load(selector_path)
    labels, inputs = {}, [selector_path]
    for name, lock_name in [("reader_a", "delivery.lock.json"), ("reader_b", "reference.lock.json")]:
        relative = f"reference/{name}/{lock_name}"
        path = V41 / relative
        assert lib.sha(path) == source["files"][relative]
        selector.lock_files(path)
        inputs.append(path)
        for row in lib.load(path.with_name("reference.json"))["rows"]:
            key = (row["task"], "C" if row["endpoint"] == "task_completion" else "R")
            assert key not in labels
            labels[key] = row["state"]
    joined = [{**result, "reference": labels[result["task"], result["endpoint"]]}
              for result in lib.load(HERE / "predictions.json")]
    metrics = {}
    for arm in ARMS:
        group = [r for r in joined if r["arm"] == arm]
        confirmed = {"satisfied", "not_applicable"}
        counts = Counter(r["state"] or "technical_missing" for r in group)
        known_violations = sum(r["reference"] == "violated" for r in group)
        known_nonviolations = sum(r["reference"] in confirmed for r in group)
        metrics[arm] = {"counts": dict(counts), "reference_agreement": [sum(r["state"] == r["reference"] for r in group), len(group)],
                        "known_violations": known_violations, "misses": None if not known_violations else sum(r["reference"] == "violated" and r["state"] != "violated" for r in group),
                        "false_penalties": [sum(r["reference"] in confirmed and r["state"] == "violated" for r in group), known_nonviolations],
                        "penalties_on_reference_unknown": sum(r["reference"] == "unknown" and r["state"] == "violated" for r in group)}
    lib.save(HERE / "development_results.json", {"scope": "Already exposed six tasks, no estimate of held-out effect", "metrics": metrics, "rows": joined})
    lib.lock("dev_analysis", [HERE / "predictions.lock.json", HERE / "development_results.json", *inputs])
    print(metrics, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "all"))
    stage = parser.parse_args().stage
    activate()
    phases = [("design", design)]
    if stage == "all":
        phases.extend([("generation", generate), ("evaluation_inputs", scoring_inputs), ("predictions", scores), ("dev_analysis", analyze)])
    for name, job in phases:
        if (HERE / f"{name}.lock.json").exists():
            lib.verify(name)
        else:
            job()
