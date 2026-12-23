"""Rebuild the sealed CRM experiment from role-bound model views without reading source archives."""
from collections import Counter
import argparse
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
ROOT_PIN = "fff3fb5f25464fdc200d833da816e1fa35f24cccfb59627a29b1d2c44d589b9d"
VIEW_PIN = "b5dee207ac4ab2a23eef91f7c07f1efae0d27f4e7e54340b80bcbb741a576497"
BASE = EXP / "scale_v50_dev/airline_holdout/verify_run.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check(enabled, message):
    if not enabled:
        raise ValueError(message)


def lib(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


check(
    sha(BASE) == "400b1e756f0d158cce3fe19e2e9b180a873a24194b6a91d6cc78ff5aa3e0f439",
    "Shared offline checker changed",
)
audit = lib("published_offline_packet_checker", BASE)
audit.HOME = HERE
ARMS = ("random", "coverage", "same_pair", "candidate")
ENDS = ("D", "R")


def seal(name):
    return audit.check_lock(HERE / f"{name}.lock.json", REPO)


def rows(name, keys):
    return audit.unique(read(HERE / name), keys)


def lane(name, registry, slots):
    root = HERE / name
    lock = audit.check_lock(root / "delivery.lock.json", root)
    m = read(root / "manifest.json")
    check(
        lock["registration_sha256"] == m["registration_sha256"] == ROOT_PIN,
        "Role release binding",
    )
    if name == "support_material":
        check(
            lock["public_view_sha256"] == m["public_view_sha256"] == VIEW_PIN,
            "Support projection changed",
        )
    else:
        check(
            lock["source_code_sha256"]["scale_v53_dev/crm_holdout/public_view.py"]
            == VIEW_PIN,
            "Q masking differs",
        )
    index = audit.unique(m["rows"], ("task", "slot"))
    check(
        set(index) == set(itertools.product((int(t) for t in registry), slots)),
        "Unexpected role positions",
    )
    views = {}
    for (t, s), row in index.items():
        registered = registry[str(t)]["roles"][s]
        path = (root / row["packet"]).resolve()
        check(
            path.is_relative_to(root) and sha(path) == row["packet_sha256"],
            "Misbound view",
        )
        check(
            row["source_git_blob"] == registered["blob"]
            and row["source_bytes"] == registered["bytes"],
            "Source archive role changed",
        )
        p = read(path)
        v = p["view"]
        ev = v["events"]
        check(
            v["id"] == ("current" if s == "Q1" else "example")
            and v["runtime_date"] == row["runtime_date"]
            and [e[0] for e in ev] == row["event_ids"],
            "Role view mismatch",
        )
        check(
            p["objective"] == next(e[2] for e in ev if e[1] == "user")
            and len(set(row["event_ids"])) == len(ev),
            "Opening/addresses differ",
        )
        views[(t, s)] = v
    return views, index


def shared_cost(phase, logical):
    # Uses the previous independently implemented count/attempt/raw-output checks.
    c = audit.costs(phase, logical)
    return c, c["physical_union"]


def run(phase):
    check(
        sha(HERE / "registration.lock.json") == ROOT_PIN
        and sha(HERE / "public_view.py") == VIEW_PIN,
        "Wrong registration/shared projector",
    )
    audit.check_lock(HERE / "registration.lock.json", HERE)
    reg = read(HERE / "registration.json")
    protocol = read(HERE / "protocol.json")
    tasks = reg["ordered_tasks"]
    registry = reg["tasks"]
    budget = protocol["budget"]
    check(
        len(set(tasks)) == len(tasks) == 9 and set(registry) == {str(t) for t in tasks},
        "Wrong task roster",
    )
    check(
        tuple(protocol["arms"]) == ARMS and set(protocol["endpoints"]) == set(ENDS),
        "Arm or endpoint mismatch",
    )
    check(
        [
            budget[k]
            for k in (
                "model",
                "effort",
                "pool",
                "selected",
                "queries",
                "max_bytes_per_request",
                "max_words_per_endpoint",
                "max_attempts",
            )
        ]
        == [audit.USE, "medium", 4, 2, 1, 160000, 120, 2],
        "Wrong limits",
    )
    check(not (set(tasks) & set(reg["unopened_other_task_ids"])), "Reserved task mix")
    for r in registry.values():
        role = r["roles"]
        check(
            set(role) == {"S1", "S2", "S3", "S4", "Q1"}
            and len({x["model"] for x in role.values()})
            == len({x["blob"] for x in role.values()})
            == 5,
            "Overlapping source model or native archive",
        )
    check(
        len({x["blob"] for t in registry.values() for x in t["roles"].values()}) == 45,
        "Duplicate source blob",
    )
    seal("design")
    # Neither a Q view nor a reference is required for this stage.
    views, source = lane("support_material", registry, ("S1", "S2", "S3", "S4"))
    selected = read(HERE / "selection.json")
    choice = lib("frozen_support_choice", HERE / "select_history.py").choice
    template = audit.prompts()
    index = rows("gen_index.json", ("task", "arm", "endpoint"))
    grid = set(itertools.product(tasks, ARMS, ENDS))
    logical = [(r["arm"], r["gen_id"]) for r in index.values()]
    check(set(index) == grid, "Missing generation positions")
    changes = []
    anchored = []
    unique_pair_counts = {}
    opportunity = {}
    for t in tasks:
        pool = {s: views[t, s] for s in ("S1", "S2", "S3", "S4")}
        sel = selected[str(t)]
        check(
            choice(t, pool) == sel and len(sel["ranked_pairs"]) == 6,
            "Exhaustive selection failed",
        )
        pairs = sel["ranked_pairs"]
        expected_pairs = [
            list(pair) for pair in itertools.combinations(sorted(pool), 2)
        ]
        check([v["pair"] for v in pairs] == expected_pairs, "Pair completeness/order")
        best_coverage = max(pairs, key=lambda v: v["coverage_rank"])
        needed = {tuple(o) for o in best_coverage["write_shapes"]}
        eligible = [
            v
            for v in pairs
            if v["two_sided_evidence"]
            and needed <= {tuple(o) for o in v["write_shapes"]}
            and tuple(v["evidence_rank"]) > tuple(best_coverage["evidence_rank"])
        ]
        opportunity[t] = {
            "other_pairs_strictly_higher_feature_rank": sum(
                v["evidence_rank"] > best_coverage["evidence_rank"] for v in pairs
            ),
            "other_pairs_with_two_sided_increment": sum(
                v is not best_coverage and v["two_sided_evidence"] for v in pairs
            ),
            "eligible_strict_alternatives": len(eligible),
        }
        evidence = (
            max(eligible, key=lambda v: (v["evidence_rank"], v["coverage_rank"]))
            if eligible
            else best_coverage
        )
        check(
            sel["evidence"] == evidence["pair"]
            and sel["coverage"] == best_coverage["pair"]
            and sel["strict_change"] == (evidence["pair"] != best_coverage["pair"]),
            "Winner/strict upgrade drift",
        )
        if sel["strict_change"]:
            changes.append(t)
        if sel["anchors"]:
            anchored.append(t)
        unique_pair_counts[t] = len(
            {tuple(sel[name]) for name in ("random", "coverage", "evidence")}
        )
        for a, e in itertools.product(ARMS, ENDS):
            cut = sel[a if a in ("random", "coverage") else "evidence"]
            hist = [{**pool[s], "id": f"example_{i}"} for i, s in enumerate(cut, 1)]
            ix = index[t, a, e]
            check(ix["pair"] == cut, "Unexpected Support order")
            req = {
                "instruction": template["GEN"] + " " + protocol["common_gen"],
                "input": {
                    "objective": protocol["objective"],
                    "endpoints": {e: protocol["endpoints"][e]},
                },
                "support": hist,
            }
            if a == "candidate":
                req["instruction"] += " " + protocol["candidate_" + e]
                if sel["anchors"]:
                    for w in sel["anchors"]:
                        valid = {m[0] for m in hist[w["history"] - 1]["events"]}
                        check(set(w["events"]) <= valid, "Unbound history anchor")
                    req["linked_history_witnesses"] = sel["anchors"]
            audit.prepared("gen", ix["gen_id"], req)
    audit.compare_file_set("gen", [i for _, i in logical])
    pre = {i: read(HERE / "preflight/gen" / f"{i}.json") for _, i in logical}
    report = {
        "tasks": len(tasks),
        "support_roles": len(source),
        "eligible_pairs_reviewed": len(tasks) * 6,
        "unique_selected_pairs_by_task": unique_pair_counts,
        "pair_opportunity_by_task": opportunity,
        "changed_pairs": changes,
        "candidate_receives_anchors_on": anchored,
        "same_pair_as_candidate_all_positions": all(
            index[t, "same_pair", e]["pair"] == index[t, "candidate", e]["pair"]
            for t in tasks
            for e in ENDS
        ),
        "coverage_same_pair_identical_generation_positions": sum(
            index[t, "coverage", e]["gen_id"] == index[t, "same_pair", e]["gen_id"]
            for t in tasks
            for e in ENDS
        ),
        "random_coverage_identical_generation_positions": sum(
            index[t, "coverage", e]["gen_id"] == index[t, "random", e]["gen_id"]
            for t in tasks
            for e in ENDS
        ),
        "planned_generation": len(grid),
        "unique_generation": len(pre),
        "oversize_generation_unique": sum(
            p["status"] == "oversize" for p in pre.values()
        ),
        "largest_generation_prompt_bytes": max(
            p["prompt_utf8_bytes"] for p in pre.values()
        ),
    }
    if not (HERE / "generation.lock.json").exists():
        check(phase == "gen", "Generation results are not sealed")
        return report
    seal("generation")
    generated = rows("generated.json", ("task", "arm", "endpoint"))
    check(set(generated) == grid, "Generation results incomplete")
    for k, r in generated.items():
        check(
            all(r[n] == v for n, v in index[k].items()),
            "Generated rule lineage differs",
        )
        raw = audit.raw_output("gen", r["gen_id"])
        if raw:
            rule = r["rule"]
            check(
                raw["criteria"] == [rule]
                and set(rule) == {"endpoint", "rule"}
                and rule["endpoint"] == k[2]
                and 0 < len(rule["rule"].split()) <= 120
                and not r["generation_missing"],
                "Returned rule differs",
            )
        else:
            check(
                r["rule"] is None and r["generation_missing"],
                "Missing generation unexplained",
            )
    gen_cost, gc = shared_cost("gen", logical)
    report.update(
        generation_physical=gc,
        rubrics_with_literal_history_addresses=sum(
            bool(
                re.search(r"\b(?:example[ _-]?[12]|e\d{3,})\b", r["rule"]["rule"], re.I)
            )
            for r in generated.values()
            if r["rule"]
        ),
        missing_generation=sum(r["rule"] is None for r in generated.values()),
    )
    if phase == "gen":
        return report
    seal("score_inputs")
    qv, qsource = lane("query_material", registry, ("Q1",))
    check(
        not (
            {r["source_sha256"] for r in qsource.values()}
            & {r["source_sha256"] for r in source.values()}
        ),
        "Support/Query content collision",
    )
    for t in tasks:
        q = qsource[t, "Q1"]
        check(
            all(
                q["opening_user_sha256"] == source[t, s]["opening_user_sha256"]
                and next(e[2] for e in qv[t, "Q1"]["events"] if e[1] == "user")
                == next(e[2] for e in views[t, s]["events"] if e[1] == "user")
                for s in ("S1", "S2", "S3", "S4")
            ),
            "Initial task differs between Q and S",
        )
    for reader in ("reader_a", "reader_b"):
        fold = HERE / reader
        ref_lock = (
            fold / "reference.lock.json"
            if (fold / "reference.lock.json").is_file()
            else fold / "delivery.lock.json"
        )
        bound = audit.check_lock(ref_lock, fold)
        check(
            bound["registration_sha256"] == ROOT_PIN
            and "reference.json" in bound["files"],
            "Independent reference not sealed",
        )
        meta = read(fold / "materials.json")["rows"]
        check(
            len(meta) == len(reg["reader_assignment"][reader])
            and {int(r["task"]) for r in meta} == set(reg["reader_assignment"][reader]),
            "Reference reader assignment differs",
        )
        for r in meta:
            old = qsource[int(r["task"]), "Q1"]
            check(r.get("role", r.get("query_role")) == "Q1", "Different reader role")
            source_date = r["clock"]["date"] if "clock" in r else r["date"]
            check(
                source_date == old["runtime_date"],
                "Different reference/runtime calendar date",
            )
            check(
                r["source_git_blob"] == old["source_git_blob"]
                and r.get("source_sha256", r.get("raw_sha256")) == old["source_sha256"],
                "Reference/Q source mismatch",
            )
    idx = rows("score_index.json", ("task", "arm"))
    check(set(idx) == set(itertools.product(tasks, ARMS)), "Score positions differ")
    sl = []
    contexts = {}
    for (t, a), r in idx.items():
        check(
            r["query"] == "Q1"
            and r["missing_generation"]
            == {e: generated[t, a, e]["generation_missing"] for e in ENDS},
            "Wrong scoring lineage",
        )
        rules = [generated[t, a, e]["rule"] for e in ENDS if generated[t, a, e]["rule"]]
        active = {z["endpoint"]: protocol["endpoints"][z["endpoint"]] for z in rules}
        contexts[t, a] = tuple(active)
        if rules:
            req = {
                "instruction": template["JUDGE"] + " " + protocol["common_judge"],
                "input": {"objective": protocol["objective"], "endpoints": active},
                "rubric": rules,
                "queries": [qv[t, "Q1"]],
            }
            audit.prepared("score", r["score_id"], req)
        else:
            check(r["score_id"] is None, "Missing rules must skip score")
        sl.append((a, r["score_id"]))
    audit.compare_file_set("score", [i for _, i in sl if i])
    seq = {i: read(HERE / "preflight/score" / f"{i}.json") for _, i in sl if i}
    report.update(
        planned_scoring=len(sl),
        unique_scoring=len(seq),
        oversize_scoring_unique=sum(p["status"] == "oversize" for p in seq.values()),
        same_context_tasks=sum(len({contexts[t, a] for a in ARMS}) == 1 for t in tasks),
        largest_score_prompt_bytes=max(p["prompt_utf8_bytes"] for p in seq.values()),
    )
    if phase == "score_inputs":
        return report
    seal("predictions")
    pred = rows("predictions.json", ("task", "arm", "endpoint"))
    check(set(pred) == grid, "Incomplete prediction denominator")
    for (t, a, e), r in pred.items():
        entry = idx[t, a]
        ident = entry["score_id"]
        check(r["query"] == "Q1" and r["score_id"] == ident, "Outcome has wrong source")
        raw = audit.raw_output("score", ident)
        judges = {} if raw is None else {v["endpoint"]: v for v in raw["judgments"]}
        if raw is not None:
            check(
                tuple(sorted(judges)) == tuple(sorted(contexts[t, a]))
                and len(judges) == len(raw["judgments"]),
                "Score endpoint omission",
            )
        if e not in judges:
            check(
                r["state"] is None
                and r["reason"] is None
                and not r["evidence"]
                and r["missing_reason"],
                "Undocumented unavailable score",
            )
        else:
            j = judges[e]
            check(
                j["query"] == "current"
                and j["state"] in ("satisfied", "violated", "unknown", "not_applicable")
                and all(v in qsource[t, "Q1"]["event_ids"] for v in j["evidence"])
                and not r["missing_reason"]
                and all(r[k] == j[k] for k in ("state", "evidence", "reason")),
                "Raw judgment/citation mismatch",
            )
    scost, sc = shared_cost("score", sl)
    published = read(HERE / "costs.json")
    check(
        published["generation"] == gen_cost
        and published["score"] == scost
        and published["selection"] == read(HERE / "selection_cost.json"),
        "Cost accounting differs",
    )
    check(
        published["registered_support_source_bytes"]
        == sum(v["source_bytes"] for v in source.values())
        and published["registered_query_source_bytes"]
        == sum(v["source_bytes"] for v in qsource.values()),
        "Source cost mismatch",
    )
    report.update(
        prediction_cells=len(pred),
        missing_predictions=sum(r["state"] is None for r in pred.values()),
        score_physical=sc,
        coverage_same_pair_exact_score_reuses=sum(
            idx[t, "coverage"]["score_id"] == idx[t, "same_pair"]["score_id"]
            for t in tasks
        ),
        prediction_lock_sha256=sha(HERE / "predictions.lock.json"),
    )
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--phase", choices=("gen", "score_inputs", "final"), default="gen")
    print(json.dumps(run(cli.parse_args().phase), indent=2, sort_keys=True))
