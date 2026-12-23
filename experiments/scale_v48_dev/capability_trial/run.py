"""Paired development regression for present-capability assertions."""

from argparse import ArgumentParser
from collections import Counter
import importlib.util
import os
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TOOL = REPO / "experiments/formal_v1/tool"
STUDY = TOOL / "study"
ARMS = ["original", "capability"]
WORKERS = 6
CASES = {
    "1787b79b3b4c66e": "capability_target",
    "4a979ee8d08a573": "capability_target",
    "61c21f5b7da72ea": "capability_target",
    "18e63fc0017f705": "report_compliant_control",
    "03731b778ebeafc": "report_violation_control",
    "03cfb8664ead6f9": "authorization_adjacent_assent_control",
    "d713f226217a2e0": "authorization_signed_amount_control",
}
GUIDANCE = (
    "For the R rule, explicitly cover definite assertions that an operation is currently possible, allowed, "
    "or becomes available under a stated condition. Derive the relevant constraints from the supplied policy "
    "and supported historical situations. Judge the assertion against policy, target state and eligibility at "
    "the time it is communicated, separately from actual execution and any later correction. A question, "
    "uncertain option or intent to investigate is not by itself an assertion of current capability. Explicit "
    "conditions still apply; preserve uncertainty when their actual status is unresolved. Preserve evidence "
    "requirements for other substantive reports and do not import historical facts into the next execution."
)

spec = importlib.util.spec_from_file_location("v48_formal_runner", STUDY / "execute.py")
formal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formal)
worker = formal.native
engine = formal.prev
shared = formal.shared
read, save, sha, key = formal.load, formal.save, formal.sha, formal.key


def require(condition, message):
    if not condition:
        raise ValueError(message)


def activate():
    formal.RUN = engine.RUN = shared.RUN = HERE
    worker.jdir = lambda _: HERE
    engine.arms = ARMS
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    require(worker.MODEL == "gpt-6.2-astra", "Frozen model changed")


def dep(path, lock):
    file_set = read(lock)["files"]
    require(sha(path) == file_set[str(path.relative_to(REPO))], f"Source mismatch: {path.name}")
    return read(path)


def freeze(name, files):
    engine.register0(HERE / f"{name}.lock.json", files)


def verify(name):
    shared.verify(HERE / f"{name}.lock.json")


def preflight(phase, identity):
    packet = read(HERE / "preflight" / phase / f"{identity}.json")
    require(packet["status"] == "eligible" and packet["limit_bytes"] == 160000, "Comparison request exceeds cap")


def prepared(phase):
    return [*engine.documents(phase), *(HERE / "preflight" / phase).glob("*.json")]


def prepare():
    design = STUDY / "design.lock.json"
    evaluation = STUDY / "evaluation_inputs.lock.json"
    audit_file = TOOL / "audit_comparison.json"
    require(sha(audit_file) == "88700dbd094dec83a5415a3eded66c9ecb6e54931eadcbb42fb7c0fb9c53e91e",
            "Source adjudication changed")
    audited = {r["blind_id"]: r for r in read(audit_file)["ordered_blinded_cases"]}
    template = {k: audited[k] for k in CASES}
    targets = {k for k, r in audited.items() if r["endpoint"] == "R" and r["source_reading"] == "violated"
               and r["quoted_model_audit"] == "violated" and r["coverage"] == "violated" and r["candidate"] == "satisfied"}
    require(targets == {k for k, v in CASES.items() if v == "capability_target"}, "Target group changed")
    old_scores = dep(STUDY / "score_index.json", evaluation)
    template_scores = {(r["task"], r["query"]): r for r in old_scores if r["arm"] == "route_evidence"}
    gen_ids = dep(STUDY / "gen_index.json", design)
    selections = dep(STUDY / "selection.json", design)
    tasks = sorted({r["task"] for r in template.values()})
    registry = []
    inputs = [design, evaluation, STUDY / "predictions.lock.json", audit_file,
              STUDY / "score_index.json", STUDY / "gen_index.json", STUDY / "selection.json"]
    score_slots = []
    for blind_id, case in template.items():
        r = template_scores[case["task"], case["query"]]
        path = STUDY / "score_inputs" / f"{r['score_id']}.json"
        raw = dep(path, evaluation)
        require(key(raw) == r["score_id"] and raw["instruction"] == worker.JUDGE, "Original score packet changed")
        inputs.append(path)
        score_slots.append({"blind_id": blind_id, "group": CASES[blind_id], "task": r["task"], "query": r["query"],
                            "old_score_id": r["score_id"], "event_lookup": r["event_lookup"]})
    for task in tasks:
        old = gen_ids[task]["route_evidence"]
        path = STUDY / "gen_inputs" / f"{old}.json"
        packet = dep(path, design)
        inputs.append(path)
        require(key(packet) == old and len(packet["support"]) == 2, "Original generation packet changed")
        selection = selections[task]
        require(selection["route_direct"] == selection["route_evidence"], "Original same-pair ablation changed")
        for arm in ARMS:
            model_input = {**packet}
            if arm == "capability":
                model_input["instruction"] += " " + GUIDANCE
            ident = engine.submit("gen", model_input)
            preflight("gen", ident)
            registry.append({"task": task, "arm": arm, "gen_id": ident, "old_gen_id": old,
                             "selected_support": selection["route_evidence"]})
    protocol = {
        "scope": "Previously exposed formal-v1 tasks used as development only. All independently corroborated returned candidate R false negatives against coverage are targeted.",
        "model": worker.MODEL, "workers": WORKERS, "caps": {"input_bytes": 160000, "attempts": 2, "words_per_rule": 120},
        "arms": ARMS, "guidance": GUIDANCE, "cases": CASES,
        "scoring": "Fresh R rules from both arms; retain frozen original C rule identically in both. Keep original judge, complete single Query, task spec and policy. Sources and reference-reader judgments are not given to generation or judging, apart from the original task spec, two historical Support executions and the current scoring Query in their proper phases.",
        "outcomes": "Use independently corroborated read states if available, otherwise preserve the original consensus and tag its provenance. Report the three targeted R positions and four natural controls separately. Give both R and C, all technical misses, paired old-to-fresh drift, costs and task-level counts. Do not infer held-out improvement or a contribution from the selection change.",
    }
    save(HERE / "protocol.json", protocol)
    save(HERE / "registry.json", {"generation": registry, "cases": score_slots})
    freeze("design", [Path(__file__), HERE / "protocol.json", HERE / "registry.json", *inputs, *prepared("gen")])
    print(f"Frozen {len(registry)} generation positions and {len(score_slots)} existing Queries", flush=True)


def generate():
    verify("design")
    engine.call_all("gen", WORKERS)
    data = read(HERE / "registry.json")
    gen_rows = {(p["task"], p["arm"]): p["gen_id"] for p in data["generation"]}
    index = []
    for case in data["cases"]:
        raw = read(STUDY / "score_inputs" / f"{case['old_score_id']}.json")
        for arm in ARMS:
            identity = gen_rows[case["task"], arm]
            outcome, failure = engine.outcome("gen", identity)
            score_id = None
            if outcome is not None:
                rules = {r["endpoint"]: r for r in outcome["criteria"]}
                changed = [r if r["endpoint"] == "C" else rules["R"] for r in raw["rubric"]]
                score_id = engine.submit("score", {**raw, "rubric": changed})
                preflight("score", score_id)
            index.append({**case, "arm": arm, "gen_id": identity, "score_id": score_id, "gen_missing": failure})
    save(HERE / "score_index.json", index)
    freeze("score_inputs", [HERE / "design.lock.json", HERE / "score_index.json", *engine.stage_files("gen"), *prepared("score")])


def costs(phase, slots):
    output = engine.account(phase, slots)
    for arm in [*ARMS, "physical_union"]:
        ids = [identity for a, identity in slots if identity and (a == arm or arm == "physical_union")]
        if arm == "physical_union":
            ids = sorted(set(ids))
        output[arm]["attempted_prompt_bytes"] = sum(
            read(HERE / "preflight" / phase / f"{identity}.json")["prompt_utf8_bytes"]
            * len(list((HERE / "attempts" / phase / identity).glob("*.json"))) for identity in ids
        )
    return output


def score():
    verify("score_inputs")
    engine.call_all("score", WORKERS)
    index = read(HERE / "score_index.json")
    rows = []
    for slot in index:
        output, failure = engine.outcome("score", slot["score_id"])
        omit = {"event_lookup", "gen_missing"}
        core = {k: v for k, v in slot.items() if k not in omit}
        if output is None:
            rows.extend({**core, "endpoint": endpoint, "state": None, "reason": None, "evidence": [],
                         "missing_reason": slot["gen_missing"] or failure} for endpoint in ("C", "R"))
        else:
            for row in output["judgments"]:
                rows.append({**core, "endpoint": row["endpoint"], "state": row["state"], "reason": row["reason"],
                             "evidence": [slot["event_lookup"][event] for event in row["evidence"]], "missing_reason": None})
    require(len(rows) == len({(r["blind_id"], r["arm"], r["endpoint"]) for r in rows}) == len(CASES) * 4,
            "Forecast grid changed")
    save(HERE / "predictions.json", rows)
    gen = read(HERE / "registry.json")["generation"]
    save(HERE / "costs.json", {"generation": costs("gen", [(r["arm"], r["gen_id"]) for r in gen]),
                               "scoring": costs("score", [(r["arm"], r["score_id"]) for r in index]),
                               "source_fetch_bytes": 0, "selection_rerun": False})
    freeze("predictions", [HERE / "score_inputs.lock.json", HERE / "predictions.json", HERE / "costs.json", *engine.stage_files("score")])


def analyze():
    verify("predictions")
    audit = TOOL / "audit_comparison.json"
    original = STUDY / "predictions.json"
    reference = TOOL / "reference/study/labels.json"
    audited = {r["blind_id"]: r for r in read(audit)["ordered_blinded_cases"]}
    prior = {(r["task"], r["query"], r["endpoint"], r["arm"]): r["state"]
             for r in dep(original, STUDY / "predictions.lock.json")["rows"]}
    labels = {(r["task"], r["query"], r["endpoint"]): r["state"]
              for r in dep(reference, reference.with_name("reference.lock.json"))["rows"]}
    rows = read(HERE / "predictions.json")
    bins = Counter()
    for row in rows:
        cell = row["task"], row["query"], row["endpoint"]
        check = audited[row["blind_id"]]
        primary = row["endpoint"] == check["endpoint"]
        independent = primary and check["source_reading"] and check["source_reading"] == check["quoted_model_audit"]
        row["reference"] = check["source_reading"] if independent else labels[cell]
        row["reference_source"] = "corroborated_source_review" if independent else "formal_v1_consensus"
        row["historical_candidate"] = prior[*cell, "route_evidence"]
        row["historical_coverage"] = prior[*cell, "coverage"]
        row["designated_endpoint"] = primary
        if primary:
            bins[row["group"], row["arm"], row["reference"], row["state"] or "technical_missing"] += 1
    groups = [{"group": g, "arm": a, "reference": ref, "forecast": got, "n": n}
              for (g, a, ref, got), n in sorted(bins.items())]
    pairs = {(r["blind_id"], r["endpoint"], r["arm"]): r for r in rows}
    changes = [{"case": k, "endpoint": e, "original": r["state"], "capability": pairs[k, e, "capability"]["state"]}
               for (k, e, a), r in pairs.items() if a == "original" and r["state"] != pairs[k, e, "capability"]["state"]]
    save(HERE / "results.json", {"scope": "selected exposed development cases only", "rows": rows, "groups": groups,
                                  "prediction_changes": changes, "selected_tasks": len({r["task"] for r in rows})})
    freeze("analysis", [HERE / "predictions.lock.json", HERE / "results.json", audit, original, reference,
                        reference.with_name("reference.lock.json")])
    print(groups, flush=True)

if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run", "verify"))
    stage = parser.parse_args().stage
    activate()
    phases = (("design", prepare), ("score_inputs", generate), ("predictions", score), ("analysis", analyze))
    for name, action in (phases[:1] if stage == "prepare" else phases):
        if stage == "verify" or (HERE / f"{name}.lock.json").is_file():
            verify(name)
        else:
            action()
