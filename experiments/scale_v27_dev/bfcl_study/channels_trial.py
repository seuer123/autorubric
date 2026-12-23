"""Compare one separately registered marginal-channel selector on the seven primary tasks."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import os

import trial as main

MAIN = main.HERE
RUN = MAIN.parent / "bfcl_channels_study"
SELECTION = MAIN.parent / "bfcl_channels"
ARMS = ("channel_generic", "channel_semantic")
CONTROLS = ("coverage", "coverage_semantic", "marginal_generic", "marginal_semantic")
PROTOCOL = {
    "scope": "Secondary development experiment fixed before reading primary model outcomes. Use all seven frozen v27 primary tasks, regardless of whether their pair changes. Leave the preregistered v27 strict selector intact.",
    "selection": "An independently predeclared Support-only selector, then k=2. Provider/model identities, eligibility, material and selection source are the same as v27 primary.",
    "writing": "Reuse the complete primary generic or semantic writing condition, replacing only the pair. Inherit exact earlier terminal generation and scoring receipts when their packets match.",
    "comparison": "Compare both channel arms with their corresponding coverage and strict marginal arms separately, report task-weighted paired differences, exact counts, direct references, missingness and actual incremental usage.",
}

worker, engine, prior = main.worker, main.engine, main.prior
read, write, sha = main.read, main.write, main.sha
old_history = main.matching_history


def configure():
    main.HERE = RUN
    main.ARMS = ARMS
    worker.RUN = worker.shared.RUN = engine.RUN = RUN
    worker.wk.jdir = lambda _: RUN
    worker.ARMS = engine.arms = ARMS
    os.environ["SCALE_JOB_WORK"] = str(RUN / "_work")


def history(phase):
    stages = ("design", "generation") if phase == "gen" else ("scoring", "predictions")
    files = {}
    for stage in stages:
        path = MAIN / f"{stage}.lock.json"
        if path.exists():
            files.update(read(path)["files"])
    result = [(MAIN, files)] if all((MAIN / f"{stage}.lock.json").exists() for stage in stages) else []
    return [*result, *old_history(phase)]


def freeze():
    path = RUN / "protocol.json"
    write(path, PROTOCOL)
    worker.lock("method", [Path(__file__), path, MAIN / "method.lock.json", MAIN / "design.lock.json",
                           MAIN / "roster.json", MAIN / "trial.py", MAIN / "compare.py"])
    worker.verify("method")


def prepare():
    if (RUN / "design.lock.json").exists():
        worker.verify("design")
        return
    worker.verify("method")
    history_gen = history("gen")
    if not any(location == MAIN for location, _ in history_gen):
        raise ValueError("Need completed primary generations before exact inheritance")
    task_ids = read(MAIN / "roster.json")["primary"]
    choice_lock = SELECTION / "selection.lock.json"
    choices = read(main.assets(choice_lock, "selection.json"))
    base = read(MAIN / "source_inventory.json")
    cards = read(main.assets(main.SEMANTIC / "delivery.lock.json", "card.json"))["model_context"]
    specs = read(MAIN / "specifications.json")
    files = [RUN / "method.lock.json", choice_lock, SELECTION / "selection.json",
             main.SEMANTIC / "delivery.lock.json", MAIN / "specifications.json", MAIN / "generation.lock.json"]
    jobs, different = [], []
    for task in task_ids:
        choice = choices[task]
        pair = choice["evidence"]
        if (len(pair) != 2 or len(set(pair)) != 2 or not set(pair) <= set(base[task]["roles"])
                or choice["coverage"] != base[task]["pairs"]["coverage"]):
            raise ValueError(f"Channel pair or coverage is inconsistent at {task}")
        if pair != choice["coverage"]:
            different.append(task)
        paths = [main.support_file(task, role) for role in pair]
        files.extend(paths)
        for role, path in zip(pair, paths):
            if sha(path) != base[task]["files"][role]:
                raise ValueError(f"New arm must share the identical base material at {task}/{role}")
        supports = [prior.native_view(read(p), f"historical_{i}") for i, p in enumerate(paths, 1)]
        for arm in ARMS:
            semantic = arm.endswith("_semantic")
            writing = main.PLAN["writing"] if semantic else prior.PROTOCOL["baseline_prompt"]
            packet = {"instruction": worker.wk.GEN + " " + writing, "input": specs[task], "support": supports}
            if semantic:
                packet["field_meanings"] = cards
            job = main.add("gen", packet, history_gen)
            jobs.append({"task": task, "stratum": "primary", "arm": arm, "pair": pair, "gen_id": job})
    for name, content in (("generation_index", jobs), ("roster", {"primary": task_ids, "pair_changes": different}),
                          ("specifications", {task: specs[task] for task in task_ids})):
        path = RUN / f"{name}.json"
        write(path, content)
        files.append(path)
    worker.lock("design", [*files, *worker.prepped("gen")])
    print("Channel pairs differ on", different, "with", len(engine.documents("gen")), "generation packets", flush=True)


def compare():
    for stage in ("method", "design", "generation", "scoring", "predictions"):
        worker.verify(stage)
    main_compare = MAIN / "comparison.json"
    main_compare_lock = MAIN / "comparison.lock.json"
    worker.shared.verify(main_compare_lock)
    source = spec_from_file_location("v27_main_frozen_analysis", MAIN / "compare.py")
    if source is None or source.loader is None:
        raise RuntimeError("Missing primary metrics")
    primary = module_from_spec(source)
    source.loader.exec_module(primary)
    reference = {(r["task"], r["endpoint"]): r for r in read(main.REFERENCE)["rows"]}
    base = [r for r in read(main_compare)["rows"] if r["stratum"] == "primary" and r["arm"] in CONTROLS]
    common = {r["task"]: r["common_query_digest"] for r in base}
    rows = list(base)
    for r in read(RUN / "predictions.json"):
        ref = reference[r["task"], r["endpoint"]]
        if r["common_query_digest"] != common[r["task"]]:
            raise ValueError("Secondary arm does not share the original scorer evidence")
        rows.append({**r, "reference": ref["state"], "strength": ref["strength"]})
    primary.CONTRASTS = {
        "channel_vs_coverage_generic": ("channel_generic", "coverage"),
        "channel_vs_coverage_semantic": ("channel_semantic", "coverage_semantic"),
        "channel_vs_strict_generic": ("channel_generic", "marginal_generic"),
        "channel_vs_strict_semantic": ("channel_semantic", "marginal_semantic"),
    }
    arms = (*CONTROLS, *ARMS)
    path = RUN / "comparison.json"
    result = {"roster": read(RUN / "roster.json"), "primary": primary.report(rows, arms),
              "direct": primary.report([r for r in rows if r["strength"] == "direct"], arms),
              "generation_costs": read(RUN / "generation_costs.json"),
              "scoring_costs": read(RUN / "scoring_costs.json"), "rows": rows}
    write(path, result)
    worker.lock("comparison", [RUN / "predictions.lock.json", main_compare_lock, main_compare, path])
    for arm in arms:
        values = result["primary"]["arms"][arm]
        print(arm, {k: values[k] for k in ("exact", "miss", "false_penalty", "abstention")})


if __name__ == "__main__":
    configure()
    main.matching_history = history
    actions = {"freeze": freeze, "prepare": prepare, "gen": main.generate,
               "score_inputs": main.score_inputs, "score": main.score, "compare": compare}
    p = ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=list(actions))
    actions[p.parse_args().phase]()
