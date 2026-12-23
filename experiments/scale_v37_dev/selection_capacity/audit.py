"""Apply the frozen same-clause selector to two already-used Support archives."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
OLD = EXP / "scale_v3_dev" / "next_cohort"
NEW = EXP / "scale_v6_dev" / "prospective"
NEW_METHOD = EXP / "scale_v6_dev" / "validation"
SELECTOR = EXP / "scale_v9_dev" / "policy_selector"
sys.path.insert(0, str(SELECTOR))
from audit import validate_witness
from selector import select_pair


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def seal(path, obj):
    encoded = encode(obj)
    if path.exists():
        if path.read_text() != encoded:
            raise ValueError(f"Frozen content differs: {path}")
    else:
        path.write_text(encoded)


def manifest(paths):
    return {str(path.relative_to(EXP)): sha(path) for path in paths}


def freeze():
    paths = [Path(__file__), SELECTOR / "selector.py", SELECTOR / "clauses.json", SELECTOR / "audit.py",
             OLD / "materials.lock.json", OLD / "study" / "selection.json", OLD / "source_rows.json",
             NEW / "materials.lock.json", NEW / "role_index.json", NEW / "source_roles.json",
             NEW_METHOD / "selection.json"]
    plan = {"population": "The v3 18-task and v6 12-task archived development cohorts, without task replacement.",
            "selection": "Keep the originally recorded strong coverage pair. Apply the v9 same-clause branch metric unchanged to every pair. Separately restrict the candidate pairs to distinct source models, preserve the original coverage comparator, and compare their best achievable rank. Keep literal policy and endpoint applicability even when it gives a zero rank.",
            "scope": "Read Support generation artifacts and role identity metadata only. No Query bodies, references, predictions or model calls. Any unexplained zero rank requires checking policy and native field compatibility before interpretation.",
            "bindings": manifest(paths)}
    seal(HERE / "plan.lock.json", plan)


def cohorts():
    old = load(OLD / "source_rows.json")
    old_models = {(row["task_id"], row["trajectory_id"]): row["model"]
                  for row in old if row["role"] == "support"}
    old_support = {row["source_object_bytes_sha256"] for row in old if row["role"] == "support"}
    new = load(NEW / "source_roles.json")["rows"]
    new_models = {(row["task_alias"], f"S{row['ordinal']:02d}"): row["model"]
                  for row in new if row["role"] == "support"}
    new_support = {row["source_record_sha256"] for row in new if row["role"] == "support"}
    assert len(old_support) == len(old_models) == 144 and len(new_support) == len(new_models) == 96
    assert old_support.isdisjoint(new_support)
    source = {r["task_alias"]: r["source_task"] for r in load(NEW / "role_index.json")["tasks"]}
    assert set(source.values()).isdisjoint(task for task, _ in old_models)
    return (("development_v3", OLD, OLD / "study" / "selection.json", old_models, {}),
            ("development_v6", NEW, NEW_METHOD / "selection.json", new_models, source))


def evaluate(material, kept, models):
    baseline = select_pair(material, kept)
    by_id = {x["trajectory_id"]: x for x in material["support_pool"]}
    pairs = []
    for pair in combinations(sorted(by_id), 2):
        support = [by_id[trace] for trace in pair]
        hit = select_pair({**material, "support_pool": support}, pair)
        witnesses = hit["witnesses"]
        anchors = sum(validate_witness(material, one) for one in witnesses)
        pairs.append({"pair": pair, "rank": hit["rank"], "cross_model": models[pair[0]] != models[pair[1]],
                      "native_anchors": anchors})
    possible = [r for r in pairs if r["cross_model"]]
    assert possible and len(by_id) == 8 and len(pairs) == 28
    cross_model = max(possible, key=lambda row: row["rank"])
    assert max(row["rank"] for row in pairs) == baseline["rank"]
    return {"coverage": list(kept), "coverage_rank": baseline["coverage_rank"],
            "coverage_cross_model": len({models[s] for s in kept}) == 2,
            "best_rank": baseline["rank"], "strict_replacement": baseline["changed"],
            "cross_model_best": cross_model, "cross_model_strict_improvement": cross_model["rank"] > baseline["coverage_rank"],
            "models": models, "pair_scores": pairs}


def run():
    plan_path = HERE / "plan.lock.json"
    for name, digest in load(plan_path)["bindings"].items():
        assert sha(EXP / name) == digest, name
    rows, summary, inputs = [], {}, [plan_path]
    for cohort, root, choices, role_models, source in cohorts():
        sealed = load(root / "materials.lock.json")["files"]
        index = load(choices)
        counts = Counter()
        for path in sorted((root / "generation").glob("*.json")):
            assert sealed[str(path.relative_to(root))] == sha(path), path
            material = load(path)
            task = material["task_id"]
            models = {s["trajectory_id"]: role_models[task, s["trajectory_id"]] for s in material["support_pool"]}
            row = evaluate(material, index[task]["coverage"], models)
            items = row["pair_scores"]
            counts.update({"tasks": 1, "supports": len(models), "pairs": len(items),
                           "cross_model_pairs": sum(x["cross_model"] for x in items),
                           "positive_pairs": sum(x["rank"][0] > 0 for x in items),
                           "cross_model_positive_pairs": sum(x["cross_model"] and x["rank"][0] > 0 for x in items),
                           "tasks_with_contrast": int(row["best_rank"][0] > 0),
                           "tasks_with_cross_model_contrast": int(row["cross_model_best"]["rank"][0] > 0),
                           "strict_replacements": int(row["strict_replacement"]),
                           "cross_model_strict_improvements": int(row["cross_model_strict_improvement"]),
                           "cross_model_coverage": int(row["coverage_cross_model"]),
                           "verified_native_anchors": sum(x["native_anchors"] for x in items)})
            rows.append({"cohort": cohort, "task": task, "source_task": source.get(task, task),
                         "packet_sha256": sha(path), **row})
            inputs.append(path)
        summary[cohort] = dict(counts)
    assert [r["tasks"] for r in summary.values()] == [18, 12]
    assert summary["development_v3"]["positive_pairs"] == 55 and summary["development_v3"]["strict_replacements"] == 3
    result = HERE / "audit.json"
    seal(result, {"summary": summary, "rows": rows})
    seal(HERE / "delivery.lock.json", {"files": manifest([result, *inputs])})
    print(encode(summary), end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "audit"))
    {"freeze": freeze, "audit": run}[parser.parse_args().stage]()


if __name__ == "__main__":
    main()
