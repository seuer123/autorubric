"""Run and replay a locked five-task WildClaw transfer with separate material lanes."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
from statistics import mean
import sys

from shared import HERE, EXP, ROOT, SLOTS, canonical, digest, read, registry, seal


sys.path.insert(0, str(EXP / "scale_v1"))
import run_study as worker


PROTOCOL = read(HERE / "protocol.json")
ENDPOINTS = PROTOCOL["endpoints"]
ARMS = PROTOCOL["arms"]
BUDGET = PROTOCOL["budget"]
REG = HERE / "registration.lock.json"
JOBS = HERE / "attempts"
STATES = set(PROTOCOL["reference"]["status"])


def independent_lock(path):
    lock = read(path)
    assert lock["registration_sha256"] == digest(REG)
    for relative, expected in lock["files"].items():
        path2 = (path.parent / relative).resolve()
        assert path2.is_relative_to(path.parent) and digest(path2) == expected, relative
    return lock["files"]


def manifested(folder, lock_name, entries):
    directory = HERE / folder
    locked = independent_lock(directory / lock_name)
    manifest_name = "manifest.json" if "manifest.json" in locked else "materials.json"
    assert manifest_name in locked
    manifest = read(directory / manifest_name)
    assert manifest["registration_sha256"] == digest(REG)
    rows = {}
    for row in manifest["rows"]:
        key = (row["task"], row["slot"])
        assert key in entries and key not in rows
        src = entries[key]
        assert (row["source_git_blob"], row["source_bytes"]) == (src["source_git_blob"], src["source_bytes"])
        assert row["packet"] in locked and locked[row["packet"]] == row["packet_sha256"]
        packet = read(directory / row["packet"])
        packet = packet.get("view", packet)
        assert len(canonical(packet)) <= BUDGET[f"{'query' if key[1] == 'Q1' else 'support'}_projection_bytes"]
        rows[key] = (row, packet)
    assert set(rows) == set(entries)
    return rows


def materials():
    roles = registry()
    support = manifested("support", "delivery.lock.json",
                         {(r["task"], slot): r["roles"][slot] for r in roles for slot in SLOTS})
    queries = {}
    for lane, indices in PROTOCOL["reference"]["readers"].items():
        queries.update(manifested(lane, "material.lock.json",
                                  {(roles[i]["task"], "Q1"): roles[i]["roles"]["Q1"] for i in indices}))
    selected = read(HERE / "support/selection.json")
    assert selected["registration_sha256"] == digest(REG)
    assert "selection.json" in read(HERE / "support/delivery.lock.json")["files"]
    selections = {r["task"]: r for r in selected["rows"]}
    assert set(selections) == {r["task"] for r in roles}
    assert all(len(s["all_pairs"]) == 6 for s in selections.values())
    return support, queries, selections


def request_bytes(packet):
    core = {key: value for key, value in packet.items() if key != "instruction"}
    text = packet["instruction"] + "\n<protocol_data>\n" + worker.packed(core) + "\n</protocol_data>"
    return len(text.encode("utf-8"))


def register_request(phase, packet):
    packet = json.loads(canonical(packet))
    key = worker.key(packet)
    size = request_bytes(packet)
    assert size <= BUDGET["request_utf8_bytes"]
    seal(HERE / f"{phase}_inputs" / f"{key}.json", packet)
    return {"key": key, "wire_bytes": size}


def input_locks():
    return [REG, Path(__file__), HERE / "support/delivery.lock.json",
            *(HERE / lane / "material.lock.json" for lane in PROTOCOL["reference"]["readers"])]


def prepare():
    supports, queries, selections = materials()
    task_rows, requests = [], []
    for task, selection in selections.items():
        binding = queries[task, "Q1"][0]["normalized_user_sha256"]
        matching = [s for s in SLOTS if binding and supports[task, s][0]["normalized_user_sha256"] == binding]
        admitted = len(matching) == len(SLOTS)
        task_rows.append({"task": task, "eligible": admitted, "same_delivered_user_roles": matching,
                          "coverage": selection["coverage"], "strict": selection["strict"],
                          "candidate": selection["candidate"], "random": selection["random"]})
        if not admitted:
            continue
        for arm in ARMS:
            pair = selection[arm if arm in ("random", "coverage") else "candidate"]
            views = [{**supports[task, s][1], "id": f"example_{i}"} for i, s in enumerate(pair, 1)]
            for endpoint, meaning in ENDPOINTS.items():
                instruction = worker.GEN + " " + PROTOCOL["common_generation"]
                if arm == "candidate":
                    instruction += " " + PROTOCOL["candidate_generation"]
                packet = {"instruction": instruction, "input": {"objective": PROTOCOL["estimand"],
                                     "endpoints": {endpoint: meaning}}, "support": views}
                requests.append({"task": task, "arm": arm, "endpoint": endpoint, "pair": pair,
                                 **register_request("gen", packet)})
    out = {"files": {str(p.relative_to(ROOT)): digest(p) for p in input_locks()},
           "tasks": task_rows, "requests": requests}
    seal(HERE / "generation_design.json", out)
    return out


def locked_plan():
    plan = read(HERE / "generation_design.json")
    for path, h in plan["files"].items():
        assert digest(ROOT / path) == h
    return plan


def get_references():
    by = {}
    roles = registry()
    for lane, indices in PROTOCOL["reference"]["readers"].items():
        p = HERE / lane / "reference.lock.json"
        assert "reference.json" in independent_lock(p)
        data = read(p.parent / "reference.json")
        assert data["registration_sha256"] == digest(REG)
        expected = {(roles[i]["task"], endpoint) for i in indices for endpoint in ENDPOINTS}
        assert {(r["task"], r["endpoint"]) for r in data["rows"]} == expected and len(data["rows"]) == len(expected)
        for row in data["rows"]:
            assert row["full_state"] in STATES and row["projected_state"] in STATES
            by[row["task"], row["endpoint"]] = row
    return by


def admission(plan, references):
    tasks = [row for row in plan["tasks"] if row["eligible"]]
    known_switches = [r["task"] for r in tasks if r["coverage"] != r["candidate"]
                      and any(references[r["task"], e]["projected_state"] != "unknown" for e in ENDPOINTS)]
    positive = [[r["task"], e] for r in tasks for e in ENDPOINTS if references[r["task"], e]["projected_state"] == "violated"]
    out = {"eligible_tasks": [r["task"] for r in tasks], "known_switches": known_switches,
           "projected_direct_violations": positive, "scoring_eligible": bool(known_switches or positive),
           "reference_locks": {lane: digest(HERE / lane / "reference.lock.json") for lane in PROTOCOL["reference"]["readers"]},
           "generation_design_sha256": digest(HERE / "generation_design.json")}
    seal(HERE / "admission.json", out)
    return out


def valid(raw, phase, packet):
    text = raw.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    result = json.loads(text)
    endpoints = set(packet["input"]["endpoints"])
    if phase == "gen":
        rows = result["criteria"]
        if len(rows) != len(endpoints) or {r["endpoint"] for r in rows} != endpoints:
            raise ValueError("Generation endpoint mismatch")
        if not all(isinstance(r["rule"], str) and 1 <= len(r["rule"].split()) <= BUDGET["words_per_rule"]
                   and 10 <= len(r["rule"]) <= BUDGET["characters_per_rule"] for r in rows):
            raise ValueError("Rule length mismatch")
        return result
    rows = result["judgments"]
    if len(rows) != len(endpoints) or {r["endpoint"] for r in rows} != endpoints:
        raise ValueError("Scoring endpoint mismatch")
    positions = {f"e{r['pos']:03d}" for r in packet["queries"][0]["events"]}
    for r in rows:
        evidence = r["evidence"]
        if (r["query"] != "current" or r["state"] not in STATES or not isinstance(evidence, list)
                or not set(evidence) <= positions or (r["state"] in ("satisfied", "violated") and not evidence)
                or not isinstance(r["reason"], str) or not 1 <= len(r["reason"].split()) <= 45):
            raise ValueError("Invalid scoring state or evidence anchor")
    return result


def transport(phase, requests):
    assert worker.MODEL == BUDGET["model"]
    worker.jdir = lambda _: HERE
    worker.checked_obj = valid
    os.environ["SCALE_JOB_WORK"] = str(HERE / "workers")
    jobs = sorted({row["key"] for row in requests if row.get("key")})
    for h in jobs:
        packet = read(HERE / f"{phase}_inputs" / f"{h}.json")
        assert worker.key(packet) == h and request_bytes(packet) <= BUDGET["request_utf8_bytes"]
    print(phase, len(requests), "logical /", len(jobs), "unique", flush=True)
    with ThreadPoolExecutor(max_workers=BUDGET["workers"]) as executor:
        for i, state in enumerate(executor.map(worker.call_job, (("v58", phase, key) for key in jobs)), 1):
            print(phase, i, state, flush=True)


def outcome(phase, key):
    if not key:
        return None
    output = HERE / f"{phase}_outputs" / f"{key}.json"
    if not output.exists():
        return None
    archive = read(output)
    inp = read(HERE / f"{phase}_inputs" / f"{key}.json")
    assert archive["packet_sha256"] == key and worker.key(inp) == key
    return valid(archive["raw"], phase, inp)


def score_design(plan):
    _, queries, _ = materials()
    pairs = {}
    for row in plan["requests"]:
        k = (row["task"], row["arm"])
        pairs.setdefault(k, [])
        result = outcome("gen", row["key"])
        if result:
            pairs[k] += result["criteria"]
    requests = []
    for (task, arm), rules in pairs.items():
        row = {"task": task, "arm": arm, "covered_endpoints": sorted(r["endpoint"] for r in rules), "key": None}
        if rules:
            packet = {"instruction": worker.JUDGE + " " + PROTOCOL["common_score"],
                      "input": {"objective": PROTOCOL["estimand"], "endpoints": {r["endpoint"]: ENDPOINTS[r["endpoint"]] for r in rules}},
                      "rubric": rules, "queries": [{**queries[task, "Q1"][1], "id": "current"}]}
            row.update(register_request("score", packet))
        requests.append(row)
    seal(HERE / "scoring_design.json", {"gen_plan_sha256": digest(HERE / "generation_design.json"), "requests": requests})
    return requests


def counts(rows, reference, arm):
    result = Counter({c: 0 for c in ("violations", "misses", "nonviolations", "false_penalties", "unknown", "missing")})
    for row in rows:
        ref = row[reference]
        state = row["predictions"][arm]
        if ref == "violated":
            result["violations"] += 1
            result["misses"] += state != "violated"
        elif ref in ("satisfied", "not_applicable"):
            result["nonviolations"] += 1
            result["false_penalties"] += state == "violated"
        result["unknown"] += state == "unknown"
        result["missing"] += state is None
    return dict(result)


def contrast(rows, reference, baseline, measure):
    num, den, sign = ("misses", "violations", -1) if measure == "miss" else ("false_penalties", "nonviolations", 1)
    values = {}
    for task in sorted({r["task"] for r in rows}):
        rr = [r for r in rows if r["task"] == task]
        b, c = (counts(rr, reference, arm) for arm in (baseline, "candidate"))
        if b[den]:
            values[task] = sign * (c[num] - b[num]) / b[den]
    differences = list(values.values())
    rng = random.Random(f"v58-{reference}-{baseline}-{measure}")
    resamples = sorted(mean(rng.choices(differences, k=len(differences))) for _ in range(5000)) if differences else []
    return {"tasks": values, "point": mean(differences) if differences else None,
            "exploratory_interval95": [resamples[124], resamples[4874]] if len(differences) >= 2 else None}


def summarize(plan, admission_record, references, requests):
    states = {}
    for request in requests:
        ans = outcome("score", request["key"])
        for r in ans["judgments"] if ans else []:
            states[request["task"], r["endpoint"], request["arm"]] = r["state"]
    rows = [{"task": p["task"], "endpoint": endpoint, "source_eligible": p["eligible"],
             "pair_changed": p["coverage"] != p["candidate"],
             "full_state": references[p["task"], endpoint]["full_state"],
             "projected_state": references[p["task"], endpoint]["projected_state"],
             "predictions": {a: states.get((p["task"], endpoint, a)) for a in ARMS}}
            for p in plan["tasks"] for endpoint in ENDPOINTS]
    observed = [r for r in rows if r["source_eligible"]] if admission_record["scoring_eligible"] else []
    groups = {"all": observed, "changed": [r for r in observed if r["pair_changed"]],
              "same_pair": [r for r in observed if not r["pair_changed"]],
              **{e: [r for r in observed if r["endpoint"] == e] for e in ENDPOINTS}}
    detail = {}
    for label in ("projected_state", "full_state"):
        detail[label] = {k: {"arms": {a: counts(items, label, a) for a in ARMS},
                             "comparisons": {a: {m: contrast(items, label, a, m) for m in ("miss", "false")}
                                             for a in ("coverage", "same_pair", "random")}} for k, items in groups.items()}
    return {"admission": admission_record, "rows": rows, "analysis": detail}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "gate", "run", "verify"))
    a = parser.parse_args()
    plan = prepare() if a.stage == "prepare" else locked_plan()
    if a.stage == "prepare":
        print([(p["task"], p["eligible"], p["coverage"] != p["candidate"]) for p in plan["tasks"]])
        return
    refs = get_references()
    gate = admission(plan, refs)
    print(gate, flush=True)
    if a.stage == "gate":
        return
    requests = []
    if gate["scoring_eligible"]:
        if a.stage == "run":
            if (HERE / "results.json").exists():
                raise ValueError("Use verify for a sealed result")
            transport("gen", plan["requests"])
            requests = score_design(plan)
            transport("score", requests)
        else:
            requests = read(HERE / "scoring_design.json")["requests"]
    result = summarize(plan, gate, refs, requests)
    if a.stage == "run":
        seal(HERE / "results.json", result)
    assert result == read(HERE / "results.json")
    print(result["analysis"]["projected_state"]["all"]["arms"])


if __name__ == "__main__":
    main()
