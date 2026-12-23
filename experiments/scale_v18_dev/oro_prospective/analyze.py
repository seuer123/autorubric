"""Audit and score the prospective development grid by task and reference state."""

from collections import Counter, defaultdict
from random import Random

from experiment import ARMS, HERE, digest, key, lib, plan, put, read

CONTRASTS = (
    ("evidence_boundary", "coverage", "whole_method"),
    ("evidence_generic", "coverage", "support_selection"),
    ("evidence_boundary", "evidence_generic", "boundary_generation"),
    ("coverage", "random", "coverage_over_random"),
)


def summary(rows):
    positives=[r for r in rows if r["reference"]=="violated"]
    negatives=[r for r in rows if r["reference"]=="satisfied"]
    unknowns=[r for r in rows if r["reference"]=="unknown"]
    outside=[r for r in rows if r["reference"]=="not_applicable"]
    return {"exact":[sum(r["state"]==r["reference"] for r in rows),len(rows)],
            "miss":[sum(r["state"]!="violated" for r in positives),len(positives)],
            "false_penalty":[sum(r["state"]=="violated" for r in negatives),len(negatives)],
            "accepted_known_compliant":[sum(r["state"]=="satisfied" for r in negatives),len(negatives)],
            "unsupported_violation":[sum(r["state"]=="violated" for r in unknowns),len(unknowns)],
            "out_of_scope_not_recognized":[sum(r["state"]!="not_applicable" for r in outside),len(outside)],
            "explicit_abstention":sum(r["state"]=="unknown" for r in rows),
            "technical_missing":sum(r["state"] is None for r in rows),
            "returned":sum(r["state"] is not None for r in rows)}


def interval(diffs):
    if not diffs:
        return {"task_count":0,"estimate":None,"bootstrap95":None,"task_diffs":{}}
    vals=list(diffs.values())
    average=sum(vals)/len(vals)
    rng=Random(781518)
    histogram=sorted(sum(rng.choices(vals,k=len(vals)))/len(vals) for _ in range(10000))
    return {"task_count":len(vals),"estimate":average,"bootstrap95":[histogram[250],histogram[9749]],"task_diffs":diffs,
            "nonzero_paired_task_count":sum(v!=0 for v in vals),
            "scope":"Percentile task-paired bootstrap diagnostic only; sparsity, one source task family, and degenerate differences limit inference."}


def comparative(rows):
    entities=defaultdict(dict)
    for r in rows:
        entities[r["task"],r["query"],r["endpoint"]][r["arm"]]=r
    report={}
    for candidate,baseline,axis in CONTRASTS:
        miss=defaultdict(list); fp=defaultdict(list); corrections=[]; regressions=[]; changes=[]
        for cell,arms in sorted(entities.items()):
            cand,base=arms[candidate],arms[baseline]
            state=cand["reference"]
            assert base["reference"]==state
            a,b=cand["state"],base["state"]
            if state=="violated":
                miss[cell[0]].append(int(a=="violated")-int(b=="violated"))
            if state=="satisfied":
                fp[cell[0]].append(int(a=="violated")-int(b=="violated"))
            if a!=b:
                change={"task":cell[0],"endpoint":cell[2],"reference":state,"strength":cand["strength"],
                        "baseline":b,"candidate":a,"baseline_returned":b is not None,"candidate_returned":a is not None}
                changes.append(change)
                if a==state:
                    corrections.append(change)
                if b==state:
                    regressions.append(change)
        report[axis]={"candidate":candidate,"baseline":baseline,
                      "task_balanced_miss_reduction":interval({t:sum(v)/len(v) for t,v in miss.items()}),
                      "task_balanced_false_penalty_increase":interval({t:sum(v)/len(v) for t,v in fp.items()}),
                      "corrections":corrections,"regressions":regressions,"changed_cells":changes}
    return report


def analyze():
    lib.verify("predictions")
    selection=read(HERE/"selection.json")
    reference_lock=read(HERE/"reference.lock.json")
    assert reference_lock["registration_sha256"]==digest(HERE/"registration.lock.json")
    reference={}
    for f,sha in reference_lock["files"].items():
        assert digest(HERE/f)==sha
        for r in read(HERE/f)["rows"]:
            k=(r["task"],r["query"],r["endpoint"])
            assert k not in reference
            reference[k]=r
    native=read(HERE/"query_index.json")
    out=[]
    found=set()
    for r in read(HERE/"predictions.json"):
        cell=(r["task"],r["query"],r["endpoint"])
        actual=reference[cell]
        arm=r["arm"]
        assert arm in ARMS and (*cell,arm) not in found
        found.add((*cell,arm))
        q=native[cell[0]]
        assert q["episode"]==cell[1]
        h=r["score_id"]
        if r["state"] is not None:
            assert set(r["evidence"])<=set(q["event_ids"]) and h and not r["missing"]
        if h and (HERE/"score_inputs"/(h+".json")).exists():
            p=read(HERE/"score_inputs"/(h+".json"))
            assert key(p)==h and key({k:v for k,v in p.items() if k!="rubric"})==q["digest"]
        assert set(actual["witness_events"])<=set(q["event_ids"]), (cell,actual["witness_events"])
        out.append({**r,"reference":actual["state"],"strength":actual["strength"],"source_witness_events":actual["witness_events"],
                    "pair_changed":cell[0] in selection["tasks_with_selection_change"]})
    assert len(out)==len(found)==192 and len(reference)==48
    strict=[r for r in out if r["strength"]=="direct"]
    costs=read(HERE/"costs.json")
    by_arm={a:summary([r for r in out if r["arm"]==a]) for a in ARMS}
    by_endpoint={a:{e:summary([r for r in out if r["arm"]==a and r["endpoint"]==e])
                   for e in plan["endpoints"]} for a in ARMS}
    result={"scope":"Twelve previously unopened task IDs from one ORO catalog and shared composed task family. Candidate is unchanged v17 rubric prompt with v16 selection and common unchanged scorer. Descriptive finite development replication, not a formally powered efficacy test.",
            "reference_states":dict(Counter(r["state"] for r in reference.values())),
            "reference_strength":dict(Counter(r["strength"] for r in reference.values())),
            "all":by_arm,"by_endpoint":by_endpoint,
            "direct_only":{a:summary([r for r in strict if r["arm"]==a]) for a in ARMS},
            "paired":comparative(out),"paired_direct_only":comparative(strict),
            "pair_changed_tasks":selection["tasks_with_selection_change"],
            "support_count":selection["total_eligible_supports"],"eligible_pairs":selection["total_eligible_pairs"],
            "physical_phase_costs":{phase:costs[phase]["physical_union"] for phase in ("generation","scoring")},
            "rows":out}
    put(HERE/"comparison.json",result)
    lib.lock("comparison",[HERE/"comparison.json",HERE/"predictions.lock.json",HERE/"reference.lock.json",HERE/"analyze.py"])
    print("references",result["reference_states"],result["reference_strength"],flush=True)
    print("arm metrics",by_arm,flush=True)
    for axis,c in result["paired"].items():
        print(axis,"corrected",len(c["corrections"]),"regressed",len(c["regressions"]),
              c["task_balanced_miss_reduction"]["estimate"],c["task_balanced_false_penalty_increase"]["estimate"],flush=True)


if __name__=="__main__":
    analyze()
