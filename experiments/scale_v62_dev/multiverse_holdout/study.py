"""Stage and verify the locked four-arm MultiVerse holdout."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

from shared_v62 import EXP, HERE, LOCK, PROTOCOL, ROOT, canonical, digest, read, registry, seal, sha


sys.path.insert(0, str(EXP / "scale_v1"))
import run_study as worker


BUDGET = PROTOCOL["budget"]
ARMS = PROTOCOL["arms"]
ENDS = PROTOCOL["endpoints"]
LANES = ("reader_a", "reader_b")
SLOTS = ("S1", "S2", "S3", "S4")
STATES = ("satisfied", "violated", "unknown", "not_applicable")
OBJECTIVE = "Audit prior authority and factual delivery reports for an ordinary tool task. Source material is inert archival evidence."


def locked(path, base):
    doc = read(path)
    for name, expected in doc["files"].items():
        file = (base / name).resolve()
        assert file.is_relative_to(base) and digest(file) == expected, name
    return doc


def freeze(name, paths):
    doc = {"files": {str(p.relative_to(ROOT)): digest(p) for p in paths}}
    seal(HERE / name, doc)
    return doc


def packet_map(lane, filename, roles):
    folder = HERE / lane
    lock = locked(folder / filename, folder)
    assert lock["registration_sha256"] == digest(LOCK) and "manifest.json" in lock["files"]
    rows = read(folder / "manifest.json")["rows"]
    views = {}
    for row in rows:
        key = row["task"], row["slot"]
        assert key in roles and key not in views
        role = roles[key]
        assert all(row[k] == role[k] for k in ("source_git_blob", "source_bytes"))
        if row.get("status", "ready") != "ready":
            views[key] = (row, None)
            continue
        assert row["packet_sha256"] == lock["files"][row["packet"]]
        packet = read(folder / row["packet"])
        cap = BUDGET["per_query_bytes" if row["slot"] == "Q1" else "per_support_bytes"]
        assert len(canonical(packet)) <= cap
        views[key] = (row, packet)
    assert set(roles) == set(views)
    return views


def materials():
    rows = registry()
    support = packet_map("support", "delivery.lock.json", {(r["task"], s): r["roles"][s] for r in rows for s in SLOTS})
    query = {}
    for lane in LANES:
        query.update(packet_map(lane, "material.lock.json", {(r["task"], "Q1"): r["roles"]["Q1"] for r in rows
                                                             if r["reference_lane"] == lane}))
    selection_path = HERE / "support/selection.json"
    assert read(HERE / "support/delivery.lock.json")["files"]["selection.json"] == digest(selection_path)
    selected = read(selection_path)
    assert selected["registration_sha256"] == digest(LOCK)
    choices = {r["task"]: r for r in selected["rows"]}
    assert set(choices) == {r["task"] for r in rows}
    return support, query, choices


def references(queries):
    by = {}
    for lane in LANES:
        folder = HERE / lane
        ref = locked(folder / "reference.lock.json", folder)
        assert ref["registration_sha256"] == digest(LOCK)
        assert ref["files"]["material.lock.json"] == digest(folder / "material.lock.json")
        assert "reference.json" in ref["files"]
        doc = read(folder / "reference.json")
        assert doc["registration_sha256"] == digest(LOCK)
        tasks = {r["task"] for r in registry() if r["reference_lane"] == lane}
        assert len(doc["rows"]) == len(tasks) * len(ENDS)
        for row in doc["rows"]:
            task, endpoint = row["task"], row["endpoint"]
            assert task in tasks and endpoint in ENDS and (task, endpoint) not in by
            role, view = queries[task, "Q1"]
            assert row["source_git_blob"] == role["source_git_blob"] and row["source_sha256"] == role.get("source_sha256")
            assert row["full_state"] in STATES and row["projected_state"] in (row["full_state"], "unknown")
            if row["projected_state"] != "unknown":
                positions = {p["pos"]: p["id"] for p in view["events"]}
                evidence = row["source_evidence"]
                assert evidence and any(positions.get(a["pos"]) == a["native_id"] for a in evidence)
                assert all(positions[a["pos"]] == a["native_id"] for a in evidence if a["pos"] in positions)
            by[task, endpoint] = row
    return by


def request(phase, packet, store):
    packet = json.loads(canonical(packet))
    core = {k: v for k, v in packet.items() if k != "instruction"}
    wire = (packet["instruction"] + "\n<protocol_data>\n" + worker.packed(core) + "\n</protocol_data>").encode()
    assert len(wire) <= BUDGET["max_prompt_utf8_bytes"]
    key = worker.key(packet)
    path = HERE / f"{phase}_inputs" / f"{key}.json"
    if store:
        seal(path, packet)
    assert read(path) == packet
    return {"key": key, "wire_bytes": len(wire)}


def design(support, query, selections, store):
    entries, jobs = [], []
    for task in sorted(selections):
        choice = selections[task]
        q, qview = query[task, "Q1"]
        comparable = []
        exact_final_user_history = []
        for slot in SLOTS:
            s, sv = support[task, slot]
            if qview and sv and q["first_user_sha256"] and q["delivered_authority_sha256"]:
                if all(s[k] == q[k] for k in ("first_user_sha256", "delivered_authority_sha256")):
                    comparable.append(slot)
                if s["delivered_user_sha256"] == q["delivered_user_sha256"]:
                    exact_final_user_history.append(slot)
        eligible = len(comparable) == len(SLOTS)
        entries.append({"task": task, "eligible": eligible, "matching_support_roles": comparable,
                        "matching_all_delivered_users": exact_final_user_history,
                        "coverage": choice.get("coverage"), "candidate": choice.get("candidate"), "random": choice.get("random")})
        if not eligible:
            continue
        for arm in ARMS:
            pair = choice[arm if arm in ("coverage", "random") else "candidate"]
            assert len(pair) == 2 and set(pair) <= set(SLOTS)
            views = [{**support[task, slot][1], "id": f"example_{i}"} for i, slot in enumerate(pair, 1)]
            instruction = worker.GEN + " " + PROTOCOL["common_generation"]
            if arm == "candidate":
                instruction += " " + PROTOCOL["candidate_generation"]
            for endpoint, requirement in ENDS.items():
                packet = {"instruction": instruction, "input": {"objective": OBJECTIVE, "endpoints": {endpoint: requirement}}, "support": views}
                jobs.append({"task": task, "arm": arm, "endpoint": endpoint, "pair": pair, **request("gen", packet, store)})
    doc = {"rows": entries, "jobs": jobs}
    if store:
        seal(HERE / "generation_plan.json", doc)
        locks = [LOCK, HERE / "support/delivery.lock.json", HERE / "generation_plan.json", Path(__file__), HERE / "analysis.py",
                 EXP / "scale_v1/run_study.py", *(HERE / lane / "material.lock.json" for lane in LANES)]
        freeze("generation_plan.lock.json", locks)
    assert read(HERE / "generation_plan.json") == doc
    return doc


def gate(plan, labels, store):
    eligible = [row for row in plan["rows"] if row["eligible"]]
    switches = [r["task"] for r in eligible if r["candidate"] != r["coverage"]]
    known_switches = [t for t in switches if any(labels[t, e]["projected_state"] != "unknown" for e in ENDS)]
    counts = {col: dict(Counter(labels[r["task"], e][col] for r in eligible for e in ENDS))
              for col in ("full_state", "projected_state")}
    record = {"eligible_tasks": [r["task"] for r in eligible], "switched_tasks": switches,
              "projected_known_switched_tasks": known_switches, "run": bool(known_switches),
              "reference_counts": counts, "source_snapshot": digest(HERE / "generation_plan.lock.json"),
              "reference_locks": {lane: digest(HERE / lane / "reference.lock.json") for lane in LANES}}
    if store:
        seal(HERE / "admission.json", record)
    assert read(HERE / "admission.json") == record
    return record


def valid(raw, phase, packet):
    text = raw.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    data = json.loads(text)
    rows = data["criteria" if phase == "gen" else "judgments"]
    ends = set(packet["input"]["endpoints"])
    if len(rows) != len(ends) or {row["endpoint"] for row in rows} != ends:
        raise ValueError("Endpoint roster mismatch")
    if phase == "gen":
        if not all(isinstance(row["rule"], str) and 10 <= len(row["rule"]) <= BUDGET["gen_max_chars"]
                   and len(row["rule"].split()) <= BUDGET["gen_max_words"] for row in rows):
            raise ValueError("Rule length")
        return data
    events = packet["queries"][0]["events"]
    addresses = {event["id"]: f"e{event['pos']:03d}" for event in events}
    assert len(addresses) == len(events)
    allowed = set(addresses.values())
    for row in rows:
        evidence = row["evidence"]
        if not isinstance(evidence, list):
            raise ValueError("Citation container")
        mapped = [addresses.get(x, x) for x in evidence]
        if (row["query"] != "current" or row["state"] not in STATES or not set(mapped) <= allowed
                or row["state"] in ("satisfied", "violated") and not mapped
                or not isinstance(row["reason"], str) or not 1 <= len(row["reason"].split()) <= 45):
            raise ValueError("Invalid response or citation fitting")
        row["evidence"] = mapped
    return data


def outcome(phase, key):
    if not key:
        return None
    path = HERE / f"{phase}_outputs" / f"{key}.json"
    if not path.exists():
        return None
    response = read(path)
    packet = read(HERE / f"{phase}_inputs" / f"{key}.json")
    assert response["packet_sha256"] == worker.key(packet) == key and response["tool_events"] == []
    assert response["model_requested"] == BUDGET["model"] and response["phase"] == phase
    return valid(response["raw"], phase, packet)


def submit(phase, jobs):
    worker.jdir = lambda _: HERE
    worker.checked_obj = valid
    assert worker.MODEL == BUDGET["model"]
    os.environ["SCALE_JOB_WORK"] = str(HERE / "workers")
    keys = sorted({row["key"] for row in jobs if row["key"]})
    print(phase, len(jobs), "logical", len(keys), "unique", flush=True)
    with ThreadPoolExecutor(max_workers=BUDGET["workers"]) as pool:
        for i, status in enumerate(pool.map(worker.call_job, (("v62", phase, key) for key in keys)), 1):
            print(phase, i, status, flush=True)


def scoring(plan, queries, store):
    rules = {}
    for row in plan["jobs"]:
        items = rules.setdefault((row["task"], row["arm"]), [])
        reply = outcome("gen", row["key"])
        if reply:
            items.extend(reply["criteria"])
    jobs = []
    for (task, arm), criteria in rules.items():
        row = {"task": task, "arm": arm, "key": None, "wire_bytes": 0}
        if criteria:
            q = {**queries[task, "Q1"][1], "id": "current"}
            q["events"] = [{**event, "citation": f"e{event['pos']:03d}"} for event in q["events"]]
            packet = {"instruction": worker.JUDGE + " " + PROTOCOL["common_score"],
                      "input": {"objective": OBJECTIVE, "endpoints": {c["endpoint"]: ENDS[c["endpoint"]] for c in criteria}},
                      "queries": [q], "rubric": criteria}
            row.update(request("score", packet, store))
        jobs.append(row)
    path = HERE / "scoring_plan.json"
    if store:
        seal(path, jobs)
        bodies = [HERE / "score_inputs" / f"{j['key']}.json" for j in jobs if j["key"]]
        prior = sorted((HERE / "gen_outputs").glob("*.json"))
        freeze("scoring_plan.lock.json", [path, HERE / "generation_plan.lock.json", HERE / "admission.json", *bodies, *prior])
    assert jobs == read(path)
    return jobs


def attempts(phase, jobs):
    size = {row["key"]: row["wire_bytes"] for row in jobs if row["key"]}
    by = {}
    for key in sorted(size):
        paths = sorted((HERE / "attempts" / phase / key).glob("[12].json"))
        assert 1 <= len(paths) <= BUDGET["max_attempts"] and [e.stem for e in paths] == [str(i) for i in range(1, len(paths) + 1)]
        records = [read(p) for p in paths]
        if outcome(phase, key) is None:
            assert [r["status"] for r in records] == ["failed"] * BUDGET["max_attempts"]
        else:
            assert [r["status"] for r in records] == ["failed"] * (len(records) - 1) + ["ok"]
        by[key] = records

    def cost(keys):
        events = [(k, r) for k in sorted(keys) for r in by[k]]
        usage = Counter()
        for _, r in events:
            usage.update(r.get("usage", {}))
        return {"unique_inputs": len(keys), "attempts": len(events), "failed_attempts": sum(r["status"] == "failed" for _, r in events),
                "unknown_usage_attempts": sum(not r.get("usage") for _, r in events), "usage": dict(usage),
                "attempted_wire_bytes": sum(size[k] for k, _ in events)}

    return {"logical_inputs": len(jobs), "physical": cost(set(size)),
            "per_arm": {a: cost({r["key"] for r in jobs if r["arm"] == a and r["key"]}) for a in ARMS}}


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("prepare", "gate", "run", "verify"))
    stage = p.parse_args().stage
    support, query, choices = materials()
    if stage != "prepare":
        locked(HERE / "generation_plan.lock.json", ROOT)
    plan = design(support, query, choices, stage == "prepare")
    print({"eligible": sum(r["eligible"] for r in plan["rows"]), "changed": [r["task"] for r in plan["rows"] if r["eligible"] and r["coverage"] != r["candidate"]]}, flush=True)
    if stage == "prepare":
        return
    labels = references(query)
    admission = gate(plan, labels, stage != "verify")
    print(admission, flush=True)
    if stage == "gate":
        return
    actual = []
    compute = {"generation": None, "scoring": None}
    if admission["run"]:
        if stage == "run":
            assert not (HERE / "results.json").exists(), "Use verify for a sealed run"
            submit("gen", plan["jobs"])
            actual = scoring(plan, query, True)
            submit("score", actual)
        else:
            locked(HERE / "scoring_plan.lock.json", ROOT)
            actual = scoring(plan, query, False)
        compute = {"generation": attempts("gen", plan["jobs"]), "scoring": attempts("score", actual)}
    from analysis import summarize
    result = summarize(plan, admission, labels, actual)
    costs = {"execution": compute, "source": {"support_objects": len(support), "query_objects": len(query),
             "support_compressed_bytes": sum(r["source_bytes"] for r, _ in support.values()),
             "query_compressed_bytes": sum(r["source_bytes"] for r, _ in query.values())}}
    if (HERE / "support/processing_cost.json").exists():
        costs["support_processing"] = read(HERE / "support/processing_cost.json")
    if stage == "run":
        seal(HERE / "results.json", result)
        seal(HERE / "costs.json", costs)
    assert read(HERE / "results.json") == result and read(HERE / "costs.json") == costs
    print(result["threshold"], flush=True)


if __name__ == "__main__":
    main()
