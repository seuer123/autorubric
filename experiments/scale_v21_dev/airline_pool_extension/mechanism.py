"""Test every actual evidence-vs-coverage pair change in the expanded pool."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
import sys

PARENT = Path(__file__).resolve().parent
PRIMARY = PARENT.parent / "airline_prospective"
sys.path.insert(0, str(PRIMARY))
from experiment import ARMS, ENGINE, LIMIT, PLAN, TASKS, lib, projection, spec
from query_source import read_query
from register import put, read

HERE = PARENT / "mechanism"


def activate():
    HERE.mkdir(exist_ok=True)
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")
    assert lib.wk.MODEL == LIMIT["model"]


def inherited(*stages):
    files = {}
    for stage in stages:
        lock = PRIMARY / f"{stage}.lock.json"
        lib.shared.verify(lock)
        files.update(read(lock)["files"])
    return [(PRIMARY, files)]


def add(phase, packet, history):
    ident = lib.makejob(phase, packet, history)
    pre = read(HERE / "preflight" / phase / f"{ident}.json")
    assert pre["limit_bytes"] == LIMIT["request_bytes"]
    return ident


def prepare():
    selection = read(PARENT / "selection.json")
    methods = selection["tasks"]
    assert set(methods) == set(TASKS)
    changed = sorted(t for t, picks in methods.items() if picks["coverage"] != picks["evidence"])
    assert set(changed) == set(selection["all_changed_tasks"]) and changed
    supports = read(PARENT / "selected_supports.json")
    policies = read(PRIMARY / "policies.json")
    put(HERE / "plan.json", {
        "eligibility": "Take every task in the fixed nine-role study where the enlarged common pool mechanically makes evidence versus strong coverage choose a different pair. Eligibility is evaluated solely from Support selection results. The Query roles and independent labels were already fixed for the parent prospective study.",
        "selection_ids": changed,
        "comparisons": "Use all four parent arms with the same exact generation, scoring, task and budget conditions on the larger shared input pool. Emit every planned cell and disclose missingness. Compare whole method and evidence selection on the same prompt, and boundary wording on the same selected pair. This is an enriched development mechanism check.",
        "report": "Report raw counts, direct-only references, alternative reference meanings, technical losses and all changed judgments. Retain the all-nine main study as the population comparison.",
    })
    generation = {}
    history = inherited("design", "generation")
    for task in changed:
        group = {}
        for arm in ARMS:
            selector = "evidence" if arm.startswith("evidence_") else arm
            chosen = methods[task][selector]
            assert len(chosen) == len(set(chosen)) == 2
            history_tracks = [{**supports[task][key], "id": f"historical_{i}"} for i, key in enumerate(chosen, 1)]
            wording = lib.wk.GEN + PLAN["rule_writing"]["shared"]
            if arm == "evidence_boundary":
                wording += PLAN["rule_writing"]["boundary_append"]
            group[arm] = add("gen", {"instruction": wording, "input": spec(policies[task]), "support": history_tracks}, history)
        generation[task] = group
    put(HERE / "gen_index.json", generation)
    lib.lock("design", [Path(__file__), HERE / "plan.json", PARENT / "selection.json",
                        PARENT / "selected_supports.json", PARENT / "comparison.json", PARENT / "costs.json",
                        PRIMARY / "registration.lock.json", PRIMARY / "design.lock.json",
                        PRIMARY / "generation.lock.json", PRIMARY / "reference.lock.json", HERE / "gen_index.json",
                        *lib.prepped("gen")])
    print("expanded design", changed, len(ENGINE.documents("gen")), "distinct requests", flush=True)


def generate():
    lib.verify("design")
    ENGINE.call_all("gen", LIMIT["workers"])
    outputs = {}
    for task, group in read(HERE / "gen_index.json").items():
        outputs[task] = {}
        for arm, ident in group.items():
            value, missing = ENGINE.outcome("gen", ident)
            outputs[task][arm] = {"gen_id": ident, "rubric": value["criteria"] if value else None, "missing": missing}
    put(HERE / "rubrics.json", outputs)
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", *ENGINE.stage_files("gen")])
    print("expanded generation", dict(Counter(r["missing"] for g in outputs.values() for r in g.values())), flush=True)


def prepare_scores():
    lib.verify("generation")
    lib.shared.verify(PRIMARY / "reference.lock.json")
    original_queries = read(PRIMARY / "query_index.json")
    history = inherited("scoring", "predictions") if (PRIMARY / "predictions.lock.json").exists() else []
    slots = []
    for task, group in read(HERE / "rubrics.json").items():
        role, policy, events = read_query(task)
        common = {"input": spec(policy), "instruction": lib.wk.JUDGE + PLAN["judge_append"], "queries": [projection(events)]}
        assert lib.key(common) == original_queries[task]["digest"]
        for arm, item in group.items():
            ident = add("score", {**common, "rubric": item["rubric"]}, history) if item["rubric"] else None
            slots.append({"task": task, "query": role["record_id"], "arm": arm, "gen_id": item["gen_id"],
                          "score_id": ident, "generation_missing": item["missing"]})
    put(HERE / "score_index.json", slots)
    lib.lock("scoring", [HERE / "generation.lock.json", HERE / "score_index.json", PRIMARY / "scoring.lock.json",
                         PRIMARY / "query_index.json", PRIMARY / "reference.lock.json", *lib.prepped("score")])
    print("expanded scoring", len(slots), "logical", len(ENGINE.documents("score")), "distinct requests", flush=True)


def score():
    lib.verify("scoring")
    ENGINE.call_all("score", LIMIT["workers"])
    slots = read(HERE / "score_index.json")
    refs = {(r["task"], r["query"], r["endpoint"]): r for path in sorted((PRIMARY / "reference").glob("part?.json"))
            for r in read(path)["rows"]}
    rows = []
    for slot in slots:
        result, missing = ENGINE.outcome("score", slot["score_id"])
        judgments = result["judgments"] if result else [
            {"endpoint": e, "state": None, "evidence": [], "reason": None} for e in PLAN["endpoints"]
        ]
        for j in judgments:
            ref = refs[slot["task"], slot["query"], j["endpoint"]]
            rows.append({**slot, **{k: j[k] for k in ("endpoint", "state", "evidence", "reason")},
                         "reference": ref["state"], "strength": ref["strength"], "alternate": ref.get("alternate"),
                         "missing": slot["generation_missing"] or missing})
    from analyze import compare, show
    direct = [r for r in rows if r["strength"] == "direct"]
    alternative = []
    for r in rows:
        alt = r["alternate"]
        state = alt.get("state", r["reference"]) if isinstance(alt, dict) else r["reference"]
        alternative.append({**r, "reference": state})
    gen = read(HERE / "gen_index.json")
    cost = {"generation": lib.account("gen", [(a, h) for group in gen.values() for a, h in group.items()]),
            "scoring": lib.account("score", [(r["arm"], r["score_id"]) for r in slots]),
            "full_nine_selector_costs": read(PARENT / "costs.json")}
    put(HERE / "costs.json", cost)
    put(HERE / "results.json", {"plan": read(HERE / "plan.json"), "metrics": show(rows),
                               "direct_only": show(direct), "explicit_alternate": show(alternative),
                               "contrasts": compare(rows), "rows": rows})
    lib.lock("results", [HERE / "scoring.lock.json", HERE / "costs.json", HERE / "results.json",
                         Path(compare.__code__.co_filename), *ENGINE.stage_files("score")])
    print("expanded results", {arm: {k: v[k] for k in ("miss", "false_penalty", "abstention", "technical_missing")}
                               for arm, v in show(rows).items()}, flush=True)


if __name__ == "__main__":
    phases = {"prepare": prepare, "generate": generate, "prepare_scores": prepare_scores, "score": score}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    activate()
    phases[parser.parse_args().phase]()
