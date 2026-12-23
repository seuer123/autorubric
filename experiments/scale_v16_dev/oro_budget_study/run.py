"""Development replication of the same selector and prompts on five native price cases."""

from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import sys

import duckdb

from source import CENSUS, HERE, LEGACY, blob_sha, data_file, projection, read_track, roster, stable

adapter = importlib.util.spec_from_file_location("oro_v16_comparison", LEGACY / "run.py")
base = importlib.util.module_from_spec(adapter)
adapter.loader.exec_module(base)

lib, ENGINE, wk = base.lib, base.ENGINE, base.lib.wk
lib.RUN = lib.shared.RUN = ENGINE.RUN = base.HERE = HERE
wk.jdir = lambda _: HERE
ARMS = base.ARMS
LIMITS = base.LIMITS
base.PLAN = {**base.PLAN, "endpoints": {"budget": base.PLAN["endpoints"]["budget"]}}


def add(phase, packet):
    h = lib.makejob(phase, packet, [])
    p = lib.load(HERE / "preflight" / phase / (h+".json"))
    assert p["prompt_utf8_bytes"] <= LIMITS["request_bytes"] and p["status"] == "eligible"
    return h


def prepare():
    selection = lib.load(HERE/"selection.json")
    prepared={}
    asset=data_file()
    with duckdb.connect() as db:
        for task,row in selection.items():
            grid={}
            for arm in ARMS:
                choices = row["choices"]["evidence" if arm.startswith("evidence_") else arm]["pair"]
                views=[]
                for i,slot in enumerate(choices,1):
                    identity=row["roles"][slot]
                    view,_=projection(*read_track(db,asset,task,identity),f"historical_{i}")
                    views.append(view)
                prompt=wk.GEN+" "+(base.CONDITIONAL if arm=="evidence_conditional" else base.GENERIC)
                grid[arm]=add("gen",{"instruction":prompt,"input":base.specification(),"support":views})
            prepared[task]=grid
    lib.save(HERE/"gen_index.json",prepared)
    lib.lock("design",[Path(__file__),HERE/"source.py",HERE/"selection.json",HERE/"selection_cost.json",HERE/"gen_index.json",
                       LEGACY/"run.py",LEGACY/"protocol.json",LEGACY/"select_cases.py",LEGACY/"materials.py",
                       CENSUS/"recovery_roles.json",CENSUS/"control_nominations.json",*lib.prepped("gen")])
    print("gen:",sum(map(len,prepared.values())),"logical",len(ENGINE.documents("gen")),"physical",flush=True)


def score_inputs():
    lib.verify("generation")
    assets=data_file()
    roles=roster()
    slots=[]
    common={}
    with duckdb.connect() as db:
        for task,arms in lib.load(HERE/"rubrics.json").items():
            for cohort,q in roles[task]["held"]:
                query=q["episode"]
                observed,_=projection(*read_track(db,assets,task,q),"current")
                packet={"instruction":base.JUDGE,"input":base.specification(),"queries":[observed]}
                common[query]=base.key(packet)
                for arm, gen in arms.items():
                    h=add("score",{**packet,"rubric":gen["rule"]}) if gen["rule"] else None
                    slots.append({"task":task,"query":query,"arm":arm,"gen_id":gen["gen_id"],"score_id":h,
                                  "gen_missing":gen["gen_missing"]})
    assert len(slots)==20 and len(common)==5
    lib.save(HERE/"score_index.json",slots)
    lib.save(HERE/"query_digests.json",common)
    lib.lock("scoring_inputs",[HERE/"generation.lock.json",HERE/"score_index.json",HERE/"query_digests.json",*lib.prepped("score")])
    print("score:",len(slots),"logical",len(ENGINE.documents("score")),"physical",flush=True)


def score():
    lib.verify("scoring_inputs")
    ENGINE.call_all("score",LIMITS["workers"])
    slots = lib.load(HERE/"score_index.json")
    predictions=[]
    for row in slots:
        result, missing=ENGINE.outcome("score",row["score_id"])
        if result:
            cell,=result["judgments"]
            assert cell["endpoint"]=="budget"
        else:
            cell={"state":None,"evidence":[],"reason":None}
        predictions.append({**row,**{k:cell[k] for k in ("state","evidence","reason")},
                            "technical_missing":row["gen_missing"] or missing})
    lib.save(HERE/"predictions.json",predictions)
    costs={"gen":lib.account("gen",[(a,h) for r in lib.load(HERE/"gen_index.json").values() for a,h in r.items()]),
           "score":lib.account("score",[(r["arm"],r["score_id"]) for r in slots])}
    lib.save(HERE/"costs.json",costs)
    lib.lock("predictions",[HERE/"scoring_inputs.lock.json",HERE/"predictions.json",HERE/"costs.json",*ENGINE.stage_files("score")])
    print("sealed",len(predictions),dict(Counter(p["technical_missing"] for p in predictions)),flush=True)


def compare():
    lib.verify("predictions")
    truth={}
    for row in json.loads((CENSUS/"recovery_roles.json").read_bytes())["tasks"]:
        truth[row["Q"]["episode"]]="violated"
    for row in json.loads((CENSUS/"control_nominations.json").read_bytes())["tasks"].values():
        truth[row["Q_compliant"]["episode"]]="satisfied"
    lessons={}
    predictions=lib.load(HERE/"predictions.json")
    assert {(p["query"],p["arm"]) for p in predictions}=={(q,a) for q in truth for a in ARMS}
    for arm in ARMS:
        rows=[p for p in predictions if p["arm"]==arm]
        lessons[arm]={"miss":[sum(p["state"]!="violated" and truth[p["query"]]=="violated" for p in rows),3],
                      "false_penalty":[sum(p["state"]=="violated" and truth[p["query"]]=="satisfied" for p in rows),2],
                      "explicit_abstention":sum(p["state"]=="unknown" for p in rows),
                      "technical_missing":sum(p["state"] is None for p in rows)}
    stable(HERE/"comparison.json",{"scope":"Development error-enriched same-model isolated evaluation. Three true over-budget events on three tasks; on two tasks there is also a distinct compliant order. No prevalence inference or primary-test result.",
                                    "arm_summary":lessons,"rows":[{**p,"reference":truth[p["query"]]} for p in predictions]})
    lib.lock("comparison",[HERE/"predictions.lock.json",HERE/"comparison.json",
                           CENSUS/"recovery_roles.json",CENSUS/"control_nominations.json"])
    print(lessons,flush=True)


if __name__=="__main__":
    os.environ.setdefault("SCALE_JOB_WORK",str(HERE/"_work"))
    action=sys.argv[1]
    if action=="prepare":
        prepare()
    elif action=="compare":
        compare()
    elif action=="run":
        base.generate()
        score_inputs()
        score()
        compare()
    else:
        raise ValueError(action)
