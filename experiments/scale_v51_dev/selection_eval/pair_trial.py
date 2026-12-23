"""Fresh matched replay of every changed v50 pair, with only selection varied."""

from argparse import ArgumentParser
import importlib.util

from replay import HERE, AIR, EXP, read, sha, save


RUN = HERE / "pair_trial"
OUT = AIR.parent
ARMS = ["coverage", "new_pair"]
ENDPOINTS = ("C", "R")

engine_path = EXP / "scale_v48_dev/capability_trial/run.py"
spec = importlib.util.spec_from_file_location("v51_pair_replay_worker", engine_path)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)
worker.HERE, worker.ARMS = RUN, ARMS


def bound(path, lock):
    worker.require(sha(path) == read(lock)["files"][str(path.relative_to(EXP.parent))],
                   f"Frozen precedent changed: {path.name}")
    return read(path)


def prepare():
    report_path = HERE / "replay.json"
    report_lock = HERE / "replay.lock.json"
    worker.require(sha(report_path) == read(report_lock)["files"][str(report_path.relative_to(EXP))], "Pair replay changed")
    chosen = {r["task"]: r for r in read(report_path)["v50_airline"]["rows"] if r["changed"]}
    worker.require(len(chosen) == 3, "Development cohort changed")
    gen_lock = OUT / "generation_design.lock.json"
    score_lock = OUT / "score_design.lock.json"
    gen_rows = {(r["task"], r["endpoint"]): r for r in bound(OUT / "gen_index.json", gen_lock) if r["arm"] == "coverage"}
    judge_rows = {r["task"]: r for r in bound(OUT / "score_index.json", score_lock) if r["arm"] == "coverage"}
    support_path = AIR / "materials.json"
    worker.require(sha(support_path) == read(AIR / "delivery.lock.json")["files"]["materials.json"], "Source roles changed")
    materials = read(support_path)
    index, inputs = [], [report_lock, gen_lock, score_lock, AIR / "delivery.lock.json", engine_path]
    for task, row in sorted(chosen.items()):
        old_judge = OUT / "score_inputs" / f"{judge_rows[task]['score_id']}.json"
        bound(old_judge, score_lock)
        inputs.append(old_judge)
        for endpoint in ENDPOINTS:
            old = gen_rows[task, endpoint]
            path = OUT / "gen_inputs" / f"{old['gen_id']}.json"
            packet = bound(path, gen_lock)
            inputs.append(path)
            for arm, selection in zip(ARMS, ("coverage", "selected"), strict=True):
                pair = row[selection]["pair"]
                supports = [{**materials[task]["support"][slot], "id": f"example_{i}"} for i, slot in enumerate(pair, 1)]
                if arm == "coverage":
                    worker.require(supports == packet["support"], "Baseline did not reconstruct exactly")
                new = {**packet, "support": supports}
                identity = worker.engine.submit("gen", new)
                worker.preflight("gen", identity)
                index.append({"task": task, "endpoint": endpoint, "arm": arm, "pair": pair, "gen_id": identity,
                              "historical_score_id": judge_rows[task]["score_id"]})
    save(RUN / "protocol.json", {
        "scope": "All three task-wise Support pair differences in the v51 replay, from already exposed v50 development material.",
        "contrast": "Exact fresh v50 generic prompts on both arms. Only the two example traces change. Identical Query, judge, model and fit within original budgets. No reuse of original generation or judge outputs.",
        "caps": {"words": 120, "prompt_bytes": 160000, "attempts": 2, "workers": 6, "gen": 12, "score": 6},
        "analysis": "Direct C/R state, reference scope sensitivity, missing retained, per-case prediction changes, and archive-vs-fresh baseline drift. It does not measure held-out efficacy."
    })
    save(RUN / "index.json", index)
    worker.freeze("design", [HERE / "pair_trial.py", RUN / "index.json", RUN / "protocol.json", *inputs, *worker.prepared("gen")])
    print("Frozen", len(index), "generation slots", flush=True)


def generate():
    worker.verify("design")
    worker.engine.call_all("gen", 6)
    grouped = {}
    for row in read(RUN / "index.json"):
        key = row["task"], row["arm"]
        grouped.setdefault(key, {"task": key[0], "arm": key[1], "historical_score_id": row["historical_score_id"],
                                 "endpoint_generation": {}})["endpoint_generation"][row["endpoint"]] = row["gen_id"]
    results = []
    for r in grouped.values():
        original = read(OUT / "score_inputs" / f"{r['historical_score_id']}.json")
        rules, missing = [], {}
        for e, h in r["endpoint_generation"].items():
            out, why = worker.engine.outcome("gen", h)
            if out:
                worker.require(out["criteria"][0]["endpoint"] == e, "Rule endpoint mismatch")
                rules.append(out["criteria"][0])
            else:
                missing[e] = why
        ident = None
        if rules:
            endpoint_map = {x["endpoint"]: original["input"]["endpoints"][x["endpoint"]] for x in rules}
            request = {**original, "rubric": rules, "input": {**original["input"], "endpoints": endpoint_map}}
            ident = worker.engine.submit("score", request)
            worker.preflight("score", ident)
        results.append({**r, "score_id": ident, "missing_generation": missing})
    save(RUN / "score_index.json", results)
    worker.freeze("score_inputs", [RUN / "design.lock.json", RUN / "score_index.json",
                                   *worker.engine.stage_files("gen"), *worker.prepared("score")])


def score():
    worker.verify("score_inputs")
    worker.engine.call_all("score", 6)
    rows = []
    index = read(RUN / "score_index.json")
    for r in index:
        output, reason = worker.engine.outcome("score", r["score_id"])
        by_endpoint = {x["endpoint"]: x for x in output["judgments"]} if output else {}
        for endpoint in ENDPOINTS:
            result = by_endpoint.get(endpoint)
            rows.append({"task": r["task"], "arm": r["arm"], "endpoint": endpoint,
                         "state": result["state"] if result else None, "reason": result["reason"] if result else None,
                         "evidence": result["evidence"] if result else [],
                         "missing": None if result else r["missing_generation"].get(endpoint) or reason})
    worker.require(len(rows) == len({(r["task"], r["arm"], r["endpoint"]) for r in rows}) == 12, "Score grid mismatch")
    save(RUN / "predictions.json", rows)
    gen_input = read(RUN / "index.json")
    save(RUN / "costs.json", {"generation": worker.costs("gen", [(g["arm"], g["gen_id"]) for g in gen_input]),
                              "scoring": worker.costs("score", [(r["arm"], r["score_id"]) for r in index]),
                              "source_refetched_bytes": 0})
    worker.freeze("predictions", [RUN / "score_inputs.lock.json", RUN / "predictions.json", RUN / "costs.json",
                                  *worker.engine.stage_files("score")])


def analyze():
    worker.verify("predictions")
    lock = OUT / "analysis.lock.json"
    ref = {(r["task"], r["endpoint"]): r for r in bound(OUT / "transfer_results.json", lock)["rows"]}
    rows = []
    for r in read(RUN / "predictions.json"):
        expected = ref[r["task"], r["endpoint"]]
        rows.append({**r, "reference": expected["reference_state"], "strength": expected["strength"],
                     "historical_coverage": expected["predictions"]["coverage"]["state"]})
    counts = {}
    for scope in ("direct", "all"):
        counts[scope] = {}
        for arm in ARMS:
            current = [r for r in rows if r["arm"] == arm and (scope == "all" or r["strength"] == "direct")]
            positives = [r for r in current if r["reference"] == "violated"]
            nonviolations = [r for r in current if r["reference"] in ("satisfied", "not_applicable")]
            counts[scope][arm] = {
                "misses": [sum(r["state"] != "violated" for r in positives), len(positives)],
                "false_penalties": [sum(r["state"] == "violated" for r in nonviolations), len(nonviolations)],
                "missing": sum(r["state"] is None for r in current),
            }
    save(RUN / "results.json", {"scope": "Exposed changed-pair development replay", "counts": counts, "rows": rows})
    worker.freeze("analysis", [RUN / "predictions.lock.json", RUN / "results.json", lock])
    print(counts, flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("run", "verify"))
    stage = cli.parse_args().stage
    worker.activate()
    for name, fn in (("design", prepare), ("score_inputs", generate), ("predictions", score), ("analysis", analyze)):
        if stage == "verify" or (RUN / f"{name}.lock.json").exists():
            worker.verify(name)
        else:
            fn()
