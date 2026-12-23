"""Check an exact-quote formatting sensitivity without changing the frozen probe."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

import requirements_probe as probe


BASE = probe.HOME
HERE = probe.HERE / "catalog_format_sensitivity"


def recover(job):
    key = job["key"]
    if (BASE / "gen_outputs" / f"{key}.json").exists():
        return None
    packet = probe.read(BASE / "gen_inputs" / f"{key}.json")
    for path in sorted((BASE / "attempts/gen" / key).glob("[12].json")):
        trial = probe.read(path)
        if trial.get("error") != "Invalid citation format" or trial.get("tool_events") or not trial.get("usage"):
            continue
        obj = probe.parse(trial["raw_answer"])
        edited = 0
        for row in obj["requirements"]:
            for cite in row["source_refs"]:
                quote = cite["quote"]
                material = packet["evidence"].get(cite["address"])
                if not material or not isinstance(quote, str) or not any(quote in part for part in material["text"]):
                    break
                if len(quote) > 100:
                    cite["quote"] = quote[:100]
                    edited += 1
        if not edited:
            continue
        try:
            checked = probe.check(json.dumps(obj), "gen", packet)
        except (TypeError, ValueError, KeyError):
            continue
        return {"task": job["task"], "original_attempt": int(path.stem), "original_attempt_sha256": probe.digest(path),
                "overlong_exact_quotes_shortened": edited, **checked}
    return None


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("run", "verify"))
    args = p.parse_args()
    assert (BASE / "results.json").is_file(), "Wait for the frozen probe to finish"
    catalogs = [v for row in probe.read(BASE / "catalog_plan.json") if (v := recover(row)) is not None]
    probe.HOME = HERE
    by_task = {row["task"]: probe.source(row["task"]) for row in catalogs}
    requests = [{"task": row["task"], "slot": slot,
                  **probe.register(probe.track_input(slot, view, row["requirements"]))}
                for row in catalogs for slot, view in by_task[row["task"]][0].items()]
    probe.seal(HERE / "plan.json", {"strict_results_sha256": probe.digest(BASE / "results.json"),
               "sensitivity_program_sha256": probe.digest(Path(__file__)),
               "recovered_catalogs": catalogs, "requests": requests})
    if args.stage == "run":
        assert not (HERE / "results.json").exists()
        probe.submit(requests)
    tracks = {r["task"]: {j["slot"]: probe.output(j) for j in requests if j["task"] == r["task"]} for r in catalogs}
    usage = Counter()
    costs = sorted((HERE / "attempts/gen").rglob("[12].json"))
    for p in costs:
        usage.update(probe.read(p).get("usage", {}))
    result = {"scope": "Only catalogs absent from the frozen probe, first valid exact-format replay, no new catalog inference. Reported separate development results.",
              "tasks": {t: probe.selection(by_task[t][1], r) for t, r in tracks.items() if all(r.values())},
              "track_outputs": tracks, "unique_requests": len({r["key"] for r in requests}),
              "attempts": len(costs), "usage": dict(usage)}
    probe.seal(HERE / "results.json", result)
    print({"recovered_catalogs": [r["task"] for r in catalogs], "record_count": sum(len(v) for v in tracks.values()),
           "attempts": len(costs)}, flush=True)


if __name__ == "__main__":
    main()
