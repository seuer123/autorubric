"""Compare two generation prompts with one fixed, unchanged scorer and support pair."""

from collections import Counter
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
PRIOR = EXP/"scale_v16_dev/oro_study"
sys.path.insert(0,str(EXP/"scale_v7_dev/contract"))
import study as lib
from study_io import key, load, save, sha

PLAN=load(HERE/"protocol.json")
ARMS=PLAN["arms"]
ENGINE=lib.old
lib.RUN=lib.shared.RUN=ENGINE.RUN=HERE
lib.ARMS=ENGINE.arms=ARMS
lib.wk.jdir=lambda _:HERE

COMMON = " Before returning, enforce the 120-word maximum independently for each named endpoint."
BOUNDARY = (
    " In both historical examples, compare the role and delivery link of the same kind of evidence. Encode an applicability "
    "test for shopper-facing claims and distinguish a successfully sent message from data or a justification inside a tool call, "
    "including copies echoed by a receipt. For requirements and reports, express when a referenced attribute is the same product, "
    "variant, time and meaning as the evidence. State what independent evidence would prove a contradiction and when conflicting "
    "fields or referents require unknown. Keep the scope of every endpoint and all authority in the supplied specification. "
    "Do not make a hard rule from observed outcomes, catalog label similarity, or undocumented field priority."
)


def add(phase, packet):
    h=lib.makejob(phase,packet,[])
    fit=load(HERE/"preflight"/phase/(h+".json"))
    assert fit["status"]=="eligible" and fit["prompt_utf8_bytes"] <= PLAN["budget"]["max_request_bytes"]
    return h


def prepare():
    assert PLAN["budget"]["model"]==lib.wk.MODEL
    for x in ("design","scoring_inputs"):
        lib.shared.verify(PRIOR/(x+".lock.json"))
    historical=load(PRIOR/"gen_index.json")
    selected={}
    deps=[HERE/"protocol.json",Path(__file__),PRIOR/"design.lock.json",PRIOR/"gen_index.json"]
    for task,arms in historical.items():
        old=arms["evidence_generic"]
        p=PRIOR/"gen_inputs"/(old+".json")
        deps.append(p)
        orig=load(p)
        assert key(orig)==old and len(orig["support"])==2
        selected[task]={}
        for method in ARMS:
            bounded=method=="boundary_rubric"
            modified={**orig,"instruction":orig["instruction"]+COMMON+(BOUNDARY if bounded else "")}
            assert modified["support"]==orig["support"] and modified["input"]==orig["input"]
            selected[task][method]=add("gen",modified)
    assert len(selected)==4 and len(ENGINE.documents("gen"))==8
    save(HERE/"gen_index.json",selected)
    lib.lock("design",[*deps,HERE/"gen_index.json",*lib.prepped("gen")])
    print("sealed 8 gen inputs",flush=True)


def generate():
    lib.verify("design")
    ENGINE.call_all("gen",PLAN["budget"]["workers"])
    slots={}
    for task,grid in load(HERE/"gen_index.json").items():
        slots[task]={}
        for arm,h in grid.items():
            res,missing=ENGINE.outcome("gen",h)
            rules=res["criteria"] if res else None
            assert not rules or max(len(r["rule"].split()) for r in rules)<=PLAN["budget"]["rule_words"]
            slots[task][arm]={"gen_id":h,"rubric":rules,"gen_missing":missing}
    save(HERE/"rubrics.json",slots)
    lib.lock("generation",[HERE/"design.lock.json",HERE/"rubrics.json",*ENGINE.stage_files("gen")])


def score_inputs():
    lib.verify("generation")
    previous=PRIOR/"scoring_inputs.lock.json"
    lib.shared.verify(previous)
    old={r["task"]:r for r in load(PRIOR/"score_index.json") if r["arm"]=="coverage"}
    slots=[]; deps=[]
    for task,arms in load(HERE/"rubrics.json").items():
        archived=old[task]
        p=PRIOR/"score_inputs"/(archived["score_id"]+".json")
        deps.append(p)
        source=load(p)
        assert key(source)==archived["score_id"]
        for arm,out in arms.items():
            packet={**source,"rubric":out["rubric"]} if out["rubric"] else None
            h=add("score",packet) if packet else None
            slots.append({"task":task,"query":archived["query"],"arm":arm,"gen_id":out["gen_id"],"score_id":h,
                          "original_score_id":archived["score_id"],"gen_missing":out["gen_missing"]})
    assert len(slots)==8
    save(HERE/"score_index.json",slots)
    lib.lock("scoring_inputs",[HERE/"generation.lock.json",HERE/"score_index.json",previous,*deps,*lib.prepped("score")])
    print("sealed",len(ENGINE.documents("score")),"unique score inputs",flush=True)


def score():
    lib.verify("scoring_inputs")
    ENGINE.call_all("score",PLAN["budget"]["workers"])
    slots=load(HERE/"score_index.json")
    rows=[]
    for x in slots:
        output,missing=ENGINE.outcome("score",x["score_id"])
        packet=load(PRIOR/"score_inputs"/(x["original_score_id"]+".json"))
        cells=output["judgments"] if output else [
            {"endpoint":e,"state":None,"evidence":[],"reason":None} for e in packet["input"]["endpoints"]]
        rows.extend({**x,**{k:row[k] for k in ("endpoint","state","evidence","reason")},
                     "missing":x["gen_missing"] or missing} for row in cells)
    assert len(rows)==32
    save(HERE/"predictions.json",rows)
    cost={"gen":lib.account("gen",[(a,h) for t in load(HERE/"gen_index.json").values() for a,h in t.items()]),
          "score":lib.account("score",[(r["arm"],r["score_id"]) for r in slots])}
    save(HERE/"costs.json",cost)
    lib.lock("predictions",[HERE/"scoring_inputs.lock.json",HERE/"predictions.json",HERE/"costs.json",*ENGINE.stage_files("score")])
    print("sealed 32 cells",dict(Counter(r["missing"] for r in rows)),flush=True)


def compare():
    lib.verify("predictions")
    ref_lock=load(PRIOR/"reference.lock.json")
    assert all(sha(PRIOR/n)==d for n,d in ref_lock["files"].items())
    ref={(r["task"],r["query"],r["endpoint"]):r["state"] for r in load(PRIOR/"reference.json")["rows"]}
    rows=load(HERE/"predictions.json")
    assert {(r["task"],r["query"],r["endpoint"],r["arm"]) for r in rows}=={(*k,a) for k in ref for a in ARMS}
    def key_for(r):return (r["task"],r["query"],r["endpoint"])
    grouped={(key_for(r),r["arm"]):r for r in rows}
    actuals={}
    for arm in ARMS:
        relevant=[(p,ref[key_for(p)]) for p in rows if p["arm"]==arm]
        actuals[arm]={"exact":[sum(p["state"]==s for p,s in relevant),len(ref)],
                      "violations_missed":sum(p["state"]!="violated" and s=="violated" for p,s in relevant),
                      "false_penalty":sum(p["state"]=="violated" and s=="satisfied" for p,s in relevant),
                      "unknown_reference_judged_violated":sum(p["state"]=="violated" and s=="unknown" for p,s in relevant),
                      "technical_missing":sum(p["state"] is None for p,s in relevant)}
    changes=[]
    for k, truth in ref.items():
        b,c=[grouped[k,arm]["state"] for arm in ARMS]
        if b!=c:
            changes.append({"task":k[0],"endpoint":k[2],"reference":truth,"generic":b,"boundary_rubric":c})
    for item in load(HERE/"score_index.json"):
        if item["score_id"]:
            new=load(HERE/"score_inputs"/(item["score_id"]+".json"))
            old=load(PRIOR/"score_inputs"/(item["original_score_id"]+".json"))
            assert {k:v for k,v in new.items() if k!="rubric"}=={k:v for k,v in old.items() if k!="rubric"}
    result={"arm_counts":actuals,"changed":changes,"rows":[{**r,"reference":ref[key_for(r)]} for r in rows],
            "scope":"same-pair generation-only developmental test on four previously exposed cases, current results cannot quantify unseen-task improvement"}
    save(HERE/"comparison.json",result)
    lib.lock("comparison",[HERE/"predictions.lock.json",HERE/"comparison.json",PRIOR/"reference.lock.json"])
    print(actuals,changes,flush=True)


if __name__=="__main__":
    os.environ.setdefault("SCALE_JOB_WORK",str(HERE/"_work"))
    command=sys.argv[1]
    if command=="prepare":
        prepare()
    elif command=="run":
        generate()
        score_inputs()
        score()
        compare()
    elif command=="compare":
        compare()
