#!/usr/bin/env python3
"""Enumerate the original 47 tool tasks and reuse separately sealed pilot results."""

from argparse import ArgumentParser
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
PILOT = HERE.parent
SOURCE = PILOT / "study.py"
PILOT_SHA = "b4e0c6cdf0bf88a80c727e4c58b1a5f69cc66faba1a71b6d9fc9168697ecd16e"


def materialize():
    base = runpy.run_path(str(SOURCE))
    verify, checked, digest = (base[key] for key in ("verify", "checked", "digest"))
    save, packed, wire, rel = (base[key] for key in ("save", "packed", "wire", "rel"))
    pilot_design, pilot_prediction = PILOT / "design.lock.json", PILOT / "predictions.lock.json"
    if digest(pilot_design.read_bytes()) != PILOT_SHA:
        raise ValueError("Pilot design differs from the published seal")
    verify(pilot_design)
    verify(pilot_prediction)
    worker = base["load_worker"]()
    material_root = base["FORMAL"] / "materials"
    material_lock = material_root / "materials.lock.json"
    score_root = base["FORMAL"] / "study"
    evaluation_lock = score_root / "evaluation_inputs.lock.json"
    material = checked(material_lock, base["MATERIAL_LOCK"])["files"]
    score_files = checked(evaluation_lock, base["SOURCE_SCORE_LOCK"])["files"]
    roles_path = material_root / "role_index.json"
    tasks = checked(roles_path, material["role_index.json"])["tasks"]
    if [r["rank"] for r in tasks] != list(range(1, 48)):
        raise ValueError("Expected all 47 frozen rank positions")
    score_path = score_root / "score_index.json"
    old_grid = {(r["task"], r["query"]): r for r in checked(score_path, score_files[rel(score_path)]) if r["arm"] == "coverage"}
    inherited = {r["key"]: r for r in checked(PILOT / "score_plan.json")["rows"]}
    if len(inherited) != 16:
        raise ValueError("Unexpected pilot Query count")
    protocol = HERE / "protocol.json"
    if checked(protocol)["budget"] != checked(PILOT / "protocol.json")["budget"]:
        raise ValueError("Full study altered shared model budget")
    rows, files = [], [SOURCE, Path(__file__).resolve(), protocol, pilot_design, pilot_prediction,
                        material_lock, evaluation_lock, roles_path, score_path, PILOT / "score_plan.json"]
    for task in tasks:
        task_id = task["task_alias"]
        if task["source_task"].split("-")[1] not in {"airline", "retail"} or len(task["reference"]) != 2:
            raise ValueError("Frozen scope or Query independence changed")
        generation = material_root / task["generation"]["path"]
        if material[task["generation"]["path"]] != task["generation"]["sha256"]:
            raise ValueError("Baseline task context commitment differs")
        source = checked(generation, task["generation"]["sha256"])
        task_context = {k: source[k] for k in ("objective", "policy", "endpoints")}
        files.append(generation)
        for slot in task["reference"]:
            query_id = slot["blind_query_alias"]
            old = old_grid[(task_id, query_id)]
            ref_path = material_root / slot["path"]
            if slot["sha256"] != material[slot["path"]]:
                raise ValueError("Independent Query hash differs")
            ref = checked(ref_path, slot["sha256"])
            if any(ref[k] != task_context[k] for k in ("policy", "endpoints")):
                raise ValueError("Independent Query policy or endpoint mismatch")
            events = []
            for pos, event in enumerate(ref["query"]["events"], 1):
                event_id = f"v{pos:03}"
                if old["event_lookup"][event_id] != event["id"]:
                    raise ValueError("Original Query projection is out of scope")
                body = {k: v for k, v in event.items() if k not in ("id", "role")}
                events.append([event_id, event["role"], body["text"] if set(body) == {"text"} else packed(body)])
            if len(events) != len(old["event_lookup"]):
                raise ValueError("Original Query event denominator changed")
            packet = {"instruction": worker["JUDGE"].replace(base["OLD"], base["NEW"]),
                      "input": task_context, "queries": [{"id": "current", "events": events}]}
            old_score = old["score_id"]
            if old_score is not None:
                prior_path = score_root / "score_inputs" / (old_score + ".json")
                previous = checked(prior_path, score_files[rel(prior_path)])
                expected = {**packet, "instruction": worker["JUDGE"]}
                if expected != {k: v for k, v in previous.items() if k != "rubric"}:
                    raise ValueError("Prior coverage input differs from rederived task or Query")
                files.append(prior_path)
            key = digest(packed(packet).encode())
            wire_bytes = wire(packet).encode()
            if len(wire_bytes) > 160000:
                raise ValueError("Direct input exceeds the shared budget")
            output = HERE / "score_inputs" / (key + ".json")
            save(output, packet)
            files.extend((ref_path, output))
            row = {"rank": task["rank"], "task": task_id, "family": task["family"], "query": query_id, "key": key,
                   "historical_coverage_score_id": old_score, "source_query_sha256": slot["sha256"], "wire_bytes": len(wire_bytes),
                   "wire_sha256": digest(wire_bytes), "event_lookup": old["event_lookup"]}
            if task["rank"] <= 8:
                if inherited.pop(key, None) != row:
                    raise ValueError("Pilot input or row differs from the full enumeration")
                cached = PILOT / "score_outputs" / (key + ".json")
                pilot_attempts = sorted((PILOT / "attempts/score" / key).glob("[12].json"))
                for item in [*pilot_attempts, *([cached] if cached.is_file() else [])]:
                    path = HERE / item.relative_to(PILOT)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    content = item.read_bytes()
                    if path.is_file() and path.read_bytes() != content:
                        raise ValueError("Inherited pilot execution artifacts were changed")
                    if not path.exists():
                        with path.open("xb") as file:
                            file.write(content)
                    files.extend((item, path))
                row["inherited_from_pilot"] = True
            else:
                row["inherited_from_pilot"] = False
            rows.append(row)
    if len(rows) != 94 or len({x["key"] for x in rows}) != 94 or inherited:
        raise ValueError("Full enrollment, independence or reuse failed")
    plan = HERE / "score_plan.json"
    save(plan, {"rows": rows})
    h = base["seal"](HERE / "design.lock.json", [*files, plan])
    print("full design", h, "94 logical Query jobs, 16 inherited, 78 new", flush=True)
    return base


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    base = materialize()
    if not args.prepare_only:
        dispatch = base["run"].__globals__
        dispatch.update(HERE=HERE, PROTOCOL=HERE / "protocol.json", DESIGN=HERE / "design.lock.json",
                        PREDICTIONS=HERE / "predictions.lock.json", RANKS=47)
        base["run"](args.workers)
        base["finish"]()


if __name__ == "__main__":
    main()
