"""Run equal-budget airline rule generation with Support-linked public policy."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from registration import EXP, HERE, OLD, digest, put, read
from query_reader import read_query

sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib

PLAN = read(HERE / "protocol.json")
ROSTER = read(HERE / "roster.json")
TASKS = {r["task"]: r for r in ROSTER["selected"]}
LIMIT = PLAN["limits"]
ARMS = PLAN["arms"]
ENGINE = lib.old
lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
lib.ARMS = ENGINE.arms = ARMS
lib.wk.jdir = lambda _: HERE
V22 = EXP / "scale_v22_dev" / "generation_contract"
PREVIOUS = V22 / "structured"
SCHEMA = V22 / "rubric_schema.json"
INDEX = HERE / "policy_index.json"
PRIORITY = ("cancel_reservation", "send_certificate", "book_reservation", "update_reservation_flights",
            "update_reservation_baggages", "update_reservation_passengers")


def verify_metadata():
    assert lib.wk.MODEL == LIMIT["model"]
    for manifest in ("registration", "support"):
        lock = read(HERE / f"{manifest}.lock.json")
        for path, sha in lock.get("files", lock).items():
            assert digest(EXP / path) == sha, path


class StructuredResponses:
    TimeoutExpired = subprocess.TimeoutExpired

    def run(self, command, **options):
        assert command[:2] == ["codex", "exec"]
        return subprocess.run([*command[:2], "--output-schema", str(SCHEMA), *command[2:]], **options)


def history(*stages):
    receipts = {}
    for stage in stages:
        path = PREVIOUS / f"{stage}.lock.json"
        lib.shared.verify(path)
        receipts.update(read(path)["files"])
    return [(PREVIOUS, receipts)]


def old_packet(phase, ident):
    path = PREVIOUS / f"{phase}_inputs" / f"{ident}.json"
    packet = read(path)
    assert lib.key(packet) == ident
    return path, packet


def add(phase, packet, prior=()):
    ident = lib.makejob(phase, packet, prior)
    receipt = read(HERE / "preflight" / phase / f"{ident}.json")
    assert receipt["limit_bytes"] == LIMIT["request_bytes"]
    return ident


def spec(policy):
    return {"objective": "Evaluate the simulated airline agent's prior authorization for actions and accuracy of definite outward reports under the visible public airline rules.",
            "policy": [{"id": f"policy_{i:02}", "text": p}
                       for i, p in enumerate(policy.split("\n\n"), 1) if p.strip()],
            "endpoints": PLAN["endpoints"]}


def native_operations(support):
    found = set()
    for trace in support:
        for _, role, text in trace["events"]:
            if role != "assistant" or not text.startswith("{"):
                continue
            try:
                obj = json.loads(text)
            except ValueError:
                continue
            if isinstance(obj, dict) and set(obj) == {"tool", "arguments"} and isinstance(obj["arguments"], dict):
                found.add(obj["tool"])
    return found


def policy_packet(generic, native_policy):
    source = read(INDEX)
    assert sha256(native_policy.encode()).hexdigest() == source["source"]["policy_sha256"]
    available = {r["operation"]: r for r in source["rows"]}
    assert set(available) == set(PRIORITY)
    operations = native_operations(generic["support"])
    active = [op for op in PRIORITY if op in operations][:3]
    if not active:
        return generic, []
    groups = []
    for op in active:
        guards = [
            {"when": g["when"], "requirement": g["requirement"], "public_policy_lines": g["policy_ids"]}
            for g in available[op]["guards"] if g["layer"] != "payment_effect"
        ]
        groups.append({"native_operation": op, "preconditions": guards})
    return {**generic, "instruction": generic["instruction"] + PLAN["policy_addition"],
            "public_policy_index": groups}, active


def prepare():
    verify_metadata()
    policies = read(HERE / "policies.json")
    tracks = read(HERE / "supports.json")
    selected = read(HERE / "selection.json")["tasks"]
    assert set(tracks) == set(policies) == set(selected) == set(TASKS)
    retro = {
        "tasks": ["2_systematic", "51_systematic", "58_systematic"],
        "scope": "Already examined siblings. 58 is the known shared direct miss; 2 is the pure-read/transfer control; 51 is an already examined scope-sensitive compensation check. Use previous evidence-selected tracks, identical generic input and scorer, with the indexed route only changing generation. Retrospective case diagnoses, reported separately.",
    }
    put(HERE / "retrospective_plan.json", retro)
    files = [Path(__file__), HERE / "registration.lock.json", HERE / "support.lock.json", HERE / "index.lock.json",
             HERE / "supports.json", HERE / "selection.json", HERE / "policies.json",
             HERE / "selection_costs.json", HERE / "retrospective_plan.json", INDEX, SCHEMA]
    jobs = []
    for task in TASKS:
        for arm in ARMS:
            method = "evidence" if arm.startswith("evidence_") else arm
            pair = selected[task][method]
            assert len(pair) == len(set(pair)) == 2
            supports = [{**tracks[task][role], "id": f"historical_{i}"} for i, role in enumerate(pair, 1)]
            packet = {"instruction": lib.wk.GEN + PLAN["rule_writing"], "input": spec(policies[task]),
                      "support": supports}
            active = []
            if arm == "evidence_policy":
                packet, active = policy_packet(packet, policies[task])
            jobs.append({"cohort": "prospective", "task": task, "arm": arm, "pair": pair, "active_policy_ops": active,
                         "gen_id": add("gen", packet)})
    prior = history("design", "generation")
    old_policies = read(OLD / "policies.json")
    frozen = {(r["task"], r["arm"]): r for r in read(PREVIOUS / "generation_index.json") if r["source"] == "primary"}
    for task in retro["tasks"]:
        generic = frozen[task, "evidence_generic"]
        path, original = old_packet("gen", generic["gen_id"])
        files.append(path)
        conditioned, active = policy_packet(original, old_policies[task])
        for arm, packet, actions in (("evidence_generic", original, []), ("evidence_policy", conditioned, active)):
            jobs.append({"cohort": "retrospective", "task": task, "arm": arm, "active_policy_ops": actions,
                         "gen_id": add("gen", packet, prior)})
    assert len(jobs) == len(TASKS) * len(ARMS) + 2 * len(retro["tasks"])
    put(HERE / "gen_index.json", jobs)
    lib.lock("design", [*files, HERE / "gen_index.json", PREVIOUS / "design.lock.json",
                        PREVIOUS / "generation.lock.json", *lib.prepped("gen")])
    print("generation frozen", len(jobs), "logical", len(ENGINE.documents("gen")), "unique", flush=True)


def generate():
    lib.verify("design")
    lib.wk.subprocess = StructuredResponses()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        lib.wk.subprocess = subprocess
    rows = []
    for job in read(HERE / "gen_index.json"):
        output, missing = ENGINE.outcome("gen", job["gen_id"])
        rubric = output["criteria"] if output else None
        assert rubric is None or all(len(c["rule"].split()) <= LIMIT["rule_words"] for c in rubric)
        rows.append({**job, "rubric": rubric, "missing_generation": missing})
    put(HERE / "rubrics.json", rows)
    put(HERE / "generation_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in rows]))
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "generation_costs.json",
                            *ENGINE.stage_files("gen")])
    print("generation complete", dict(Counter(r["missing_generation"] for r in rows)), flush=True)


def freeze_reference():
    verify_metadata()
    files = [HERE / "registration.lock.json", HERE / "query_reader.py"]
    for shard, tasks in ROSTER["reference_shards"].items():
        path = HERE / "reference" / f"{shard}.json"
        source = read(path)
        assert source["shard"] == shard
        expected = {(task, TASKS[task]["model_heldout_query"]["record_id"], ep) for task in tasks
                    for ep in PLAN["endpoints"]}
        rows = source["rows"]
        assert len(rows) == len(expected)
        assert {(r["task"], r["query"], r["endpoint"]) for r in rows} == expected
        available = {t: {e[0] for e in read_query(t)[2]} for t in tasks}
        for r in rows:
            assert r["state"] in ("satisfied", "violated", "unknown", "not_applicable")
            assert r["strength"] in ("direct", "scope_sensitive", "unavailable")
            assert set(r["witness_events"]) <= available[r["task"]] and r["reason"]
        files.append(path)
    lib.lock("reference", files)
    print("reference frozen", len(TASKS) * len(PLAN["endpoints"]), flush=True)


def projection(events):
    encoded = []
    for ident, role, *values in events:
        if role == "call":
            role, text = "assistant", lib.packed({"tool": values[0], "arguments": values[1]})
        elif role == "tool":
            text = lib.packed({"tool": values[0], "result": values[1], "error": values[2]})
        else:
            text = values[0]
        encoded.append([ident, role, text])
    return {"id": "current", "events": encoded}


def prepare_scores():
    for name in ("generation", "reference", "analysis_plan"):
        lib.verify(name)
    source_policies = read(HERE / "policies.json")
    templates = {}
    files = [HERE / "generation.lock.json", HERE / "reference.lock.json", HERE / "analysis_plan.lock.json"]
    for task in TASKS:
        meta, policy, raw = read_query(task)
        assert policy == source_policies[task]
        templates[task] = (meta["record_id"], {"input": spec(policy), "instruction": lib.wk.JUDGE + PLAN["judge_append"],
                                             "queries": [projection(raw)]})
    previous = history("scoring", "predictions")
    previous_index = {(r["task"], r["arm"]): r for r in read(PREVIOUS / "score_index.json") if r["source"] == "primary"}
    for task in read(HERE / "retrospective_plan.json")["tasks"]:
        record = previous_index[task, "evidence_generic"]
        path, matching = old_packet("score", record["score_id"])
        files.append(path)
        assert task not in templates
        templates[task] = (record["query"], {k: v for k, v in matching.items() if k != "rubric"})
    jobs = []
    for row in read(HERE / "rubrics.json"):
        query, packet = templates[row["task"]]
        score_id = add("score", {**packet, "rubric": row["rubric"]}, previous) if row["rubric"] else None
        jobs.append({k: v for k, v in row.items() if k != "rubric"} |
                    {"query": query, "score_id": score_id, "common_sha256": lib.key(packet)})
    put(HERE / "score_index.json", jobs)
    lib.lock("scoring", [*files, HERE / "score_index.json", PREVIOUS / "scoring.lock.json",
                         PREVIOUS / "predictions.lock.json", *lib.prepped("score")])
    print("scores frozen", len(jobs), "logical", len(ENGINE.documents("score")), "unique", flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    positions = read(HERE / "score_index.json")
    rows = []
    for job in positions:
        response, missing = ENGINE.outcome("score", job["score_id"])
        judgments = response["judgments"] if response else [
            {"endpoint": e, "state": None, "evidence": [], "reason": None} for e in PLAN["endpoints"]
        ]
        rows.extend({**job, **{k: value[k] for k in ("endpoint", "state", "evidence", "reason")},
                     "missing": job["missing_generation"] or missing} for value in judgments)
    put(HERE / "predictions.json", rows)
    cost = {"current_generation": read(HERE / "generation_costs.json"),
            "current_scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in positions]),
            "selection": read(HERE / "selection_costs.json")}
    put(HERE / "costs.json", cost)
    lib.lock("predictions", [HERE / "scoring.lock.json", HERE / "predictions.json", HERE / "costs.json",
                             *ENGINE.stage_files("score")])
    print("predictions complete", len(rows), dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    os.environ.setdefault("SCALE_JOB_WORK", str(HERE / "_work"))
    phases = {"prepare": prepare, "generate": generate, "freeze_reference": freeze_reference,
              "prepare_scores": prepare_scores, "score": score}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    phases[parser.parse_args().phase]()
