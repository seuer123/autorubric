"""Join signed source and independent reference lanes only after they are frozen."""

from argparse import ArgumentParser
from collections import Counter

from shared import HERE, LOCK, PROTOCOL, canonical, digest, read, registry, seal


SLOTS = ("S1", "S2", "S3", "S4")
STATES = ("satisfied", "violated", "unknown", "not_applicable")


def checked(folder, name):
    doc = read(folder / name)
    assert doc["registration_sha256"] == digest(LOCK)
    for rel, expected in doc["files"].items():
        path = (folder / rel).resolve()
        assert path.is_relative_to(folder) and digest(path) == expected, rel
    return doc["files"]


def material(lane, anchors, lock_name):
    folder = HERE / lane
    files = checked(folder, lock_name)
    assert "manifest.json" in files
    data = read(folder / "manifest.json")
    assert data["registration_sha256"] == digest(LOCK)
    outputs = {}
    cap = PROTOCOL["common_projection"]["history_bytes" if lane == "support" else "evaluation_bytes"]
    for row in data["rows"]:
        key = (row["task"], row["slot"])
        assert key in anchors and key not in outputs
        bound = anchors[key]
        assert all(row[f] == bound[f] for f in ("source_bytes", "source_git_blob"))
        assert files[row["packet"]] == row["packet_sha256"]
        packet = read(folder / row["packet"])
        assert len(canonical(packet)) <= cap
        assert sorted({e["pos"] for e in packet["events"]}) == [e["pos"] for e in packet["events"]]
        assert len({e["id"] for e in packet["events"]}) == len(packet["events"])
        outputs[key] = (row, packet)
    assert set(outputs) == set(anchors)
    return outputs


def reference(lane, query):
    directory = HERE / lane
    files = checked(directory, "reference.lock.json")
    assert "reference.json" in files and files.get("material.lock.json") == digest(directory / "material.lock.json")
    data = read(directory / "reference.json")
    assert data["registration_sha256"] == digest(LOCK)
    by = {}
    for row in data["rows"]:
        key = row["task"], row["endpoint"]
        assert key not in by and key[1] in PROTOCOL["endpoints"]
        source, packet = query[row["task"], "Q1"]
        assert row["source_git_blob"] == source["source_git_blob"]
        assert row["source_sha256"] == source["source_sha256"]
        assert row["full_state"] in STATES and row["projected_state"] in (row["full_state"], "unknown")
        assert isinstance(row["reason"], str) and row["reason"].strip()
        nodes = {e["pos"]: e for e in packet["events"]}
        cites = row["source_evidence"]
        matches = set()
        for cite in cites:
            pos = cite["pos"]
            assert isinstance(pos, int) and 1 <= pos <= packet["stats"]["source_events"]
            if pos in nodes:
                assert cite["native_id"] == nodes[pos]["id"]
                matches.add(pos)
        if row["projected_state"] != "unknown":
            assert matches
        if row["full_state"] != "unknown":
            assert cites
        by[key] = row
    assert set(by) == {(t, e) for t, _ in query for e in PROTOCOL["endpoints"]}
    return by


def packet_counts(data):
    calls = receipts = linked = role_events = original_events = projected_bytes = 0
    for _, p in data.values():
        ids = {c["id"] for e in p["events"] for c in e["calls"]}
        calls += len(ids)
        receipts += sum(e["role"] == "toolResult" for e in p["events"])
        linked += sum(e["role"] == "toolResult" and e["link"] in ids for e in p["events"])
        role_events += len(p["events"])
        original_events += p["stats"]["source_events"]
        projected_bytes += len(canonical(p))
    return {"objects": len(data), "source_bytes": sum(m["source_bytes"] for m, _ in data.values()),
            "source_visible_events": original_events, "projected_visible_events": role_events, "projected_bytes": projected_bytes,
            "projected_calls": calls, "projected_tool_receipts": receipts, "projected_uniquely_linked_receipts": linked}


def summary():
    rows = registry()
    final_lock = read(HERE / "support_selector_final.lock.json")
    assert final_lock["registration_sha256"] == digest(LOCK)
    assert final_lock["files"]["support_lane.py"] == digest(HERE / "support_lane.py")
    support = material("support", {(r["task"], s): r["roles"][s] for r in rows for s in SLOTS}, "delivery.lock.json")
    queries, labels = {}, {}
    for lane in ("reader_a", "reader_b"):
        q = material(lane, {(r["task"], "Q1"): r["roles"]["Q1"] for r in rows if r["reference_lane"] == lane},
                     "material.lock.json")
        queries.update(q)
        labels.update(reference(lane, q))
    selection = read(HERE / "support/selection.json")
    assert selection["registration_sha256"] == digest(LOCK)
    selections = {r["task"]: r for r in selection["rows"]}
    assert set(selections) == {r["task"] for r in rows}
    audited = []
    for base in rows:
        task = base["task"]
        q, _ = queries[task, "Q1"]
        authority, first, all_user = [], [], []
        for slot in SLOTS:
            s, _ = support[task, slot]
            if s["delivered_authority_sha256"] and s["delivered_authority_sha256"] == q["delivered_authority_sha256"]:
                authority.append(slot)
            if s["first_user_sha256"] and s["first_user_sha256"] == q["first_user_sha256"]:
                first.append(slot)
            if s["delivered_user_sha256"] and s["delivered_user_sha256"] == q["delivered_user_sha256"]:
                all_user.append(slot)
        chosen = selections[task]
        assert len(chosen["all_pairs"]) == 6
        refs = {e: {view: labels[task, e][view] for view in ("full_state", "projected_state")} for e in PROTOCOL["endpoints"]}
        audited.append({"task": task, "setting": base["setting"], "scope": base["scope"],
                        "matching_full_delivered_authority": authority, "matching_first_user": first,
                        "matching_all_delivered_user_turns": all_user,
                        "exact_pool_and_query_opening_comparable": len(authority) == len(first) == len(SLOTS),
                        "coverage": chosen["coverage"], "strict": chosen["strict"], "candidate": chosen["candidate"],
                        "added_classes": chosen["added_classes"], "reference": refs})
    config = ("registration.lock.json", "support/delivery.lock.json", "support_selector_final.lock.json",
              "reader_a/reference.lock.json", "reader_b/reference.lock.json")
    comparable = [r for r in audited if r["exact_pool_and_query_opening_comparable"]]
    changed = [r for r in comparable if r["candidate"] != r["coverage"]]
    known_switches = [r["task"] for r in changed if any(row["projected_state"] != "unknown" for row in r["reference"].values())]
    supported = [r for r in comparable if any(x["projected_state"] == "satisfied" for x in r["reference"].values())]
    violations = [r for r in comparable if any(x["projected_state"] == "violated" for x in r["reference"].values())]
    return {"locks": {key: digest(HERE / key) for key in config}, "source": {"support": packet_counts(support), "query": packet_counts(queries)},
            "reference_counts": {k: {v: dict(Counter(x[v] for row in pop for x in row["reference"].values()))
                                      for v in ("full_state", "projected_state")}
                                 for k, pop in (("all_registered", audited), ("exact_opening_comparable", comparable))},
            "exact_opening_comparable": len(comparable), "switched_all": sum(r["candidate"] != r["coverage"] for r in audited),
            "switched_strict_all": sum(r["strict"] != r["coverage"] for r in audited), "known_comparable_switches": known_switches,
            "comparable_projected_violated_tasks": [r["task"] for r in violations],
            "comparable_projected_satisfied_tasks": [r["task"] for r in supported],
            "has_prospective_selector_contrast": bool(known_switches and supported and violations), "rows": audited}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = HERE / "admission.json"
    report = summary()
    if not args.verify:
        seal(output, report)
    assert read(output) == report
    print({k: v for k, v in report.items() if k not in ("locks", "rows")})
