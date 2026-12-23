"""Deterministic candidate selector using evidence of alternate execution paths and a fixed coverage guard."""
from itertools import combinations
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/"selection"))
from compare import observe
from select_pairs import choose, describe

WRITE_PREFIX=("book_","cancel_","update_","modify_","return_","exchange_","send_certificate")
PRIORITY={"return_route":3,"same_object_receipt":2,"write_and_pure_handoff":1}


def trace_facts(t,pol,domain):
    observed=observe(t,pol)
    last={(a["op"],a["object"]):a for a in observed}
    positives=[a for a in observed if a["outcome"]=="positive_receipt"]
    handoff=None;events=t["events"]
    if len(events)>=2:
        call,reply=events[-2:]
        if (not any(e.get("role")=="assistant" and e.get("tool","").startswith(WRITE_PREFIX) for e in events)
                and call.get("role")=="assistant" and call.get("tool")=="transfer_to_human_agents"
                and reply.get("role")=="tool" and reply.get("tool")==call["tool"] and reply.get("result")=="Transfer successful"):
            pid="p015" if domain=="airline" else "p017"
            if pid in pol:handoff={"policy":pid,"call":call["id"],"receipt":reply["id"]}
    return {"id":t["trajectory_id"],"last":last,"positives":positives,"handoff":handoff}


def witnesses(a,b):
    found=[]
    def anchor(t,r):
        return {"trace":t["id"],"scope_policy":r["scope_policy"],"operation":r["op"],"object":r["object"],"call":r["call"],"receipt":r["receipt"],"receipt_class":r["outcome"]}
    for obj in sorted(a["last"].keys() & b["last"].keys()):
        x=a["last"][obj];y=b["last"][obj]
        if x["route"] and y["route"] and {x["route"]["route"],y["route"]["route"]}=={"original","alternate_existing_gift_card"}:
            found.append({"type":"return_route","level":"same_object","sides":[anchor(a,x)|{"route":x["route"]},anchor(b,y)|{"route":y["route"]}]})
        if {x["outcome"],y["outcome"]}=={"explicit_error","positive_receipt"}:
            found.append({"type":"same_object_receipt","level":"same_object","sides":[anchor(a,x),anchor(b,y)]})
    for pos,other in [(a,b),(b,a)]:
        if pos["positives"] and other["handoff"]:
            # One concrete positive receipt suffices. Multiple failures or positives add no preference.
            found.append({"type":"write_and_pure_handoff","level":"same_task",
                          "sides":[anchor(pos,pos["positives"][0]),{"trace":other["id"],**other["handoff"]}]})
    return found


def rank_pairs(coverage_by_id,baseline,pair_witnesses):
    baseline=tuple(sorted(baseline));base_atoms=set.union(*(coverage_by_id[k] for k in baseline))
    pairs=[]
    for ab,w in sorted(pair_witnesses.items()):
        atoms=set.union(*(coverage_by_id[k] for k in ab))
        retained=len(base_atoms & atoms);kinds=sorted({x["type"] for x in w})
        pairs.append({"ids":list(ab),"types":kinds,"union_features":len(atoms),"baseline_feature_count":len(base_atoms),
                      "retained_baseline_features":retained,"meets_guard":bool(base_atoms) and 4*retained>=3*len(base_atoms),
                      "baseline_features_lost":sorted(base_atoms-atoms),"witnesses":w})
    base=next(r for r in pairs if tuple(r["ids"])==baseline)
    possible=[r for r in pairs if r["types"]]
    admissible=[r for r in possible if r["meets_guard"]]
    if base["types"]:
        return list(baseline),"baseline_already_witnessed",pairs
    if not possible:
        return list(baseline),"no_observed_branch_witness",pairs
    if not admissible:
        return list(baseline),"no_witness_preserves_coverage",pairs
    def score(r):
        return (r["retained_baseline_features"],r["union_features"],
                max(PRIORITY[k] for k in r["types"]),len(set(r["ids"]) & set(baseline)))
    best=max(score(r) for r in admissible)
    winner=next(r for r in admissible if score(r)==best)
    return winner["ids"],"witness_with_coverage_guard",pairs


def apply(task,pool,domain,policy,validated_policy):
    baseline=choose(task,pool)["coverage"]
    cov={t["trajectory_id"]:describe(t)[0] for t in pool}
    if validated_policy:
        facts={t["trajectory_id"]:trace_facts(t,policy,domain) for t in pool}
        paired={ab:witnesses(facts[ab[0]],facts[ab[1]]) for ab in combinations(sorted(facts),2)}
    else:
        paired={ab:[] for ab in combinations(sorted(cov),2)}
    selected,reason,pairs=rank_pairs(cov,baseline,paired)
    if not validated_policy:reason="unrecognized_policy_version"
    return {"coverage_pair":baseline,"selected_pair":selected,"decision":reason,"pairs":pairs}
