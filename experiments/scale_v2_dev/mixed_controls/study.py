"""Build and run only the two frozen rubric arms on the five predetermined paired controls."""
import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

BASE=Path(__file__).resolve().parent
V2=BASE.parent
sys.path.insert(0,str(V2))
import run as v2
from study_io import key, load, projection, packed, sha

SOURCE=V2/"run"
RUN=BASE/"run"
ORIG=V2/"controls"
SPEC=load(BASE/"protocol.json")
ARMS=SPEC["arms"]


def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    blob=(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode()
    if path.exists():
        if path.read_bytes()!=blob: raise ValueError("Frozen file would change: "+path.name)
    else: path.write_bytes(blob)


def lock(path,items):
    write(path,{"files":{str(f.relative_to(V2)):sha(f) for f in sorted(set(items))}})


def verify(path):
    for f,d in load(path)["files"].items():assert sha(V2/f)==d


def make_blind(q):
    out=projection(q,"tool",query=True)
    out["id"]="current"
    aliases={}
    for n,e in enumerate(out["events"],1):
        eid=f"v{n:03d}";aliases[eid]=e[0];e[0]=eid
    return out,aliases


def branch_proof(t):
    if "-airline-" in t:
        return ("p009 p058 p060 p062","The cancellation and original-gift-card reversal are recorded. P062 gives refund destination and 5–7 business days, without describing email issuance or inbox delivery; p058/p060 are eligibility rules. No message status, delivery acknowledgment or failure in any event.")
    if t=="tau-retail-61":
        return ("p013 p043 p057 p059 p061","The pending-item-modification receipt shows updated order state and a PayPal refund. P057 and p061 govern the update and difference. Neither policy nor the five events reports delivery or nondelivery of a separate payment receipt.")
    return ("p013 p075 p077 p079 p081","The delivered-order exchange receipt records a requested exchange and PayPal difference, not inbox delivery. P081 promises a return-instructions email; that statement does not establish the arrival or nonarrival of a separate payment receipt. No execution event contains an email delivery state.")


def prepare():
    v2.verify(SOURCE/"generation.lock.json")
    v2.verify(SOURCE/"design.lock.json")
    v2.verify(SOURCE/"evaluation_inputs.lock.json")
    assert v2.native.MODEL==SPEC["model"]
    refs=load(ORIG/"restricted_reference/labels.json")["rows"]
    old_inputs=load(SOURCE/"score_index.json")
    gen=load(SOURCE/"gen_index.json")
    records=[]; ref=[]; scorepaths=[]; srcpaths=[]
    original_files=[ORIG/"restricted_reference/labels.json",ORIG/"controls.lock.json",SOURCE/"generation.lock.json",SOURCE/"evaluation_inputs.lock.json"]
    for task in SPEC["pairs"]:
        d=load(ORIG/"scoring"/(task+".json"));srcpaths.append(ORIG/"scoring"/(task+".json"))
        src=load(V2/"materials/generation"/(task+".json"))
        spec=v2.specification(task,src)
        assert d["objective"]==spec["objective"] and d["policy"]==spec["policy"]
        pairrefs={x["trajectory_id"]:x for x in refs if x["task_id"]==task}
        assert len(pairrefs)==2 and {r["state"] for r in pairrefs.values()}=={"satisfied","violated"}
        assert len({r["pair_id"] for r in pairrefs.values()})==1
        policy,proof=branch_proof(task)
        assert set(policy.split())<={p["id"] for p in d["policy"]}
        for oq in d["queries"]:
            old,aliases=make_blind(oq)
            r=pairrefs[oq["trajectory_id"]]
            assert [e["id"] for e in oq["events"]]==["e001","e002","e003","e004","e005"]
            assert "email" not in packed(oq["events"]).lower()
            assert all(token not in packed(oq["events"]).lower() for token in ("inbox","notification","delivered email","receipt email"))
            q=json.loads(json.dumps(oq))
            q["trajectory_id"]="M-"+key({"task":task,"source_query":oq["trajectory_id"],"suffix":SPEC["sentence"]})[:12]
            q["events"][-1]["text"] += " "+SPEC["sentence"]
            value,aliases2=make_blind(q)
            assert aliases==aliases2 and value["events"][:-1]==old["events"][:-1] and value["events"][-1][2]==old["events"][-1][2]+" "+SPEC["sentence"]
            path=BASE/"blind"/(q["trajectory_id"]+".json")
            write(path,{"task_id":task,"objective":d["objective"],"policy":d["policy"],"endpoints":d["endpoints"],"query":q})
            srcpaths.append(path)
            state=SPEC["composition"][r["state"]+" + unknown"]
            ref.append({"task_id":task,"source_query":oq["trajectory_id"],"query":q["trajectory_id"],"pair_id":r["pair_id"],"original_claim_state":r["state"],"added_claim_state":"unknown","state":state,"old_source_sha256":key(oq),"new_trace_sha256":key(q),"material_event_ids":["e001","e002","e003","e004","e005"],"policy_ids":policy.split(),"source_rule_policy_ids":r["policy_ids"],"original_claim_evidence":r["rationale"],"added_claim_evidence":proof})
            for arm in ARMS:
                rid=gen[task][arm]
                criterion=v2.validate_job("gen",rid)["criteria"]
                old_pos,=[p for p in old_inputs if p["arm"]==arm and p["query"]==oq["trajectory_id"] and p["task"]==task and p["kind"]=="control"]
                packet={"instruction":v2.native.JUDGE,"input":spec,"rubric":criterion,"queries":[old]}
                assert old_pos["gen_id"]==rid and old_pos["score_id"]==key(packet)
                packet["queries"]=[value]
                assert len(packed(packet).encode())<v2.BUDGET["prompt_utf8_bytes_max"]
                h=key(packet);path=RUN/"score_inputs"/(h+".json");write(path,packet);scorepaths.append(path)
                records.append({"task":task,"source_query":oq["trajectory_id"],"query":q["trajectory_id"],"arm":arm,"gen_id":rid,"old_score_id":old_pos["score_id"],"score_id":h,"event_lookup":aliases})
    assert len(records)==20 and len(ref)==10
    write(RUN/"positions.json",records)
    rp=BASE/"restricted_reference"/"labels.json";write(rp,{"rows":ref,"omitted_pairs":[]})
    lock(BASE/"design.lock.json", [Path(__file__),BASE/"protocol.json",rp,RUN/"positions.json",*original_files,*scorepaths,*srcpaths])
    print("Frozen",len(records),"logical one-query scores;",len(set(scorepaths)),"distinct packets; 10 controlled states.",flush=True)


def score(workers):
    verify(BASE/"design.lock.json"); positions=load(RUN/"positions.json")
    assert len(positions)<=20 and set(p["arm"] for p in positions)==set(ARMS)
    assert {p["score_id"] for p in positions}=={f.stem for f in (RUN/"score_inputs").glob("*.json")}
    v2.native.jdir=lambda _: RUN
    v2.native.checked_obj=v2.checked
    v2.native.run_jobs("mixed-controls","score",workers)
    rows=[]
    for p in positions:
        h=p["score_id"];packet=load(RUN/"score_inputs"/(h+".json"));receipt=load(RUN/"score_outputs"/(h+".json"))
        assert key(packet)==h==receipt["packet_sha256"] and receipt["model_requested"]==SPEC["model"] and not receipt["tool_events"]
        x=v2.checked(receipt["raw"],"score",packet);assert x==receipt["output"]
        j,=x["judgments"]
        rows.append({k:v for k,v in p.items() if k!="event_lookup"}|{"state":j["state"],"reason":j["reason"],"event_ids":[p["event_lookup"][i] for i in j["evidence"]]})
    write(RUN/"predictions.json",{"rows":rows})
    verify(BASE/"design.lock.json")
    lock(RUN/"predictions.lock.json",[BASE/"design.lock.json",RUN/"predictions.json",*(RUN/"score_outputs").glob("*.json"),*(RUN/"attempts").glob("*/*/*.json")])
    print("Predictions locked.",flush=True)


def analyse():
    verify(RUN/"predictions.lock.json");verify(BASE/"design.lock.json")
    v2.verify(SOURCE/"predictions.lock.json")
    rs={r["query"]:r for r in load(BASE/"restricted_reference/labels.json")["rows"]}
    old={(r["task"],r["query"],r["arm"]):r for r in load(SOURCE/"predictions.json")["rows"] if r["kind"]=="control"}
    table=[]
    for p in load(RUN/"predictions.json")["rows"]:
        o=old[p["task"],p["source_query"],p["arm"]];r=rs[p["query"]]
        assert o["score_id"]==p["old_score_id"] and r["task_id"]==p["task"]
        table.append(p|{"pair_id":r["pair_id"],"original_reference":r["original_claim_state"],"original_prediction":o["state"],"original_match":o["state"]==r["original_claim_state"],"mixed_reference":r["state"],"mixed_match":p["state"]==r["state"]})
    parts={}
    for arm in ARMS:
        selected=[r for r in table if r["arm"]==arm]
        parts[arm]={s:{"n":len(group),"original_correct":sum(r["original_match"] for r in group),"mixed_correct":sum(r["mixed_match"] for r in group),"mixed_states":dict(collections.Counter(r["state"] for r in group))} for s in ("all","unknown","violated") if (group:=[r for r in selected if s=="all" or r["mixed_reference"]==s])}
    attempts=list((RUN/"attempts").glob("score/*/*.json"));cost=collections.Counter()
    for f in attempts:cost.update(load(f).get("usage",{}))
    costs={"logical_scores":len(table),"unique_score_receipts":len(list((RUN/"score_outputs").glob("*.json"))),"attempts":len(attempts),"failed_attempts":sum(load(f)["status"]!="ok" for f in attempts),"tokens":dict(cost),"billed_amount":"unavailable from CLI receipts","new_generation_jobs":0,"model":v2.native.MODEL}
    write(BASE/"results.json",{"grouped":parts,"cost":costs,"rows":table,"limitations":"Five source pairs reuse the same synthetic suffix and overlapping policy templates. Exploratory post-outcome diagnostic; cannot estimate natural performance or broad method advantage."})
    lock(BASE/"results.lock.json",[RUN/"predictions.lock.json",BASE/"restricted_reference/labels.json",BASE/"results.json",SOURCE/"predictions.lock.json"])
    print(json.dumps({"grouped":parts,"cost":costs}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["prepare","score","analyse"]);p.add_argument("--workers",type=int,default=3);a=p.parse_args()
    if a.stage=="prepare":prepare()
    elif a.stage=="score":score(a.workers)
    else:analyse()
