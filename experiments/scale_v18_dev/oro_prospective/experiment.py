"""Run the twelve-task registered ORO replication with frozen original prompts."""

import ast
from collections import Counter
import importlib.util
import os
from pathlib import Path
import sys

import duckdb

from register import BOUNDARY, DEVELOPMENT, EXP, HERE, digest, put
from source import assets, native, projection, read, registered, wire

method_spec=importlib.util.spec_from_file_location("v16_frozen_prompts",DEVELOPMENT/"run.py")
frozen=importlib.util.module_from_spec(method_spec)
method_spec.loader.exec_module(frozen)
lib=frozen.lib
ENGINE=frozen.ENGINE
key=lib.key
lib.RUN=lib.shared.RUN=ENGINE.RUN=HERE
lib.wk.jdir=lambda _:HERE
plan, registered_tasks=registered()
ARMS=plan["arms"]
LIMIT=plan["limits"]
lib.ARMS=ENGINE.arms=ARMS


def text_constant(path,name):
    for entry in ast.parse(path.read_text()).body:
        if isinstance(entry,ast.Assign) and any(isinstance(x,ast.Name) and x.id==name for x in entry.targets):
            return ast.literal_eval(entry.value)
    raise ValueError(f"Missing frozen constant {name}")


COMMON=text_constant(BOUNDARY,"COMMON")
WORDING=text_constant(BOUNDARY,"BOUNDARY")


def input_spec():
    spec=frozen.specification()
    assert spec["endpoints"]==plan["endpoints"]
    return spec


def prepared(phase,packet):
    h=lib.makejob(phase,packet,[])
    pre=read(HERE/"preflight"/phase/(h+".json"))
    assert pre["limit_bytes"]==LIMIT["request_bytes"]
    return h,pre["status"]


def prepare():
    assert lib.wk.MODEL==LIMIT["model"]
    selection=read(HERE/"selection.json")["tasks"]
    raw=assets()["trajectories"]
    indexes={}
    with duckdb.connect() as db:
        for row in registered_tasks:
            task=row["task"]
            record=selection[task]
            part=record["choice"]
            indexes[task]={}
            if part is None:
                indexes[task]={a:None for a in ARMS}
                continue
            held_out=row["held_out_query"]
            projections={}
            for slot in {s for method in ("random","coverage","evidence") for s in part[method]["pair"]}:
                meta=record["tracks"][slot]
                who=meta["identity"]
                assert held_out["episode"]!=who["episode"] and held_out["agent"]!=who["agent"]
                assert set(held_out["models_observed"]).isdisjoint(who["models_observed"])
                events,material=native(db,raw,task,who)
                import hashlib
                assert hashlib.sha256(wire(events)).hexdigest()==meta["visible_sha256"]
                candidate,_=projection(events,material,"historical_1")
                assert len(wire(candidate))==meta["projection_bytes"]
                projections[slot]=candidate
            for arm in ARMS:
                method="evidence" if arm.startswith("evidence_") else arm
                chosen=part[method]["pair"]
                assert len(chosen)==2
                support=[{**projections[k],"id":f"historical_{i}"} for i,k in enumerate(chosen,1)]
                prompt=lib.wk.GEN+" "+frozen.GENERIC+COMMON+(WORDING if arm=="evidence_boundary" else "")
                h,status=prepared("gen",{"instruction":prompt,"input":input_spec(),"support":support})
                assert status=="eligible"
                indexes[task][arm]=h
            eg,eb=[read(HERE/"gen_inputs"/(indexes[task][a]+".json")) for a in ("evidence_generic","evidence_boundary")]
            assert eg["input"]==eb["input"] and eg["support"]==eb["support"]
            assert eb["instruction"]==eg["instruction"]+WORDING
    put(HERE/"gen_index.json",indexes)
    lib.lock("design",[Path(__file__),HERE/"registration.lock.json",HERE/"protocol.json",HERE/"roster.json",
                       HERE/"source.py",HERE/"selection.json",HERE/"selection_costs.json",HERE/"gen_index.json",
                       DEVELOPMENT/"run.py",DEVELOPMENT/"expanded.py",BOUNDARY,*lib.prepped("gen")])
    print("sealed generation",len(indexes)*len(ARMS),"slots,",len(ENGINE.documents("gen")),"unique requests",flush=True)


def generate():
    lib.verify("design")
    ENGINE.call_all("gen",LIMIT["workers"])
    saved={}
    for task,arms in read(HERE/"gen_index.json").items():
        saved[task]={}
        for arm,h in arms.items():
            output,missing=ENGINE.outcome("gen",h)
            criteria=output["criteria"] if output else None
            assert not criteria or max(len(x["rule"].split()) for x in criteria)<=LIMIT["rule_words"]
            saved[task][arm]={"gen_id":h,"rubric":criteria,"gen_missing":missing}
    put(HERE/"rubrics.json",saved)
    lib.lock("generation",[HERE/"design.lock.json",HERE/"rubrics.json",*ENGINE.stage_files("gen")])
    print("sealed generation outcomes",dict(Counter(r["gen_missing"] for a in saved.values() for r in a.values())),flush=True)


def freeze_reference():
    paths=[HERE/"reference"/f"part{i}.json" for i in range(1,4)]
    keys=set()
    shards=read(HERE/"roster.json")["reference_shards"]
    lookup={r["task"]:r["held_out_query"]["episode"] for r in registered_tasks}
    for part in paths:
        blob=read(part)
        assert blob["shard"]==part.stem and set(shards[part.stem])=={r["task"] for r in blob["rows"]}
        assert len(blob["rows"])==16
        for row in blob["rows"]:
            k=(row["task"],row["query"],row["endpoint"])
            assert k not in keys and lookup[k[0]]==k[1] and k[2] in plan["endpoints"]
            assert row["state"] in ("satisfied","violated","not_applicable","unknown")
            assert row["strength"] in ("direct","scope_sensitive","unavailable")
            assert isinstance(row["witness_events"],list) and row["reason"]
            keys.add(k)
    assert len(keys)==48
    put(HERE/"reference.lock.json",{"registration_sha256":digest(HERE/"registration.lock.json"),
         "files":{str(p.relative_to(HERE)):digest(p) for p in paths}})
    print("sealed",len(keys),"independent reference cells",flush=True)


def score_inputs():
    lib.verify("generation")
    ref=read(HERE/"reference.lock.json")
    assert ref["registration_sha256"]==digest(HERE/"registration.lock.json")
    assert all(digest(HERE/k)==v for k,v in ref["files"].items())
    raw=assets()["trajectories"]
    frozen_rules=read(HERE/"rubrics.json")
    indexes={}; slots=[]
    with duckdb.connect() as db:
        for row in registered_tasks:
            task,who=row["task"],row["held_out_query"]
            snapshot,omissions=projection(*native(db,raw,task,who),"current")
            common={"input":input_spec(),"instruction":frozen.JUDGE,"queries":[snapshot]}
            indexes[task]={"episode":who["episode"],"digest":key(common),"projection_bytes":len(wire(snapshot)),
                           "omissions":omissions,"event_ids":[p[0] for p in snapshot["events"]]}
            for arm,out in frozen_rules[task].items():
                h,_=prepared("score",{**common,"rubric":out["rubric"]}) if out["rubric"] else (None,None)
                slots.append({"task":task,"query":who["episode"],"arm":arm,"score_id":h,
                              "gen_id":out["gen_id"],"generation_missing":out["gen_missing"]})
    assert len(slots)==48
    put(HERE/"score_index.json",slots)
    put(HERE/"query_index.json",indexes)
    lib.lock("scoring_inputs",[HERE/"generation.lock.json",HERE/"reference.lock.json",HERE/"score_index.json",
                                HERE/"query_index.json",*lib.prepped("score")])
    print("sealed scoring",len(slots),"slots,",len(ENGINE.documents("score")),"unique eligible requests",flush=True)


def score():
    lib.verify("scoring_inputs")
    ENGINE.call_all("score",LIMIT["workers"])
    slots=read(HERE/"score_index.json")
    out=[]
    for p in slots:
        response,missing=ENGINE.outcome("score",p["score_id"])
        values=response["judgments"] if response else [
            {"endpoint":ep,"state":None,"evidence":[],"reason":None} for ep in plan["endpoints"]]
        out.extend({**p,**{k:row[k] for k in ("endpoint","state","evidence","reason")},
                    "missing":p["generation_missing"] or missing} for row in values)
    assert len(out)==192
    put(HERE/"predictions.json",out)
    gen=read(HERE/"gen_index.json")
    costs={"generation":lib.account("gen",[(a,h) for arms in gen.values() for a,h in arms.items()]),
           "scoring":lib.account("score",[(r["arm"],r["score_id"]) for r in slots]),
           "common_selection_costs":read(HERE/"selection_costs.json")}
    put(HERE/"costs.json",costs)
    lib.lock("predictions",[HERE/"scoring_inputs.lock.json",HERE/"predictions.json",HERE/"costs.json",*ENGINE.stage_files("score")])
    print("sealed predictions",len(out),dict(Counter(p["missing"] for p in out)),flush=True)


if __name__=="__main__":
    os.environ.setdefault("SCALE_JOB_WORK",str(HERE/"_work"))
    command=sys.argv[1]
    if command=="evaluate":
        freeze_reference()
        score_inputs()
        score()
    else:
        {"prepare":prepare,"generate":generate,"freeze_reference":freeze_reference,"score_inputs":score_inputs,"score":score}[command]()
