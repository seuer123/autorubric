"""Check every strict channel-pair change outside the seven-task development remainder."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import os

import trial as main

MAIN = main.HERE
RUN = MAIN.parent / "bfcl_channels_known"
CHOICES = MAIN.parent / "bfcl_channels"
ARMS = ("coverage", "coverage_semantic", "channel_generic", "channel_semantic")
worker, engine, prior = main.worker, main.engine, main.prior
read, write, sha = main.read, main.write, main.sha
older_history = main.matching_history


def configure():
    main.HERE = RUN
    main.ARMS = ARMS
    worker.RUN = worker.shared.RUN = engine.RUN = RUN
    worker.wk.jdir = lambda _: RUN
    worker.ARMS = engine.arms = ARMS
    os.environ["SCALE_JOB_WORK"] = str(RUN / "_work")


def history(phase):
    stages = ("design", "generation") if phase == "gen" else ("scoring", "predictions")
    base = [*older_history(phase)]
    for folder in (MAIN, main.V25):
        if all((folder / f"{s}.lock.json").exists() for s in stages):
            indexed = {}
            for stage in stages:
                indexed.update(read(folder / f"{stage}.lock.json")["files"])
            base.append((folder, indexed))
    return base


def prepare():
    if (RUN / "design.lock.json").exists():
        worker.verify("design")
        return
    roster = read(MAIN / "roster.json")
    lock = CHOICES / "selection.lock.json"
    choices_file = main.assets(lock, "selection.json")
    choices = read(choices_file)
    observed_before = set(read(main.BASE / "roster.json")["new_reference_order"]) - set(roster["primary"])
    tasks = sorted(t for t in observed_before if choices[t]["coverage"] != choices[t]["evidence"])
    if not tasks:
        raise ValueError("No additional pair differences outside the primary remainder")
    scope = RUN / "roster.json"
    write(scope, {"diagnostic": tasks, "rule": "All previously model-scored v25+v26 tasks whose frozen channel pair differs from coverage. Ignore reference values and prior score states in inclusion. No contribution to primary estimates."})
    eligible = {r["task"]: (*main.old.OLD_ROLES, *[s for s in main.old.NEW_ROLES if r["roles"][s]["admitted"]])
                for r in read(main.assets(main.NEW / "material.lock.json", "admission.json"))["rows"]}
    definitions = read(main.assets(main.BASE / "material.lock.json", "schemas.json"))["declarations"]
    card = main.assets(main.SEMANTIC / "delivery.lock.json", "card.json")
    context = read(card)["model_context"]
    files = [Path(__file__), MAIN / "method.lock.json", lock, choices_file, card, scope]
    rows, specs = [], {}
    for task in tasks:
        task_file = main.assets(main.OVERLAY / "material.lock.json", f"tasks/{task}.json")
        files.append(task_file)
        specs[task] = prior.spec(read(task_file), definitions)
        for arm in ARMS:
            pair = choices[task]["evidence" if arm.startswith("channel") else "coverage"]
            if len(pair) != 2 or len(set(pair)) != 2 or not set(pair) <= set(eligible[task]):
                raise ValueError(f"Invalid Support pair at {task}")
            support_paths = [main.support_file(task, role) for role in pair]
            files.extend(support_paths)
            supports = [prior.native_view(read(p), f"historical_{i}") for i, p in enumerate(support_paths, 1)]
            semantic = arm.endswith("_semantic")
            instruction = main.PLAN["writing"] if semantic else prior.PROTOCOL["baseline_prompt"]
            packet = {"instruction": worker.wk.GEN + " " + instruction, "input": specs[task], "support": supports}
            if semantic:
                packet["field_meanings"] = context
            job = main.add("gen", packet, history("gen"))
            rows.append({"task": task, "stratum": "diagnostic", "arm": arm, "pair": pair, "gen_id": job})
    for name, content in (("generation_index", rows), ("specifications", specs)):
        p = RUN / f"{name}.json"
        write(p, content)
        files.append(p)
    worker.lock("design", [*files, *worker.prepped("gen")])
    print("Known channel-only changes", tasks, len(engine.documents("gen")), "generation packets", flush=True)


def compare():
    for stage in ("design", "generation", "scoring", "predictions"):
        worker.verify(stage)
    spec = spec_from_file_location("v27_main_frozen_analysis", MAIN / "compare.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Missing frozen metrics")
    metrics = module_from_spec(spec)
    spec.loader.exec_module(metrics)
    ref = {(r["task"], r["endpoint"]): r for r in read(main.REFERENCE)["rows"]}
    rows = [{**r, "reference": ref[r["task"], r["endpoint"]]["state"],
             "strength": ref[r["task"], r["endpoint"]]["strength"]} for r in read(RUN / "predictions.json")]
    metrics.CONTRASTS = {
        "channel_vs_coverage_generic": ("channel_generic", "coverage"),
        "channel_vs_coverage_semantic": ("channel_semantic", "coverage_semantic"),
        "semantic_fixed_channel_pair": ("channel_semantic", "channel_generic"),
    }
    path = RUN / "comparison.json"
    result = {"roster": read(RUN / "roster.json"), "diagnostic": metrics.report(rows, ARMS),
              "direct": metrics.report([r for r in rows if r["strength"] == "direct"], ARMS), "rows": rows,
              "generation_costs": read(RUN / "generation_costs.json"),
              "scoring_costs": read(RUN / "scoring_costs.json")}
    write(path, result)
    worker.lock("comparison", [Path(__file__), RUN / "predictions.lock.json", path])
    for arm, row in result["diagnostic"]["arms"].items():
        print(arm, row["exact"], row["miss"], row["false_penalty"], row["abstention"])


if __name__ == "__main__":
    configure()
    main.matching_history = history
    phases = {"prepare": prepare, "gen": main.generate, "score_inputs": main.score_inputs,
              "score": main.score, "compare": compare}
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=list(phases))
    phases[parser.parse_args().phase]()
