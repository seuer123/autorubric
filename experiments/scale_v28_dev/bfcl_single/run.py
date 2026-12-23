"""Run one-generation BFCL insurance authorization replication and summarize locked results."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V27 = EXP / "scale_v27_dev" / "bfcl_study"
sys.path.insert(0, str(V27))
import trial as prior_trial

worker, engine, prior = prior_trial.worker, prior_trial.engine, prior_trial.prior
read, write, sha = prior_trial.read, prior_trial.write, prior_trial.sha
PLAN = read(HERE / "protocol.json")
ARMS = tuple(PLAN["arms"])
ANCESTORS = (V27, prior_trial.V26, prior_trial.V25)
PHASE_LOCKS = {"gen": ("design", "generation"), "score": ("scoring", "predictions")}

prior_trial.HERE = HERE
prior_trial.ARMS = ARMS
worker.RUN = worker.shared.RUN = engine.RUN = HERE
worker.wk.jdir = lambda _: HERE
worker.ARMS = engine.arms = ARMS


def history(phase):
    archives = []
    for folder in ANCESTORS:
        entries = {}
        for stage in PHASE_LOCKS[phase]:
            entries.update(read(folder / f"{stage}.lock.json")["files"])
        archives.append((folder, entries))
    return archives


def freeze():
    roster_file = prior_trial.assets(prior_trial.BASE / "material.lock.json", "roster.json")
    tasks = read(roster_file)["new_reference_order"]
    replay = sorted({task for group in read(V27 / "roster.json").values() for task in group})
    if len(tasks) != 27 or len(set(tasks)) != 27 or len(replay) != 11 or not set(replay) <= set(tasks):
        raise ValueError("Mismatch in frozen development cohorts")
    cohorts = HERE / "cohorts.json"
    write(cohorts, {"all_development": tasks, "v27_replay": replay,
                    "other_development": sorted(set(tasks) - set(replay))})
    ancestor_locks = [folder / f"{stage}.lock.json" for folder in ANCESTORS
                      for stage in ("design", "generation", "scoring", "predictions")]
    worker.lock("method", [Path(__file__), HERE / "protocol.json", cohorts, roster_file,
                           V27 / "roster.json", V27 / "trial.py", V27 / "compare.py",
                           prior_trial.SEMANTIC / "delivery.lock.json",
                           prior_trial.PAIR / "selection.lock.json",
                           prior_trial.NEW / "delivery.lock.json",
                           prior_trial.OVERLAY / "delivery.lock.json", *ancestor_locks])


def prepare():
    if (HERE / "design.lock.json").exists():
        worker.verify("design")
        return
    worker.verify("method")
    assets = prior_trial.assets
    choice_file = assets(prior_trial.PAIR / "selection.lock.json", "selection.json")
    card_file = assets(prior_trial.SEMANTIC / "delivery.lock.json", "card.json")
    definitions = assets(prior_trial.BASE / "material.lock.json", "schemas.json")
    pool = assets(prior_trial.NEW / "material.lock.json", "admission.json")
    choices = read(choice_file)
    operation = next(r for r in read(card_file)["model_context"]["operations"] if r["operation"] == "purchase_insurance")
    schemas = read(definitions)["declarations"]
    eligible = {r["task"]: set(prior_trial.old.OLD_ROLES) |
                {s for s in prior_trial.old.NEW_ROLES if r["roles"][s]["admitted"]} for r in read(pool)["rows"]}
    q_model = read(prior_trial.BASE / "roster.json")["role_models"]["Q1"]
    archives = history("gen")
    paths = [HERE / "method.lock.json", choice_file, card_file, definitions, pool]
    rows, specs, triggers = [], {}, {}
    for task in read(HERE / "cohorts.json")["all_development"]:
        source = assets(prior_trial.OVERLAY / "material.lock.json", f"tasks/{task}.json")
        paths.append(source)
        spec = specs[task] = prior.spec(read(source), schemas)
        active = triggers[task] = bool(re.search(r"\binsurance\b", json.dumps(spec["policy"]["user_requests_by_turn"]), re.I))
        for arm in ARMS:
            pair = choices[task]["random" if arm == "random" else "coverage"]
            if len(pair) != 2 or len(set(pair)) != 2 or not set(pair) <= eligible[task] or len(eligible[task]) < 5:
                raise ValueError(f"Invalid eligible roles at {task}/{arm}")
            paths_for_role = [prior_trial.support_file(task, r) for r in pair]
            paths.extend(paths_for_role)
            support = [read(p) for p in paths_for_role]
            if (len({e["model"] for e in support}) != 2
                    or any(e["role"] != r or e["task"] != task or e["model"] == q_model for r, e in zip(pair, support))):
                raise ValueError(f"Wrong Support binding at {task}/{arm}")
            packet = {"instruction": worker.wk.GEN + " " + prior.PROTOCOL["baseline_prompt"], "input": spec,
                      "support": [prior.native_view(e, f"historical_{i}") for i, e in enumerate(support, 1)]}
            if arm == "scoped" and active:
                packet["instruction"] += " " + PLAN["guidance"]
                packet["authorization_field_meaning"] = operation
            job = prior_trial.add("gen", packet, archives)
            rows.append({"task": task, "stratum": "development", "arm": arm, "pair": pair,
                         "activated": active, "gen_id": job})
    for name, value in (("generation_index", rows), ("specifications", specs), ("activation", triggers)):
        fp = HERE / f"{name}.json"
        write(fp, value)
        paths.append(fp)
    worker.lock("design", [*paths, *worker.prepped("gen")])
    print(f"{len(triggers)} tasks, {sum(triggers.values())} activated, {len(engine.documents('gen'))} generation packets", flush=True)


def compare():
    for stage in ("method", "design", "generation", "scoring", "predictions"):
        worker.verify(stage)
    source = spec_from_file_location("locked_v27_metrics", V27 / "compare.py")
    if source is None or source.loader is None:
        raise RuntimeError("Missing comparison protocol")
    metrics = module_from_spec(source)
    source.loader.exec_module(metrics)
    metrics.CONTRASTS = {"scoped_vs_coverage": ("scoped", "coverage"), "random_vs_coverage": ("random", "coverage")}
    ref = {(r["task"], r["endpoint"]): r for r in read(prior_trial.REFERENCE)["rows"]}
    cohorts = read(HERE / "cohorts.json")
    activation = read(HERE / "activation.json")
    rows, observed, packet_hashes = [], set(), {}
    for row in read(HERE / "predictions.json"):
        task, endpoint, arm = (row[k] for k in ("task", "endpoint", "arm"))
        if (task, endpoint, arm) in observed:
            raise ValueError(f"Duplicate {task}/{endpoint}/{arm}")
        observed.add((task, endpoint, arm))
        packet_hashes.setdefault(task, set()).add(row["common_query_digest"])
        reference = ref[task, endpoint]
        fp = HERE / "score_inputs" / f"{row['score_id']}.json"
        if fp.is_file():
            packet = read(fp)
            common = {k: v for k, v in packet.items() if k != "rubric"}
            ids = {event[0] for event in common["queries"][0]["events"]}
            if (worker.key(packet) != row["score_id"] or worker.key(common) != row["common_query_digest"]
                    or not (set(reference["witness_events"]) | set(row["evidence"])) <= ids):
                raise ValueError(f"Input or evidence mismatch at {task}/{endpoint}/{arm}")
        rows.append({**row, "reference": reference["state"], "strength": reference["strength"],
                     "reference_events": reference["witness_events"], "reference_reason": reference["reason"]})
    expected = {(t, e, a) for t in cohorts["all_development"] for e in prior_trial.ENDPOINTS for a in ARMS}
    if observed != expected or any(len(s) != 1 for s in packet_hashes.values()):
        raise ValueError("Prediction or shared-query coverage failure")
    blocks = {k: [r for r in rows if r["task"] in tasks] for k, tasks in cohorts.items()}
    blocks["active"] = [r for r in rows if activation[r["task"]]]
    blocks["inactive"] = [r for r in rows if not activation[r["task"]]]
    result = {name: metrics.report(records, ARMS) |
              {"direct": metrics.report([r for r in records if r["strength"] == "direct"], ARMS)}
              for name, records in blocks.items()}
    loc = HERE / "comparison.json"
    write(loc, {**result, "cohorts": cohorts, "activation": activation, "rows": rows,
                "generation_costs": read(HERE / "generation_costs.json"),
                "scoring_costs": read(HERE / "scoring_costs.json")})
    worker.lock("comparison", [HERE / "predictions.lock.json", loc])
    for name, block in result.items():
        values = {arm: [m["miss"], m["false_penalty"], m["abstention"], m["technical_missing"]]
                  for arm, m in block["arms"].items()}
        print(name, block["reference_states_once"], values)


if __name__ == "__main__":
    prior_trial.matching_history = history
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    if worker.wk.MODEL != prior_trial.LIMIT["model"]:
        raise ValueError("Active model differs from the frozen baseline model")
    phases = {"freeze": freeze, "prepare": prepare, "gen": prior_trial.generate,
              "score_inputs": prior_trial.score_inputs, "score": prior_trial.score, "compare": compare}
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=phases)
    phases[parser.parse_args().phase]()
