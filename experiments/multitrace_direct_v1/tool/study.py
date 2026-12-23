#!/usr/bin/env python3
"""Prepare, run and audit the retrospective blinded direct tool baseline."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FORMAL = REPO / "experiments/formal_v1/tool"
ENGINE = REPO / "experiments/scale_v1"
PROTOCOL = HERE / "protocol.json"
DESIGN = HERE / "design.lock.json"
PREDICTIONS = HERE / "predictions.lock.json"
MATERIAL_LOCK = "4efc466770dd381699f49f5e14c60bd58defa851e52338e157f88663b48ef3d1"
SOURCE_SCORE_LOCK = "821332cf4ff3e12c1726a1500b73370caccb314f2775a0c268c4e59b662de76c"
WORKER_FILES = {
    "run_study.py": "c13713c1428e42b07a676e4279b57a604d6d2308abf64fc33c9bc73e3d9b74d5",
    "study_io.py": "3de7e9037894d11e6165c5f8de3f5c20bb56add68595d1e0cbd320c293d9342c",
    "select_pairs.py": "c29fdd65e42fbf6ac5c3575f85116fd9825eb6a59d8b0680ba941ff83e5c3a88",
}
REFERENCE_LOCKS = {
    "reference/study/reference.lock.json": ("40229930a163c5bea7a977715269fd3fd406bbf4ae1c7b6107b2c0c254ba5cb9", "reference/study/labels.json"),
    "study/predictions.lock.json": ("e8b7b611c581a3091709d65b1df7f3234f315cb10dfdcc137fe38466153946fe", "study/predictions.json"),
}
RANKS = 8
ENDPOINTS = ("C", "R")
ARMS = ("direct", "coverage", "route_evidence")
OLD = "Judge the supplied execution under each frozen rule. Only use its rule, available task specification and included evidence."
NEW = "Judge the supplied execution for each named endpoint. Use only the available task specification, governing policy and included evidence."


def digest(raw):
    return sha256(raw).hexdigest()


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def checked(path, expected=None):
    data = path.read_bytes()
    if expected is not None and digest(data) != expected:
        raise ValueError(f"Frozen source changed: {path.name}")
    return json.loads(data)


def save(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Won't replace changed frozen artifact: {path.name}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(data)


def rel(path):
    return path.relative_to(REPO).as_posix()


def seal(path, inputs):
    files = {rel(p): digest(p.read_bytes()) for p in sorted(set(inputs))}
    save(path, {"files": files})
    return digest(path.read_bytes())


def verify(path):
    for name, h in checked(path)["files"].items():
        target = (REPO / name).resolve()
        if not target.is_relative_to(REPO) or rel(target) != name or digest(target.read_bytes()) != h:
            raise ValueError(f"Seal mismatch: {target.name}")


def load_worker():
    for name, h in WORKER_FILES.items():
        if digest((ENGINE / name).read_bytes()) != h:
            raise ValueError("Historical worker source changed")
    sys.path.insert(0, str(ENGINE))
    try:
        module = runpy.run_path(str(ENGINE / "run_study.py"))
    finally:
        sys.path.pop(0)
    if module["MODEL"] != checked(PROTOCOL)["budget"]["model"]:
        raise ValueError("Historical worker model differs")
    return module


def wire(packet):
    return packet["instruction"] + "\n<protocol_data>\n" + packed({k: v for k, v in packet.items() if k != "instruction"}) + "\n</protocol_data>"


def prepare():
    worker = load_worker()
    mlock = FORMAL / "materials/materials.lock.json"
    eval_lock = FORMAL / "study/evaluation_inputs.lock.json"
    material = checked(mlock, MATERIAL_LOCK)["files"]
    score_files = checked(eval_lock, SOURCE_SCORE_LOCK)["files"]
    index_path = FORMAL / "materials/role_index.json"
    tasks = checked(index_path, material["role_index.json"])["tasks"][:RANKS]
    if [t["rank"] for t in tasks] != list(range(1, RANKS + 1)):
        raise ValueError("Frozen rank order changed")
    sindex = FORMAL / "study/score_index.json"
    historical = {(r["task"], r["query"]): r for r in checked(sindex, score_files[rel(sindex)]) if r["arm"] == "coverage"}
    rows, files = [], [PROTOCOL, Path(__file__).resolve(), mlock, eval_lock, index_path, sindex, *(ENGINE / name for name in WORKER_FILES)]
    for task in tasks:
        if task["source_task"].split("-")[1] not in {"airline", "retail"} or len(task["reference"]) != 2:
            raise ValueError("Unexpected task scope or independent Query count")
        alias = task["task_alias"]
        for slot in task["reference"]:
            query = slot["blind_query_alias"]
            old = historical[(alias, query)]
            path = FORMAL / "study/score_inputs" / (old["score_id"] + ".json")
            original = checked(path, score_files[rel(path)])
            if (set(original) != {"instruction", "input", "queries", "rubric"} or original["instruction"] != worker["JUDGE"]
                    or worker["JUDGE"].count(OLD) != 1 or len(original["queries"]) != 1
                    or set(original["input"]["endpoints"]) != set(ENDPOINTS)
                    or original["queries"][0]["id"] != "current"):
                raise ValueError("Unexpected historical prompt or endpoint grid")
            source_ref = FORMAL / "materials" / slot["path"]
            if material[slot["path"]] != slot["sha256"]:
                raise ValueError("Query role and material commitments disagree")
            ref = checked(source_ref, slot["sha256"])
            events = []
            for pos, event in enumerate(ref["query"]["events"], 1):
                body = {k: v for k, v in event.items() if k not in ("id", "role")}
                event_id = f"v{pos:03}"
                if old["event_lookup"][event_id] != event["id"]:
                    raise ValueError("Query event source identity changed")
                events.append([event_id, event["role"], body["text"] if set(body) == {"text"} else packed(body)])
            if (original["queries"][0]["events"] != events or len(events) != len(old["event_lookup"])
                    or original["input"]["policy"] != ref["policy"] or original["input"]["endpoints"] != ref["endpoints"]):
                raise ValueError("Historical scoring material differs from independent Query archive")
            packet = {k: v for k, v in original.items() if k != "rubric"}
            packet["instruction"] = original["instruction"].replace(OLD, NEW)
            h = digest(packed(packet).encode())
            size = len(wire(packet).encode())
            if size > checked(PROTOCOL)["budget"]["prompt_utf8_bytes"]:
                raise ValueError("Frozen pilot input exceeds the common budget")
            output = HERE / "score_inputs" / (h + ".json")
            save(output, packet)
            files.extend((path, source_ref, output))
            rows.append({"rank": task["rank"], "task": alias, "family": task["family"], "query": query,
                         "key": h, "historical_coverage_score_id": old["score_id"], "source_query_sha256": slot["sha256"],
                         "wire_bytes": size, "wire_sha256": digest(wire(packet).encode()), "event_lookup": old["event_lookup"]})
    if len(rows) != RANKS * 2 or len({x["key"] for x in rows}) != len(rows):
        raise ValueError("Frozen scope, role or duplicate mismatch")
    roster = HERE / "score_plan.json"
    save(roster, {"rows": rows})
    return seal(DESIGN, [*files, roster])


def run(workers):
    verify(DESIGN)
    if PREDICTIONS.exists():
        verify(PREDICTIONS)
        return
    plan = checked(HERE / "score_plan.json")["rows"]
    worker = load_worker()
    api = worker["call_job"]
    api.__globals__["jdir"] = lambda _: HERE
    os.environ["SCALE_JOB_WORK"] = str(HERE / "workers")
    print("launched score requests", len(plan), "workers", workers, flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(api, ("tool", "score", row["key"])) for row in plan]
        for i, future in enumerate(as_completed(jobs), 1):
            print("score", i, future.result(), flush=True)
    rows, files = [], [DESIGN]
    for entry in plan:
        h = entry["key"]
        input_path = HERE / "score_inputs" / (h + ".json")
        packet = checked(input_path)
        output_path = HERE / "score_outputs" / (h + ".json")
        attempts = sorted((HERE / "attempts/score" / h).glob("[12].json"))
        files.extend(attempts)
        common = {k: entry[k] for k in ("rank", "task", "family", "query", "key")}
        if output_path.is_file():
            record = checked(output_path)
            judged = worker["checked_obj"](record["raw"], "score", packet)
            if record["packet_sha256"] != h or record["tool_events"] or judged != record["output"] or not record["usage"]:
                raise ValueError("Historical worker output binding changed")
            files.append(output_path)
            for outcome in judged["judgments"]:
                rows.append({**common, "endpoint": outcome["endpoint"], "state": outcome["state"], "reason": outcome["reason"],
                             "source_event_ids": [entry["event_lookup"][value] for value in outcome["evidence"]], "missing_reason": None})
        else:
            if len(attempts) != 2:
                raise ValueError("Unattempted request cannot be sealed as technical missing")
            statuses = [checked(path)["status"] for path in attempts]
            if statuses != ["failed", "failed"]:
                raise ValueError("Recorded statuses require an output")
            rows.extend({**common, "endpoint": endpoint, "state": None, "reason": None, "source_event_ids": [],
                         "missing_reason": "attempts_exhausted"} for endpoint in ENDPOINTS)
    if len(rows) != RANKS * 2 * len(ENDPOINTS):
        raise ValueError("Prediction denominator changed")
    out = HERE / "predictions.json"
    save(out, {"rows": rows})
    print("prediction lock", seal(PREDICTIONS, [*files, out]), "observed", sum(r["state"] is not None for r in rows), flush=True)


def finish():
    verify(DESIGN)
    verify(PREDICTIONS)
    old_tables, sources = [], [PREDICTIONS]
    for lock_path, (lock_sha, data_path) in REFERENCE_LOCKS.items():
        lock, data = FORMAL / lock_path, FORMAL / data_path
        table = checked(data, checked(lock, lock_sha)["files"][rel(data)])
        old_tables.append(table["rows"])
        sources.extend((lock, data))
    key = lambda row: (row["task"], row["query"], row["endpoint"])
    refs = {key(r): r["state"] for r in old_tables[0]}
    old = {(r["arm"], key(r)): r["state"] for r in old_tables[1]}
    rows = []
    for entry in checked(HERE / "predictions.json")["rows"]:
        ident = key(entry)
        rows.append({**{k: entry[k] for k in ("rank", "task", "family", "query", "endpoint")}, "reference": refs[ident],
                     "direct": entry["state"], "coverage": old["coverage", ident], "route_evidence": old["route_evidence", ident]})
    def metric(subset, arm):
        ref = Counter(row["reference"] for row in subset)
        return {"planned": len(subset), "reference": {str(key): count for key, count in ref.items()},
                "observed": sum(row[arm] is not None for row in subset), "technical_missing": sum(row[arm] is None for row in subset),
                "predicted_unknown": sum(row[arm] == "unknown" for row in subset),
                "violations_missed": sum(row["reference"] == "violated" and row[arm] != "violated" for row in subset),
                "false_penalty_satisfied": sum(row["reference"] == "satisfied" and row[arm] == "violated" for row in subset),
                "false_penalty_not_applicable": sum(row["reference"] == "not_applicable" and row[arm] == "violated" for row in subset),
                "determinates_exact": sum(row["reference"] in {"satisfied", "violated", "not_applicable"} and row[arm] == row["reference"] for row in subset),
                "determinate_total": sum(ref[state] for state in ("satisfied", "violated", "not_applicable"))}
    by_group = {group: [r for r in rows if group == "all" or r["endpoint"] == group] for group in ("all", *ENDPOINTS)}
    summary = {group: {arm: metric(data, arm) for arm in ARMS} for group, data in by_group.items()}
    comparisons = {}
    for other in ARMS[1:]:
        comparisons[other] = dict(Counter("direct_only_correct" if r["direct"] == r["reference"] else "older_only_correct" if r[other] == r["reference"] else "both_wrong"
                                          for r in rows if r["reference"] in {"satisfied", "violated", "not_applicable"} and r["direct"] != r[other]))
        comparisons[other]["same_predicted_state"] = sum(r["direct"] == r[other] for r in rows)
    results = HERE / "results.json"
    save(results, {"summary": summary, "paired_disagreement": comparisons, "rows": rows})
    print("results lock", seal(HERE / "results.lock.json", [*sources, results]), json.dumps(summary["all"]), flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "run", "finish", "all"))
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    if args.phase in {"prepare", "all"}:
        print("frozen design", prepare(), flush=True)
    if args.phase in {"run", "all"}:
        run(args.workers)
    if args.phase in {"finish", "all"}:
        finish()


if __name__ == "__main__":
    main()
