"""Offline sensitivity for missing scores citing exact native IDs instead of eNNN."""

from hashlib import sha256
import json

import run


def decode(raw):
    text = raw.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return json.loads(text)


def native_aliases(packet):
    events = packet["queries"][0]["events"]
    aliases = {e["id"]: f"e{e['pos']:03d}" for e in events}
    assert len(aliases) == len(events) and set(aliases).isdisjoint(aliases.values())
    return aliases


def recover(request):
    key = request["key"]
    packet = run.read(run.HERE / "score_inputs" / f"{key}.json")
    aliases = native_aliases(packet)
    accepted = []
    for path in sorted((run.HERE / "attempts" / "score" / key).glob("[12].json")):
        attempt = run.read(path)
        if attempt["status"] != "failed" or attempt.get("tool_events") or not attempt.get("usage"):
            continue
        if attempt["error"] != "Invalid scoring state or evidence anchor":
            continue
        try:
            answer = decode(attempt["raw_answer"])
            swapped = 0
            for row in answer["judgments"]:
                citations = row["evidence"]
                if not isinstance(citations, list):
                    raise ValueError("Invalid evidence container")
                swapped += sum(c in aliases for c in citations)
                row["evidence"] = [aliases.get(c, c) for c in citations]
            if not swapped:
                continue
            result = run.valid(json.dumps(answer, ensure_ascii=False), "score", packet)
        except (ValueError, TypeError, KeyError):
            continue
        accepted.append({"attempt": int(path.stem), "file_sha256": run.digest(path),
                         "native_addresses_converted": swapped, "judgments": result["judgments"]})
    return accepted


def build():
    main_path = run.HERE / "results.json"
    primary = run.read(main_path)
    requests = run.read(run.HERE / "scoring_design.json")["requests"]
    replacements = {}
    records = []
    for req in requests:
        key = req["key"]
        if not key or run.outcome("score", key) is not None:
            continue
        recovered = recover(req)
        if recovered:
            records.append({"task": req["task"], "arm": req["arm"], "key": key, "valid_replays": recovered})
            for row in recovered[0]["judgments"]:
                replacements[req["task"], row["endpoint"], req["arm"]] = row["state"]
    rows = primary["rows"]
    for row in rows:
        for arm in run.ARMS:
            key = (row["task"], row["endpoint"], arm)
            if key in replacements:
                assert row["predictions"][arm] is None
                row["predictions"][arm] = replacements[key]
    eligible = [r for r in rows if r["source_eligible"]]
    return {"scope": "Post-hoc exact-address sensitivity. Replace missing slots only with earliest valid replay. All accepted states, source bytes, attempts, budgets and primary analysis are unchanged. No inference.",
            "primary_results_sha256": sha256(main_path.read_bytes()).hexdigest(),
            "recovered_positions": len(replacements), "replays": records,
            "metrics": {label: {a: run.counts(eligible, label, a) for a in run.ARMS}
                        for label in ("projected_state", "full_state")}}


if __name__ == "__main__":
    result = build()
    run.seal(run.HERE / "address_sensitivity.json", result)
    print(result["recovered_positions"], result["metrics"])
