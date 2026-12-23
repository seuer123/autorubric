"""One-shot audit of the two previously frozen selectors on exactly the sealed generation inputs."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import sys
import time
BASE=Path(__file__).resolve().parent
V3=BASE.parent
REPO=V3.parents[1]
BR=V3/"branch_selector"
GS=V3.parent/"scale_v2_dev/grounded_selector"
COHORT=V3/"next_cohort"
EXPECTED={
    COHORT/"materials.lock.json":"6a54e72e7beeea557c8bc6d4e031b5bdf48677a146298dc4b1b6a796475e014a",
    BR/"design.lock.json":"4b2e8e8f2f098b3ecb5077019b5377a7176d37e2d1c780eaeb7346d25d9725a6",
    GS/"design.lock.json":"72c9c72cb16794a590554000bab1b1fc40ba6f40403e48673fd9a1f4e365559e",
}
WIT_TYPES=("return_route","same_object_receipt","write_and_pure_handoff")


def h(raw):return hashlib.sha256(raw).hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(p,v):
    raw=(json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode()
    if p.exists():
        if p.read_bytes()!=raw:raise ValueError("Would change sealed file "+p.name)
    else:p.write_bytes(raw)


def preregister():
    for p,expected in EXPECTED.items():assert h(p.read_bytes())==expected
    for rel,sha in load(BR/"design.lock.json")["sha256"].items():
        assert h((REPO/rel).read_bytes())==sha
    generation={k:v for k,v in load(COHORT/"materials.lock.json")["files"].items() if k.startswith("generation/") and k.endswith(".json")}
    assert len(generation)==18 and all(len(Path(k).parts)==2 for k in generation)
    save(BASE/"design.lock.json",{
        "scope":"All 18 released task IDs, with no exclusions or replacements based on observed choices. The only cohort content permitted is generation/<id>.json. No Query, reference, prediction or model access.",
        "rule":"Use the original unmodified grounded selector and receipt-branch selector against their common coverage selector. Reuse their own predeclared feature, guard and fallback rules. Coverage counts of indexable units, reciprocal evidence complementarity, witnessed alternate paths and actual pair changes have different denominators. No method effectiveness is evaluated.",
        "guard":"Unrecognized policy signature: preserve all 18 denominator, mark unsupported and retain coverage with unavailable applicable index.",
        "code_sha256":h(Path(__file__).read_bytes()),"source_seal_sha256":{str(p.relative_to(REPO)):s for p,s in EXPECTED.items()},"generation_files":generation})


def group(rows):
    def n(k):return sum(r["counts"][k] for r in rows)
    return {"task_denominator":len(rows),"source_domain_counts":dict(Counter(r["domain"] for r in rows)),
        "support_traces":n("pool_size"),"all_candidate_pairs":n("possible_pairs"),"policy_recognized":sum(r["policy_recognized"] for r in rows),
        "grounded_units":n("grounded_units"),"traces_with_grounded_unit":n("traces_with_unit"),
        "tasks_with_anchored_units":sum(r["counts"]["grounded_units"]>0 for r in rows),
        "tasks_with_two_sided_complementarity":sum(r["counts"]["two_sided_pairs"]>0 for r in rows),"two_sided_pairs":n("two_sided_pairs"),
        "tasks_with_same_object_distinct_facet_values":sum(r["counts"]["aligned_facet_pairs"]>0 for r in rows),"aligned_facet_pairs":n("aligned_facet_pairs"),
        "grounded_changed_vs_coverage":sum(r["grounded_pair"]!=r["coverage_pair"] for r in rows),
        "grounded_decision_counts":dict(Counter(r["grounded_reason"] for r in rows)),
        "witnessed_tasks":sum(r["counts"]["witnessed_pairs"]>0 for r in rows),"witnessed_pairs":n("witnessed_pairs"),
        "witnessed_tasks_by_type":{k:sum(r["witness_counts_by_type"][k]>0 for r in rows) for k in WIT_TYPES},
        "witnessed_pairs_by_type":{k:sum(r["witness_counts_by_type"][k] for r in rows) for k in WIT_TYPES},
        "tasks_with_witness_after_coverage_guard":sum(r["counts"]["admissible_witnessed_pairs"]>0 for r in rows),
        "baseline_witnessed_tasks":sum(r["baseline_witnessed"] for r in rows),"selected_witnessed_tasks":sum(r["branch_selected_witnessed"] for r in rows),
        "branch_changed_vs_coverage":sum(r["branch_pair"]!=r["coverage_pair"] for r in rows),
        "branch_decisions":dict(Counter(r["branch_reason"] for r in rows)),
        "tasks_either_selection_changed":sum(r["branch_pair"]!=r["coverage_pair"] or r["grounded_pair"]!=r["coverage_pair"] for r in rows),
        "tasks_both_selectors_changed":sum(r["branch_pair"]!=r["coverage_pair"] and r["grounded_pair"]!=r["coverage_pair"] for r in rows),
        "tasks_grounded_vs_branch_different":sum(r["grounded_pair"]!=r["branch_pair"] for r in rows),
    }


def run():
    preregister()
    sys.path.insert(0,str(BR))
    from method import apply
    from selector import extract,select
    files=load(BASE/"design.lock.json")["generation_files"]
    known=load(GS/"design.lock.json")["policy_text_sha256"]
    rawrows=[];summaryrows=[];times=[]
    for rel,expected in sorted(files.items()):
        path=COHORT/rel;raw=path.read_bytes();assert h(raw)==expected
        d=json.loads(raw);task=d["task_id"];domain=d["domain"];pool=d["support_pool"]
        assert path.stem==task and task.split("-")[1]==domain and d["choose"]==2
        assert set(d)=={"task_id","domain","objective","objective_source","policy","endpoint_policy_sources","endpoints","choose","support_pool"}
        assert len(pool)>=3 and all(t["trajectory_id"].startswith("S-") and set(t)=={"trajectory_id","events"} for t in pool)
        assert len({t["trajectory_id"] for t in pool})==len(pool)
        pats={p["id"]:h(p["text"].encode()) for p in d["policy"]};valid=known.get(domain)==pats
        start=time.process_time_ns();branch=apply(task,pool,domain,set(pats),valid);elapsed_b=time.process_time_ns()-start
        coverage=branch["coverage_pair"]
        start=time.process_time_ns()
        units={t["trajectory_id"]:extract(t,set(pats)) if valid else [] for t in pool}
        grounded,why,gpairs=select(units,coverage);elapsed_g=time.process_time_ns()-start
        if not valid:why="unrecognized_policy_version"
        bp=branch["pairs"]
        B=next(x for x in bp if x["ids"]==coverage)
        S=next(x for x in bp if x["ids"]==branch["selected_pair"])
        tc={k:sum(k in p["types"] for p in bp) for k in WIT_TYPES}
        cnt={"pool_size":len(pool),"possible_pairs":len(bp),"grounded_units":sum(len(t) for t in units.values()),"traces_with_unit":sum(bool(t) for t in units.values()),
             "two_sided_pairs":sum(p["two_sided"] for p in gpairs),"aligned_facet_pairs":sum(bool(p["matched_distinct_observations"]) for p in gpairs),
             "witnessed_pairs":sum(bool(p["types"]) for p in bp),"admissible_witnessed_pairs":sum(bool(p["types"]) and p["meets_guard"] for p in bp)}
        summary={"task_id":task,"domain":domain,"input":rel,"input_sha256":expected,"policy_recognized":valid,"coverage_pair":coverage,"grounded_pair":grounded,
                 "grounded_reason":why,"branch_pair":branch["selected_pair"],"branch_reason":branch["decision"],"counts":cnt,"witness_counts_by_type":tc,
                 "baseline_witnessed":bool(B["types"]),"branch_selected_witnessed":bool(S["types"]),
                 "branch_selected_baseline_features_retained":S["retained_baseline_features"],"baseline_features_total":S["baseline_feature_count"]}
        summaryrows.append(summary)
        rawrows.append({"task_id":task,"input_sha256":expected,"policy_anchors":{p["id"]:p["text"] for p in d["policy"] if p["id"] in {u["policy_id"] for xs in units.values() for u in xs}},
            "candidates":[{"trajectory_id":t["trajectory_id"],"index_in_source_pool":i+1} for i,t in enumerate(pool)],
            "trace_units":units,"all_grounded_pair_scores":gpairs,"all_branch_candidates":bp})
        times.append({"task_id":task,"branch_with_coverage_ns":elapsed_b,"grounded_on_shared_coverage_ns":elapsed_g,"source_bytes":len(raw)})
    assert len(summaryrows)==len({r["task_id"] for r in summaryrows})==18
    groups={"all":group(summaryrows)}
    groups.update({domain:group([r for r in summaryrows if r["domain"]==domain]) for domain in sorted({r["domain"] for r in summaryrows})})
    save(BASE/"selected_pairs.json",{"design_lock_sha256":h((BASE/"design.lock.json").read_bytes()),"groups":groups,"rows":summaryrows})
    save(BASE/"evidence_index.json",{"selected_pairs_sha256":h((BASE/"selected_pairs.json").read_bytes()),"tasks":rawrows})
    if not (BASE/"cost.json").exists():save(BASE/"cost.json",{"human_or_model_access":"No model calls; method code reads Support only. Single local process_time_ns sample.","rows":times})
    print(json.dumps(groups["all"],ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["register","run"]);op=p.parse_args()
    if op.stage=="register":preregister()
    else:run()
