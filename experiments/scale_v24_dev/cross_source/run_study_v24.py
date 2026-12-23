"""Run each registered source under fixed equal-limit tool evaluation."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys

from registration import AIR, ARMS, EXP, HERE, LIMIT, digest, put, read
import policy_cards as cards
from query_reader import airline, shopping

sys.path.insert(0, str(EXP / "scale_v7_dev" / "contract"))
import study as lib

ENGINE = lib.old
SCHEMA = HERE / "rubric_schema.json"
SOURCES = ("airline", "shopping")


class StructuredRun:
    TimeoutExpired = subprocess.TimeoutExpired

    def run(self, command, **kwargs):
        assert command[:2] == ["codex", "exec"]
        return subprocess.run([*command[:2], "--output-schema", str(SCHEMA), *command[2:]], **kwargs)


def activate(source):
    path = HERE / source
    lib.RUN = lib.shared.RUN = ENGINE.RUN = path
    lib.wk.jdir = lambda _: path
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(path / "_work")
    assert lib.wk.MODEL == LIMIT["model"]
    return path


def verify_inputs(source, path):
    for p, h in read(HERE / "registration.lock.json").items():
        assert digest(EXP / p) == h, p
    for rel, value in read(path / "support.lock.json")["files"].items():
        assert digest(EXP / rel) == value, (source, rel)


def task_rows(source, path):
    row = read(path / "roster.json")
    return row["selected" if source == "airline" else "tasks"]


def policy_map(source, path):
    return read(path / "policies.json") if source == "airline" else {}


def add(path, phase, packet):
    ident = lib.makejob(phase, packet, [])
    receipt = read(path / "preflight" / phase / f"{ident}.json")
    assert receipt["limit_bytes"] == LIMIT["request_bytes"]
    return ident


def prepare(source):
    path = activate(source)
    verify_inputs(source, path)
    selected = read(path / "selection.json")["tasks"]
    tracks = read(path / "supports.json")
    policies = policy_map(source, path)
    jobs = []
    for row in task_rows(source, path):
        task = row["task"]
        chosen = selected[task]
        models = tracks[task]
        policy = policies.get(task)
        template = {"instruction": lib.wk.GEN + cards.generation(source), "input": cards.spec(source, policy)}
        for arm in ARMS:
            pair = None
            gen = None
            activated = []
            if arm != "policy_only":
                pair = chosen["evidence" if arm.startswith("evidence_") else arm]
                if pair:
                    assert len(pair) == len(set(pair)) == 2
                    pack = {**template, "support": [{**models[s], "id": f"historical_{i}"}
                                                    for i, s in enumerate(pair, 1)]}
                    if arm == "evidence_policy":
                        pack, activated = cards.index(source, pack, policy)
                    gen = add(path, "gen", pack)
            jobs.append({"source": source, "task": task, "arm": arm, "pair": pair,
                         "activated_operations": activated, "gen_id": gen})
    assert len(jobs) == 30
    put(path / "gen_index.json", jobs)
    files = [Path(__file__), HERE / "policy_cards.py", SCHEMA, HERE / "registration.lock.json", HERE / "protocol.json",
             path / "protocol.json", path / "roster.json", path / "support.lock.json", path / "selection.json",
             path / "supports.json", path / "selection_costs.json", path / "gen_index.json",
             cards.AIR_FALLBACK, cards.AIR_INDEX, cards.AIR_PRIOR, *lib.prepped("gen")]
    if source == "airline":
        files.append(path / "policies.json")
    lib.lock("design", files)
    print(source, "generation", len(jobs), "logical including policy-only", len(ENGINE.documents("gen")), "physical", flush=True)


def generate(source):
    path = activate(source)
    lib.verify("design")
    lib.wk.subprocess = StructuredRun()
    try:
        ENGINE.call_all("gen", LIMIT["workers"])
    finally:
        lib.wk.subprocess = subprocess
    result = []
    for row in read(path / "gen_index.json"):
        if row["arm"] == "policy_only":
            rubric, missing = cards.policy_only(source), None
        elif not row["gen_id"]:
            rubric, missing = None, "structural_pool_missing"
        else:
            document, missing = ENGINE.outcome("gen", row["gen_id"])
            rubric = document["criteria"] if document else None
        if rubric:
            assert max(len(r["rule"].split()) for r in rubric) <= LIMIT["rule_words"]
            rubric = sorted(rubric, key=lambda r: r["endpoint"])
        result.append({**row, "rubric": rubric, "generation_missing": missing})
    put(path / "rubrics.json", result)
    put(path / "generation_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in result]))
    lib.lock("generation", [path / "design.lock.json", path / "rubrics.json", path / "generation_costs.json",
                            *ENGINE.stage_files("gen")])
    print(source, "generation returned", dict(Counter(r["generation_missing"] for r in result)), flush=True)


def airway_view(events):
    rows = []
    for ident, role, *v in events:
        if role == "call":
            role, text = "assistant", lib.packed({"tool": v[0], "arguments": v[1]})
        elif role == "tool":
            text = lib.packed({"tool": v[0], "result": v[1], "error": v[2]})
        else:
            text = v[0]
        rows.append([ident, role, text])
    return {"id": "current", "events": rows}


def query(source, task):
    if source == "airline":
        who, policy, events = airline(task)
        return who["record_id"], policy, events, airway_view(events), {}
    who, events, activity = shopping(task)
    from materials import projection

    view, omitted = projection(events, activity, "current")
    return who["episode"], None, events, view, omitted


def freeze_reference(source):
    path = activate(source)
    endpoints = read(path / "protocol.json")["endpoints"]
    valid, files, ids = {}, [], set()
    for label, tasks in read(path / "roster.json")["reference_shards"].items():
        q_file = path / "reference" / f"{label}.json"
        content = read(q_file)
        assert content["shard"] == label
        for task in tasks:
            ident, _, events, _, _ = query(source, task)
            valid[task] = (ident, {e[0] for e in events})
        rows = content["rows"]
        assert len(rows) == len(tasks) * len(endpoints)
        for r in rows:
            assert r["task"] in tasks
            assert r["query"] == valid[r["task"]][0] and r["endpoint"] in endpoints
            assert (r["task"], r["endpoint"]) not in ids
            assert set(r["witness_events"]) <= valid[r["task"]][1] and r["reason"]
            assert r["state"] in ("satisfied", "violated", "unknown", "not_applicable")
            assert r["strength"] in ("direct", "scope_sensitive", "unavailable")
            ids.add((r["task"], r["endpoint"]))
        files.append(q_file)
    assert len(ids) == len(valid) * len(endpoints)
    lib.lock("reference", [HERE / "registration.lock.json", HERE / "query_reader.py", *files])
    print(source, "references frozen", len(ids), flush=True)


def prepare_scores(source):
    path = activate(source)
    for name in ("reference", "generation", "analysis_plan"):
        lib.verify(name)
    policies = policy_map(source, path)
    common, index = {}, {}
    for row in task_rows(source, path):
        task = row["task"]
        ident, policy, raw, view, omissions = query(source, task)
        assert source != "airline" or policy == policies[task]
        packet = {"input": cards.spec(source, policy), "instruction": lib.wk.JUDGE + cards.judge(source),
                  "queries": [view]}
        common[task] = packet
        index[task] = {"query": ident, "digest": lib.key(packet), "projected_events": [e[0] for e in view["events"]],
                       "native_events": [e[0] for e in raw], "omissions": omissions}
    positions = []
    for row in read(path / "rubrics.json"):
        task = row["task"]
        ident = add(path, "score", {**common[task], "rubric": row["rubric"]}) if row["rubric"] else None
        positions.append({k: v for k, v in row.items() if k != "rubric"} |
                         {"query": index[task]["query"], "score_id": ident})
    put(path / "query_index.json", index)
    put(path / "score_index.json", positions)
    lib.lock("scoring", [path / "generation.lock.json", path / "reference.lock.json", path / "analysis_plan.lock.json",
                         path / "score_index.json", path / "query_index.json", *lib.prepped("score")])
    print(source, "scoring", len(positions), "logical", len(ENGINE.documents("score")), "physical", flush=True)


def score(source):
    path = activate(source)
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    positions = read(path / "score_index.json")
    endpoints = read(path / "protocol.json")["endpoints"]
    rows = []
    for job in positions:
        result, missing = ENGINE.outcome("score", job["score_id"])
        judgments = result["judgments"] if result else [
            {"endpoint": ep, "state": None, "evidence": [], "reason": None} for ep in endpoints
        ]
        rows.extend({**job, **{k: r[k] for k in ("endpoint", "state", "evidence", "reason")},
                     "missing": job["generation_missing"] or missing} for r in judgments)
    assert len(rows) == len(positions) * len(endpoints)
    put(path / "predictions.json", rows)
    put(path / "costs.json", {"generation": read(path / "generation_costs.json"),
                             "scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in positions]),
                             "selection": read(path / "selection_costs.json")})
    lib.lock("predictions", [path / "scoring.lock.json", path / "predictions.json", path / "costs.json",
                             *ENGINE.stage_files("score")])
    print(source, "predictions", len(rows), dict(Counter(r["missing"] for r in rows)), flush=True)


if __name__ == "__main__":
    phases = {"prepare": prepare, "generate": generate, "reference": freeze_reference,
              "prepare_scores": prepare_scores, "score": score}
    cli = ArgumentParser()
    cli.add_argument("source", choices=SOURCES)
    cli.add_argument("phase", choices=phases)
    args = cli.parse_args()
    phases[args.phase](args.source)
