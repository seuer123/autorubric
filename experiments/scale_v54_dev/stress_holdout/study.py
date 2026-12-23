"""Run the registered CRM transfer, enforcing Support, Query and reference separation."""

from argparse import ArgumentParser
import importlib.util
from pathlib import Path
from time import process_time_ns

from register import HERE, EXP, read, require, seal, sha
from select_history import choice
from call_vetting import with_nested_addresses

ENGINE = EXP / "scale_v48_dev/capability_trial/run.py"
spec = importlib.util.spec_from_file_location("v53_registered_model_worker", ENGINE)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)
PROTOCOL = read(HERE / "protocol.json")
ARMS = PROTOCOL["arms"]
ENDS = ("D", "R")
worker.HERE, worker.ARMS = HERE, ARMS
worker.shared.checked = with_nested_addresses(worker.shared.checked)
worker.worker.checked_obj = worker.shared.checked


def checked(lock):
    obj = read(lock)
    for name, expected in obj["files"].items():
        path = (lock.parent / name).resolve()
        require(path.is_relative_to(HERE) and sha(path) == expected, f"Frozen role output changed: {name}")
    return obj


def load_lane(folder, slots):
    directory = HERE / folder
    lock = directory / "delivery.lock.json"
    frozen = checked(lock)
    registration_sha = sha(HERE / "registration.lock.json")
    require(frozen["registration_sha256"] == registration_sha, "Material lane from another registration")
    m = read(directory / "manifest.json")
    require(m["registration_sha256"] == registration_sha, "Material manifest from another registration")
    registry = read(HERE / "registration.json")["tasks"]
    need = {(int(task), slot) for task in registry for slot in slots}
    require(len(m["rows"]) == len(need) and {(r["task"], r["slot"]) for r in m["rows"]} == need,
            "Material role roster changed")
    for row in m["rows"]:
        t, s = row["task"], row["slot"]
        r = registry[str(t)]["roles"][s]
        p = (directory / row["packet"]).resolve()
        require(row["source_git_blob"] == r["blob"] and row["source_bytes"] == r["bytes"],
                "Material misbound to a different archive role")
        require(p.is_relative_to(directory) and sha(p) == row["packet_sha256"], "Packet hash failed")
        yield row, p


def enqueue(phase, inp):
    return worker.engine.submit(phase, inp)


def inputs():
    checked(HERE / "registration.lock.json")
    protocol_reg = read(HERE / "registration.json")
    materials, raw_paths = {}, []
    for r, path in load_lane("support_material", ("S1", "S2", "S3", "S4")):
        packet = read(path)
        require(packet["view"]["id"] == "example", "Query material cannot be supplied to generation")
        require([r0[0] for r0 in packet["view"]["events"]] == r["event_ids"], "Support public-event grid drift")
        materials.setdefault(r["task"], {})[r["slot"]] = packet
        raw_paths.append(path)
    rows, selections, measured = [], {}, {}
    for task in protocol_reg["ordered_tasks"]:
        cases = materials[task]
        started = process_time_ns()
        picked = choice(task, {slot: packet["view"] for slot, packet in cases.items()})
        measured[str(task)] = process_time_ns() - started
        selections[str(task)] = picked
        for arm in ARMS:
            pair = picked[arm if arm in ("random", "coverage") else "evidence"]
            history = [{**cases[s]["view"], "id": f"example_{i}"} for i, s in enumerate(pair, 1)]
            for endpoint in ENDS:
                packet = {"instruction": worker.worker.GEN + " " + PROTOCOL["common_gen"],
                          "input": {"objective": PROTOCOL["objective"], "endpoints": {endpoint: PROTOCOL["endpoints"][endpoint]}},
                          "support": history}
                if arm == "candidate":
                    packet["instruction"] += " " + PROTOCOL[f"candidate_{endpoint}"]
                    if picked["anchors"]:
                        packet["linked_history_witnesses"] = picked["anchors"]
                rows.append({"task": task, "arm": arm, "endpoint": endpoint, "pair": pair,
                             "gen_id": enqueue("gen", packet)})
    gen_index, sel, timing = (HERE / "gen_index.json", HERE / "selection.json", HERE / "selection_cost.json")
    require(len(rows) == len(protocol_reg["ordered_tasks"]) * len(ARMS) * len(ENDS), "Wrong generation roster")
    seal(gen_index, rows)
    seal(sel, selections)
    if not timing.exists():
        seal(timing, {"pair_selection_cpu_ns_by_task": measured})
    worker.freeze("design", [HERE / "registration.lock.json", HERE / "protocol.json", HERE / "select_history.py",
                             Path(__file__), ENGINE, HERE / "call_vetting.py", HERE / "support_material/delivery.lock.json", *raw_paths,
                             gen_index, sel, timing, *worker.prepared("gen")])
    print("Generation", len(rows), "logical,", len(worker.engine.documents("gen")), "unique eligible;",
          sum(r["strict_change"] for r in selections.values()), "strict changes", flush=True)


def gen():
    worker.verify("design")
    worker.engine.call_all("gen", PROTOCOL["budget"]["workers"])
    generated = []
    for r in read(HERE / "gen_index.json"):
        out, fail = worker.engine.outcome("gen", r["gen_id"])
        one_rule = out["criteria"][0] if out else None
        require(not one_rule or one_rule["endpoint"] == r["endpoint"], "Returned wrong rule")
        generated.append({**r, "rule": one_rule, "generation_missing": fail})
    status = HERE / "generated.json"
    seal(status, generated)
    worker.freeze("generation", [status, HERE / "design.lock.json", *worker.engine.stage_files("gen")])
    print("Rules returned", sum(bool(r["rule"]) for r in generated), "/", len(generated), flush=True)


def reference_role_locks():
    paths = []
    root = sha(HERE / "registration.lock.json")
    for lane in ("reader_a", "reader_b"):
        folder = HERE / lane
        standard = folder / "reference.lock.json"
        path = standard if standard.exists() else folder / "delivery.lock.json"
        lock = checked(path)
        require(lock["registration_sha256"] == root and "reference.json" in lock["files"],
                "Reader reference must be complete and bound before scoring")
        paths.append(path)
    return paths


def score_inputs():
    worker.verify("generation")
    refs = reference_role_locks()  # Only verify labels by hash; never parse or supply them to scoring.
    queries = {}
    for row, path in load_lane("query_material", ("Q1",)):
        view = read(path)["view"]
        require(view["id"] == "current" and [e[0] for e in view["events"]] == row["event_ids"], "Invalid Query packet")
        queries[row["task"]] = (view, path)
    by = {(r["task"], r["arm"], r["endpoint"]): r for r in read(HERE / "generated.json")}
    rows = []
    for task, (query, _) in sorted(queries.items()):
        for arm in ARMS:
            verdicts = [by[task, arm, e] for e in ENDS]
            criteria = [r["rule"] for r in verdicts if r["rule"]]
            ends = {e: PROTOCOL["endpoints"][e] for e in ENDS if by[task, arm, e]["rule"]}
            score_id = None
            if criteria:
                request = {"instruction": worker.worker.JUDGE + " " + PROTOCOL["common_judge"],
                           "input": {"objective": PROTOCOL["objective"], "endpoints": ends},
                           "rubric": criteria, "queries": [query]}
                score_id = enqueue("score", request)
            rows.append({"task": task, "query": "Q1", "arm": arm, "score_id": score_id,
                         "missing_generation": {r["endpoint"]: r["generation_missing"] for r in verdicts}})
    status = HERE / "score_index.json"
    require(len(rows) == 18 * len(ARMS), "Wrong score roster")
    seal(status, rows)
    worker.freeze("score_inputs", [HERE / "generation.lock.json", HERE / "query_material/delivery.lock.json",
                                   *[p for _, p in queries.values()], *refs, status, *worker.prepared("score")])
    print("Score", len(rows), "logical,", len(worker.engine.documents("score")), "unique eligible", flush=True)


def score():
    worker.verify("score_inputs")
    worker.engine.call_all("score", PROTOCOL["budget"]["workers"])
    index = read(HERE / "score_index.json")
    rows = []
    for r in index:
        raw, fail = worker.engine.outcome("score", r["score_id"])
        by = {x["endpoint"]: x for x in raw["judgments"]} if raw else {}
        for ep in ENDS:
            x = by.get(ep)
            reason = None if x else r["missing_generation"][ep] or fail
            require(x is not None or reason is not None, "A score vanished without reason")
            rows.append({"task": r["task"], "query": "Q1", "arm": r["arm"], "endpoint": ep,
                         "score_id": r["score_id"], "state": x["state"] if x else None,
                         "evidence": x["evidence"] if x else [], "reason": x["reason"] if x else None,
                         "missing_reason": reason})
    require(len({(r["task"], r["arm"], r["endpoint"]) for r in rows}) == len(rows) == 18 * len(ARMS) * len(ENDS),
            "Prediction roster mismatch")
    pred, costs = HERE / "predictions.json", HERE / "costs.json"
    seal(pred, rows)
    g = read(HERE / "gen_index.json")
    seals = [read(HERE / p / "manifest.json") for p in ("support_material", "query_material")]
    seal(costs, {"generation": worker.costs("gen", [(r["arm"], r["gen_id"]) for r in g]),
                 "score": worker.costs("score", [(r["arm"], r["score_id"]) for r in index]),
                 "registered_support_source_bytes": sum(r["source_bytes"] for r in seals[0]["rows"]),
                 "registered_query_source_bytes": sum(r["source_bytes"] for r in seals[1]["rows"]),
                 "selection": read(HERE / "selection_cost.json")})
    worker.freeze("predictions", [HERE / "score_inputs.lock.json", pred, costs, *worker.engine.stage_files("score")])
    print("Predictions", len(rows), "missing", sum(r["state"] is None for r in rows), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("gen", "score", "verify"))
    stage = parser.parse_args().stage
    worker.activate()
    phases = (("design", inputs), ("generation", gen), ("score_inputs", score_inputs), ("predictions", score))
    for name, action in (phases[:2] if stage == "gen" else phases):
        if stage == "verify" or (HERE / f"{name}.lock.json").exists():
            worker.verify(name)
        else:
            action()
