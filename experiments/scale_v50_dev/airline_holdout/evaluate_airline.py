"""Run the registered four-arm held-out transfer by capability-separated stages."""

from argparse import ArgumentParser
import importlib.util
from pathlib import Path

from register import HERE, digest, read, require, save

EXP = HERE.parents[1]
OLD = EXP / "scale_v48_dev/capability_trial/run.py"
spec = importlib.util.spec_from_file_location("v50_frozen_tool_runner", OLD)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
PROTOCOL = read(HERE / "protocol.json")
ARMS = PROTOCOL["arms"]
ENDPOINTS = ("C", "R")
WORKERS = PROTOCOL["budgets"]["workers"]
base.HERE, base.ARMS = HERE, ARMS


def checked_local(lock):
    for name, expected in read(lock)["files"].items():
        path = (lock.parent / name).resolve()
        require(path.is_relative_to(HERE) and digest(path) == expected, f"Role delivery drift: {name}")


def ready_registration():
    checked_local(HERE / "registration.lock.json")
    obj = read(HERE / "registration.json")
    require(obj["method_protocol_sha256"] == digest(HERE / "protocol.json"), "Wrong registered method")
    return obj


def add(phase, request):
    # The worker measures the exact bytes it receives. Oversize jobs retain a position without an attempt.
    return base.engine.submit(phase, request)


def witness_index(choices):
    return [
        {"operation": row["operation"], "contrast": row["feature"], "category": row["subcategory"],
         "example_1_events": row["left"], "example_2_events": row["right"]}
        for row in choices["witnesses"]
    ]


def plan_generation():
    reg = ready_registration()
    here = HERE / "support_material"
    lock = here / "delivery.lock.json"
    checked_local(lock)
    cover = read(lock)
    require(cover["registration_sha256"] == digest(HERE / "registration.lock.json"), "Wrong Support delivery")
    for name, expected in cover["code_sha256"].items():
        require(digest(EXP / name) == expected, f"Support production dependency drift: {name}")
    materials = read(here / "materials.json")
    selection = read(here / "selection.json")
    require(set(materials) == set(selection["tasks"]) == set(reg["ordered_tasks"]), "Support roster has missing tasks")
    rows = []
    for task in reg["ordered_tasks"]:
        obj = materials[task]
        rule = selection["tasks"][task]
        require(rule["pairs_evaluated"] == 3 and len(obj["support"]) == 3, "Candidate capacity was not 3 choose 2")
        for arm in ARMS:
            pair = rule[arm if arm in ("random", "coverage") else "evidence"]
            require(len(pair) == len(set(pair)) == 2, "Invalid selected Support pair")
            support = [{**obj["support"][slot], "id": f"example_{i}"} for i, slot in enumerate(pair, 1)]
            for endpoint in ENDPOINTS:
                common = base.worker.GEN + " " + PROTOCOL["common_gen"]
                task_spec = obj["input"]
                packet = {
                    "instruction": common,
                    "input": {**task_spec, "endpoints": {endpoint: task_spec["endpoints"][endpoint]}},
                    "support": support,
                }
                if arm == "candidate":
                    packet["instruction"] += " " + PROTOCOL[f"candidate_{endpoint}"]
                    index = witness_index(rule)
                    if index:
                        packet["historical_contrast_index"] = index
                identity = add("gen", packet)
                rows.append({"task": task, "arm": arm, "endpoint": endpoint, "pair": pair, "gen_id": identity})
    path = HERE / "gen_index.json"
    save(path, rows)
    base.freeze("generation_design", [HERE / "registration.lock.json", HERE / "protocol.json", Path(__file__), OLD,
                                      lock, path, *base.prepared("gen")])
    print(f"Sealed {len(rows)} generation positions, {len(base.engine.documents('gen'))} unique eligible", flush=True)


def generate():
    base.verify("generation_design")
    base.engine.call_all("gen", WORKERS)
    data = []
    for r in read(HERE / "gen_index.json"):
        result, missing = base.engine.outcome("gen", r["gen_id"])
        rule = result["criteria"][0] if result else None
        require(rule is None or rule["endpoint"] == r["endpoint"], "Returned wrong criterion endpoint")
        data.append({**r, "rule": rule, "missing_reason": missing})
    path = HERE / "gen_status.json"
    save(path, data)
    base.freeze("generation_results", [HERE / "generation_design.lock.json", path, *base.engine.stage_files("gen")])
    print(f"Sealed {sum(r['rule'] is not None for r in data)}/{len(data)} generation positions", flush=True)


def reference_locks():
    locks = [HERE / "reader_a/reference.lock.json", HERE / "reader_b/delivery.lock.json"]
    for p in locks:
        checked_local(p)
        require(read(p)["registration_sha256"] == digest(HERE / "registration.lock.json"), "Wrong independent reference cohort")
    return locks


def plan_scoring():
    base.verify("generation_results")
    locks = reference_locks()  # Verify sealed file hashes without parsing the references.
    root = HERE / "query_material"
    seal = root / "material.lock.json"
    checked_local(seal)
    q = read(root / "manifest.json")
    require(q["registration_sha256"] == digest(HERE / "registration.lock.json"), "Wrong Query cohort")
    reg = ready_registration()
    sources = {r["task"]: r["roles"]["Q1"] for r in reg["tasks"]}
    queries = {r["task"]: r for r in q["rows"]}
    require(len(q["rows"]) == len(queries) == len(sources) == 18 and set(queries) == set(sources), "Query roster differs")
    support = read(HERE / "support_material/materials.json")
    gen = {(r["task"], r["arm"], r["endpoint"]): r for r in read(HERE / "gen_status.json")}
    rows, paths = [], []
    for task in reg["ordered_tasks"]:
        row = queries[task]
        path = (root / row["packet"]).resolve()
        key = (row["record_id"], row["visible_sha256"], row["policy_sha256"])
        require(key == tuple(sources[task][n] for n in ("record_id", "visible_sha256", "policy_sha256")), "Query role drifted")
        require(path.is_relative_to(root) and digest(path) == row["packet_sha256"], "Query material drifted")
        query = read(path)
        task_spec = {n: query[n] for n in ("objective", "policy", "endpoints")}
        require(task_spec == support[task]["input"] and query["view"]["id"] == "current", "Non-identical task policy or view")
        events = query["view"]["events"]
        require(len(events) == len({e[0] for e in events}) == sources[task]["events"], "Query citation grid changed")
        paths.append(path)
        for arm in ARMS:
            parts = {e: gen[task, arm, e] for e in ENDPOINTS}
            rubric = [r["rule"] for r in parts.values() if r["rule"] is not None]
            score_id = None
            if rubric:
                active = {r["endpoint"]: task_spec["endpoints"][r["endpoint"]] for r in rubric}
                packet = {"instruction": base.worker.JUDGE + " " + PROTOCOL["common_judge"],
                          "input": {**task_spec, "endpoints": active}, "rubric": rubric, "queries": [query["view"]]}
                score_id = add("score", packet)
            rows.append({"task": task, "arm": arm, "query": "Q1", "score_id": score_id,
                         "gen": {e: {"gen_id": parts[e]["gen_id"], "missing_reason": parts[e]["missing_reason"]} for e in ENDPOINTS}})
    path = HERE / "score_index.json"
    save(path, rows)
    base.freeze("score_design", [HERE / "generation_results.lock.json", seal, path, *locks, *paths, *base.prepared("score")])
    print(f"Sealed {len(rows)} logical positions and {len(base.engine.documents('score'))} unique eligible score inputs", flush=True)


def score():
    base.verify("score_design")
    base.engine.call_all("score", WORKERS)
    index = read(HERE / "score_index.json")
    rows = []
    for slot in index:
        output, failure = base.engine.outcome("score", slot["score_id"])
        judgments = {r["endpoint"]: r for r in output["judgments"]} if output else {}
        for endpoint in ENDPOINTS:
            j = judgments.get(endpoint)
            source = slot["gen"][endpoint]
            row = {k: v for k, v in slot.items() if k != "gen"}
            row.update(endpoint=endpoint, gen_id=source["gen_id"], state=j["state"] if j else None,
                       reason=j["reason"] if j else None, evidence=j["evidence"] if j else [],
                       missing_reason=None if j else source["missing_reason"] or failure)
            require(j or row["missing_reason"], "An expected position vanished")
            rows.append(row)
    require(len(rows) == len({(r["task"], r["arm"], r["endpoint"]) for r in rows}) == 144, "Prediction grid differs")
    paths = [HERE / "predictions.json", HERE / "costs.json"]
    save(paths[0], rows)
    gen_rows = read(HERE / "gen_index.json")
    costs = {"generation": base.costs("gen", [(r["arm"], r["gen_id"]) for r in gen_rows]),
             "score": base.costs("score", [(r["arm"], r["score_id"]) for r in index]),
             "support_processing": read(HERE / "support_material/costs.json")}
    q_sources = read(HERE / "query_material/manifest.json")
    costs["query_material"] = q_sources.get("processing_costs", q_sources.get("source_costs", {}))
    save(paths[1], costs)
    base.freeze("predictions", [HERE / "score_design.lock.json", *paths, *base.engine.stage_files("score")])
    print("Predictions sealed", len(rows), "technical missing", sum(r["state"] is None for r in rows), flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("prepare", "gen", "score", "verify"))
    stage = cli.parse_args().stage
    base.activate()
    stages = (("generation_design", plan_generation), ("generation_results", generate),
              ("score_design", plan_scoring), ("predictions", score))
    chosen = stages[:1] if stage == "prepare" else stages[:2] if stage == "gen" else stages
    for name, action in chosen:
        if stage == "verify" or (HERE / f"{name}.lock.json").is_file():
            base.verify(name)
        else:
            action()
