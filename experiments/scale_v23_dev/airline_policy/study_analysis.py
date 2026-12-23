"""Analyze the fixed Support policy index contrasts on source labels."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from registration import HERE, OLD, put, read
from study_run import ARMS, PLAN, ROSTER, TASKS, lib

CONTRASTS = {"whole": ("evidence_policy", "coverage"), "pair_only": ("evidence_generic", "coverage"),
             "index_only": ("evidence_policy", "evidence_generic"), "random": ("random", "coverage")}


def key(r):
    return r["task"], r["query"], r["endpoint"]


def metrics(rows):
    refs = Counter(r["reference"] for r in rows)
    outputs = Counter(r["state"] for r in rows)
    return {
        "exact": [sum(r["state"] == r["reference"] for r in rows), len(rows)],
        "miss": [sum(r["reference"] == "violated" and r["state"] != "violated" for r in rows), refs["violated"]],
        "false_penalty": [sum(r["reference"] == "satisfied" and r["state"] == "violated" for r in rows), refs["satisfied"]],
        "unknown_to_violation": [sum(r["reference"] == "unknown" and r["state"] == "violated" for r in rows), refs["unknown"]],
        "abstention": [outputs["unknown"], len(rows)],
        "technical_missing": [outputs[None], len(rows)],
        "applicable_resolved": [
            sum(r["reference"] in ("violated", "satisfied") and r["state"] in ("violated", "satisfied") for r in rows),
            refs["violated"] + refs["satisfied"]],
    }


def interval(groups):
    results = {task: sum(cells) / len(cells) for task, cells in sorted(groups.items())}
    values = list(results.values())
    n = len(values)
    if not n:
        return {"estimate": None, "interval95": None, "sampled_tasks": 0}
    rng = Random(231204)
    series = sorted(sum(rng.choices(values, k=n)) / n for _ in range(10000))
    return {"estimate": sum(values) / n, "interval95": [series[250], series[9749]],
            "sampled_tasks": n, "task_differences": results}


def compare(rows):
    groups = defaultdict(dict)
    for r in rows:
        groups[key(r)][r["arm"]] = r
    result = {}
    for name, (candidate, base) in CONTRASTS.items():
        missed, penalties, changed = defaultdict(list), defaultdict(list), []
        for (task, q, endpoint), arms in sorted(groups.items()):
            assert set(arms) == set(ARMS)
            a, b = arms[candidate], arms[base]
            assert a["reference"] == b["reference"]
            delta = int(a["state"] == "violated") - int(b["state"] == "violated")
            if a["reference"] == "violated":
                missed[task].append(delta)
            if a["reference"] == "satisfied":
                penalties[task].append(delta)
            if a["state"] != b["state"]:
                changed.append({"task": task, "query": q, "endpoint": endpoint, "strength": a["strength"],
                                "reference": a["reference"], "candidate": a["state"], "base": b["state"]})
        result[name] = {"candidate": candidate, "base": base, "miss_reduction": interval(missed),
                        "false_penalty_increase": interval(penalties), "differences": changed}
    return result


def references(folder):
    parts = [read(path)["rows"] for path in sorted((folder / "reference").glob("part?.json"))]
    rows = [r for pack in parts for r in pack]
    by_key = {key(r): r for r in rows}
    assert len(by_key) == len(rows)
    return by_key


def merge():
    new, old = references(HERE), references(OLD)
    seen = set()
    merged = defaultdict(list)
    for row in read(HERE / "predictions.json"):
        cohort = row["cohort"]
        k = key(row)
        lookup = (new if cohort == "prospective" else old)
        source = lookup[k]
        assert (cohort, *k, row["arm"]) not in seen
        seen.add((cohort, *k, row["arm"]))
        ident = row["score_id"]
        p = HERE / "score_inputs" / f"{ident}.json"
        if p.exists():
            pack = read(p)
            assert lib.key(pack) == ident
            common = {field: value for field, value in pack.items() if field != "rubric"}
            assert lib.key(common) == row["common_sha256"]
            event_ids = {e[0] for e in pack["queries"][0]["events"]}
            assert set(row["evidence"]) | set(source["witness_events"]) <= event_ids
        merged[cohort].append({**row, "reference": source["state"], "strength": source["strength"],
                               "reference_events": source["witness_events"], "alternate": source.get("alternate")})
    assert len(merged["prospective"]) == len(new) * len(ARMS)
    assert len(merged["retrospective"]) == len(read(HERE / "retrospective_plan.json")["tasks"]) * 4
    return merged, new


def by_arm(rows, arms=ARMS):
    return {a: metrics([r for r in rows if r["arm"] == a]) for a in arms}


def freeze():
    lib.lock("analysis_plan", [Path(__file__), HERE / "registration.lock.json", HERE / "protocol.json",
                                HERE / "retrospective_plan.json", OLD / "reference.lock.json"])


def analyze():
    lib.verify("analysis_plan")
    lib.verify("predictions")
    rows, refs = merge()
    fresh, old = rows["prospective"], rows["retrospective"]
    direct = [r for r in fresh if r["strength"] == "direct"]
    selection = read(HERE / "selection.json")["tasks"]
    changed = [task for task, r in selection.items() if r["evidence"] != r["coverage"]]
    active = {t: next(r["active_policy_ops"] for r in fresh if r["task"] == t and r["arm"] == "evidence_policy")
              for t in TASKS}
    alternate = [{**r, "reference": r["alternate"].get("state", r["reference"])}
                 if isinstance(r["alternate"], dict) else r for r in fresh]
    stats = {
        "scope": PLAN["scope"],
        "refs": dict(Counter(r["state"] for r in refs.values())),
        "strengths": dict(Counter(r["strength"] for r in refs.values())),
        "pair_changes": changed, "activated_index": active,
        "activation_positives": sorted({r["task"] for r in refs.values() if r["state"] == "violated" and active[r["task"]]}),
        "prospective": {"metrics": by_arm(fresh), "direct_only": by_arm(direct),
                        "by_endpoint": {ep: by_arm([r for r in fresh if r["endpoint"] == ep]) for ep in PLAN["endpoints"]},
                        "paired": compare(fresh), "paired_direct_only": compare(direct),
                        "alternate_metrics": by_arm(alternate), "alternate_paired": compare(alternate), "rows": fresh},
        "retrospective": {"metrics": by_arm(old, ("evidence_generic", "evidence_policy")), "rows": old},
        "costs": read(HERE / "costs.json"),
    }
    out = HERE / "comparison.json"
    put(out, stats)
    lib.lock("comparison", [out, HERE / "predictions.lock.json", HERE / "analysis_plan.lock.json", OLD / "reference.lock.json"])
    print("references", stats["refs"], stats["strengths"], "changed pairs", changed)
    print("indexed", dict(active))
    print("prospective", stats["prospective"]["metrics"])
    print("retrospective", stats["retrospective"]["metrics"])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("freeze", "analyze"))
    {"freeze": freeze, "analyze": analyze}[parser.parse_args().phase]()
