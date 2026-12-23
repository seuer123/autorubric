"""Read-only cross-check of the v58 role, prompt, response and analysis bindings."""

from argparse import ArgumentParser
from collections import Counter
import json

import run
from route import choose
from shared import canonical, digest, read, registry


def request(phase, packet):
    packet = json.loads(canonical(packet))
    key = run.worker.key(packet)
    size = run.request_bytes(packet)
    assert size <= run.BUDGET["request_utf8_bytes"]
    assert read(run.HERE / f"{phase}_inputs" / f"{key}.json") == packet
    return {"key": key, "wire_bytes": size}


def check_generation(support, queries, selections):
    plan = run.locked_plan()
    assert plan["files"] == {str(p.relative_to(run.ROOT)): digest(p) for p in run.input_locks()}
    checks = []
    positions = []
    for task, persisted in selections.items():
        tracks = {slot: support[task, slot][1] for slot in run.SLOTS}
        selection = choose(task, tracks)
        for key in ("coverage", "strict", "candidate", "random", "added_classes", "all_pairs", "witnesses_by_role"):
            assert persisted[key] == selection[key], (task, key)
        user = queries[task, "Q1"][0]["normalized_user_sha256"]
        matches = [slot for slot in run.SLOTS if user and support[task, slot][0]["normalized_user_sha256"] == user]
        admitted = len(matches) == len(run.SLOTS)
        checks.append({"task": task, "eligible": admitted, "same_delivered_user_roles": matches,
                       **{k: selection[k] for k in ("coverage", "strict", "candidate", "random")}})
        if not admitted:
            continue
        for arm in run.ARMS:
            pair = selection[arm if arm in ("random", "coverage") else "candidate"]
            histories = [dict(tracks[slot], id=f"example_{i}") for i, slot in enumerate(pair, 1)]
            prompt = run.worker.GEN + " " + run.PROTOCOL["common_generation"]
            if arm == "candidate":
                prompt += " " + run.PROTOCOL["candidate_generation"]
            for endpoint, definition in run.ENDPOINTS.items():
                packet = {"instruction": prompt, "input": {"objective": run.PROTOCOL["estimand"],
                          "endpoints": {endpoint: definition}}, "support": histories}
                positions.append({"task": task, "arm": arm, "endpoint": endpoint, "pair": pair,
                                  **request("gen", packet)})
    assert plan["tasks"] == checks and plan["requests"] == positions
    assert len({(r["task"], r["arm"], r["endpoint"]) for r in positions}) == len(positions)
    return plan


def complete(part):
    cursor = 0
    for lo, hi, text in part["parts"]:
        if lo != cursor or hi - lo != len(text.encode("utf-8")):
            return False
        cursor = hi
    return cursor == part["source_bytes"]


def check_reference(lane, queries, roles):
    directory = run.HERE / lane
    lock = directory / "reference.lock.json"
    locked = run.independent_lock(lock)
    assert locked.get("reference.json") == digest(directory / "reference.json")
    assert locked.get("material.lock.json") == digest(directory / "material.lock.json")
    reference = read(directory / "reference.json")
    assert reference["registration_sha256"] == digest(run.REG)
    expected = {(roles[i]["task"], e) for i in run.PROTOCOL["reference"]["readers"][lane] for e in run.ENDPOINTS}
    rows = {(r["task"], r["endpoint"]): r for r in reference["rows"]}
    assert len(rows) == len(reference["rows"]) and set(rows) == expected
    links = Counter()
    for (task, _), row in rows.items():
        src, packet = queries[task, "Q1"]
        assert row["source_git_blob"] == src["source_git_blob"]
        assert row["source_sha256"] == src["source_sha256"]
        assert all(row[k] in run.STATES for k in ("full_state", "projected_state"))
        by_pos = {e["pos"]: e for e in packet["events"]}
        anchors = row["source_evidence"]
        assert anchors or (row["full_state"] == row["projected_state"] == "unknown")
        for anchor in anchors:
            pos = anchor["pos"]
            assert 1 <= pos <= packet["stats"]["source_events"]
            assert anchor.get("event", f"e{pos:03d}") == f"e{pos:03d}"
            event = by_pos.get(pos)
            if "present" in anchor:
                assert anchor["present"] == bool(event)
            if event is None:
                links["omitted_anchors"] += 1
                continue
            assert anchor["native_id"] == event["id"]
            if "role" in anchor:
                assert anchor["role"] == event["role"]
            if "all_visible_text_and_argument_bytes_in_projection" in anchor:
                fields = [event["text"], *(c["arguments"] for c in event["calls"])]
                assert anchor["all_visible_text_and_argument_bytes_in_projection"] == all(map(complete, fields))
            links["native_anchors_matched"] += 1
        if row["projected_state"] != "unknown":
            required = row.get("projected_evidence", anchors)
            assert required
            assert all((a["pos"] if isinstance(a, dict) else int(a[1:])) in by_pos for a in required)
            links["known_projected_rows"] += 1
    return rows, links


def check_scoring(plan, queries):
    rules_by_arm = {}
    for row in plan["requests"]:
        key = (row["task"], row["arm"])
        rules = rules_by_arm.setdefault(key, [])
        answer = run.outcome("gen", row["key"])
        if answer:
            rules.extend(answer["criteria"])
    requests = []
    for (task, arm), rules in rules_by_arm.items():
        endpoints = {r["endpoint"]: run.ENDPOINTS[r["endpoint"]] for r in rules}
        row = {"task": task, "arm": arm, "covered_endpoints": sorted(endpoints), "key": None}
        if rules:
            packet = {"instruction": run.worker.JUDGE + " " + run.PROTOCOL["common_score"],
                      "input": {"objective": run.PROTOCOL["estimand"], "endpoints": endpoints},
                      "rubric": rules, "queries": [dict(queries[task, "Q1"][1], id="current")]}
            row.update(request("score", packet))
        requests.append(row)
    design = read(run.HERE / "scoring_design.json")
    assert design == {"gen_plan_sha256": digest(run.HERE / "generation_design.json"), "requests": requests}
    return requests


def check_attempts(phase, requests):
    keys = {r["key"] for r in requests if r["key"]}
    counts = Counter()
    for key in keys:
        output = run.HERE / f"{phase}_outputs" / f"{key}.json"
        paths = sorted((run.HERE / "attempts" / phase / key).glob("[12].json"))
        cap = run.BUDGET["max_attempts"]
        assert 1 <= len(paths) <= cap
        assert [x.stem for x in paths] == [str(i) for i in range(1, len(paths) + 1)]
        attempts = [read(path) for path in paths]
        if output.exists():
            archive = read(output)
            assert archive["model_requested"] == run.BUDGET["model"] and archive["phase"] == phase
            assert archive["tool_events"] == [] and archive["attempt"] == len(attempts)
            assert attempts[-1]["status"] == "ok" and attempts[-1]["usage"] == archive["usage"]
            assert [a["status"] for a in attempts[:-1]] == ["failed"] * (len(attempts) - 1)
            assert archive["output"] == run.outcome(phase, key)
            counts["successful_keys"] += 1
        else:
            assert [a["status"] for a in attempts] == ["failed"] * cap
            counts["exhausted_keys"] += 1
        counts["attempts"] += len(attempts)
    return dict(counts)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--preflight", action="store_true")
    args = cli.parse_args()
    roles = registry()
    supports, queries, selections = run.materials()
    plan = check_generation(supports, queries, selections)
    references = {}
    for lane in run.PROTOCOL["reference"]["readers"]:
        if args.preflight and not (run.HERE / lane / "reference.lock.json").exists():
            continue
        rows, links = check_reference(lane, queries, roles)
        references.update(rows)
        print(lane, len(rows), "reference rows", dict(links))
    print(len(plan["requests"]), "logical /", len({r["key"] for r in plan["requests"]}), "unique generation inputs verified")
    if args.preflight:
        return
    assert len(references) == len(roles) * len(run.ENDPOINTS)
    gate = read(run.HERE / "admission.json")
    eligible = [p for p in plan["tasks"] if p["eligible"]]
    assert gate["eligible_tasks"] == [p["task"] for p in eligible]
    known_switches = [p["task"] for p in eligible if p["coverage"] != p["candidate"]
                      and any(references[p["task"], e]["projected_state"] != "unknown" for e in run.ENDPOINTS)]
    violations = [[p["task"], e] for p in eligible for e in run.ENDPOINTS
                  if references[p["task"], e]["projected_state"] == "violated"]
    assert gate["known_switches"] == known_switches and gate["projected_direct_violations"] == violations
    assert gate["scoring_eligible"] == bool(known_switches or violations)
    assert gate["generation_design_sha256"] == digest(run.HERE / "generation_design.json")
    assert gate["reference_locks"] == {lane: digest(run.HERE / lane / "reference.lock.json")
                                       for lane in run.PROTOCOL["reference"]["readers"]}
    scoring = []
    if gate["scoring_eligible"]:
        print("generation", check_attempts("gen", plan["requests"]))
        scoring = check_scoring(plan, queries)
        print("scoring", check_attempts("score", scoring))
    replayed = run.summarize(plan, gate, references, scoring)
    assert read(run.HERE / "results.json") == replayed
    print("Admission, fixed Query and rule bindings, physical attempts, and paired outcome replay verified")


if __name__ == "__main__":
    main()
