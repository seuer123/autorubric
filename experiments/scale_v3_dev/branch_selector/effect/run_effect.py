"""Generate/score only the preregistered Support-discordant cells. No reference reader in this executable."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
SELECT=HERE.parent
V3=SELECT.parent
V1=V3.parent/"scale_v1"
ROOT=V3.parents[1]
sys.path.insert(0,str(V1))
import run_study as native
from study_io import load, key, packed, sha
STANDARD=native.checked_obj
SPEC=load(HERE/"protocol.json")
ARMS=("coverage","branch")


def write(path,o):
    path.parent.mkdir(parents=True,exist_ok=True)
    blob=(json.dumps(o,indent=2,ensure_ascii=False)+"\n").encode()
    if path.exists():
        if path.read_bytes()!=blob:raise ValueError("Existing artifact mismatch "+str(path))
    else:path.write_bytes(blob)


def lock(path,files):
    write(path,{"files":{str(f.relative_to(ROOT)):sha(f) for f in sorted(set(files))}})


def verify(p):
    for k,h in load(p)["files"].items():assert sha(ROOT/k)==h,k


def full(t,name,prefix):
    events=[]; aliases={}
    for i,e in enumerate(t["events"],1):
        body={k:v for k,v in e.items() if k not in ("id","role")}
        text=body["text"] if set(body)=={"text"} else packed(body)
        eid=prefix+str(i).zfill(3);aliases[eid]=e["id"]
        events.append([eid,e["role"],text])
    return {"id":name,"events":events},aliases


def assign(packet):
    w=packet["instruction"]+"\n<protocol_data>\n"+packed({k:v for k,v in packet.items() if k!="instruction"})+"\n</protocol_data>"
    if len(w.encode())>SPEC["budget"]["wire_utf8_bytes_per_request"]:raise ValueError("Full prompt exceeds prior common budget")
    return key(packet),len(w.encode())


def check(raw,phase,p):
    out=STANDARD(raw,phase,p)
    if phase=="gen" and any(len(c["rule"].split())>120 for c in out["criteria"]):raise ValueError("Rule over common 120-word cap")
    return out


def job(phase,h):
    p=load(HERE/(phase+"_inputs")/(h+".json"));res=load(HERE/(phase+"_outputs")/(h+".json"))
    assert assign(p)[0]==h==res["packet_sha256"] and res["model_requested"]==native.MODEL and not res["tool_events"]
    assert res["output"]==check(res["raw"],phase,p)
    return res["output"]


def packet_spec(d):return {"objective":d["objective"],"policy":d["policy"],"endpoints":d["endpoints"]}


def selected_rows():
    rows=load(SELECT/"selected_pairs.json")["rows"]
    assert len(rows)==22 and Counter(x["cohort"] for x in rows)=={"development16":16,"fresh6":6}
    selected=[x for x in rows if x["selected_pair"]!=x["coverage_pair"]]
    assert [x["task_id"] for x in selected]==SPEC["observations"]["expected_tasks"]
    return rows,selected


def register():
    rows,dis=selected_rows();assert native.MODEL==SPEC["budget"]["model"]
    fixed=[SELECT/"design.lock.json",SELECT/"selected_pairs.json",SELECT/"results.json",HERE/"protocol.json",Path(__file__),
           V1/"run_study.py",V1/"study_io.py",V3/"pools/pools.lock.json"]
    audit=[];gen=[]
    for r in dis:
        tid=r["task_id"];path=V3/"pools/generation"/(tid+".json");d=load(path)
        assert sha(path)==r["source_packet_sha256"] and set(d["endpoints"])=={"C","R"}
        by={t["trajectory_id"]:t for t in d["support_pool"]};fixed.append(path)
        a=set(r["coverage_pair"]);b=set(r["selected_pair"]);common=sorted(a & b)
        for arm,ids in [("coverage",a),("branch",b)]:
            ordered=common+sorted(ids-set(common));examples=[];aliases={}
            for j,k in enumerate(ordered,1):
                name="example"+str(j);entry,tab=full(by[k],name,"e");examples.append(entry);aliases[name]={"source_trace":k,"event_mapping":tab}
            inp={"instruction":native.GEN+" "+native.VARIANT["direct"],"input":packet_spec(d),"support":examples}
            h,size=assign(inp);f=HERE/"gen_inputs"/(h+".json");write(f,inp);fixed.append(f)
            gen.append({"task_id":tid,"arm":arm,"gen_id":h,"wire_bytes":size,"example_aliases":aliases})
        assert len(common)==1
        audit.append({"task_id":tid,"common_example1":common[0],"slots_changed":[2]})
    assert len(gen)==len({r["gen_id"] for r in gen})==4
    write(HERE/"positions.json",{"all_tasks":rows,"support_discordant":audit,"gen":gen})
    lock(HERE/"design.lock.json",fixed+[HERE/"positions.json"])
    print("Support-only discordance design locked: 22 tasks, 2 selected, 4 generation cells.",flush=True)


def work():
    verify(HERE/"design.lock.json")
    gen=load(HERE/"positions.json")["gen"]
    native.jdir=lambda _:HERE;native.checked_obj=check
    native.run_jobs("branch-effect","gen",SPEC["budget"]["workers"])
    for g in gen:job("gen",g["gen_id"])
    lock(HERE/"generation.lock.json",[HERE/"design.lock.json",*(HERE/"gen_outputs").glob("*.json"),*(HERE/"attempts/gen").glob("*/*.json")])
    verify(HERE/"generation.lock.json")
    scor=[];srcs=[]
    for g in gen:
        tid=g["task_id"];sp=V1/"tool/scoring"/(tid+".json");source=load(sp);srcs.append(sp)
        gp=load(HERE/"gen_inputs"/(g["gen_id"]+".json"))
        assert source["policy"]==gp["input"]["policy"] and source["endpoints"]==gp["input"]["endpoints"] and len(source["queries"])==2
        for trace in source["queries"]:
            q,aliases=full(trace,"current","v")
            inp={"instruction":native.JUDGE,"input":gp["input"],"rubric":job("gen",g["gen_id"])["criteria"],"queries":[q]}
            h,size=assign(inp);f=HERE/"score_inputs"/(h+".json");write(f,inp);srcs.append(f)
            scor.append({"task_id":tid,"arm":g["arm"],"source_query":trace["trajectory_id"],"gen_id":g["gen_id"],"score_id":h,"wire_bytes":size,"query_event_aliases":aliases})
    assert len(scor)==8 and len({(r["task_id"],r["arm"],r["source_query"]) for r in scor})==8
    write(HERE/"score_index.json",scor)
    lock(HERE/"score_inputs.lock.json",[HERE/"generation.lock.json",HERE/"score_index.json",*srcs])
    native.run_jobs("branch-effect","score",SPEC["budget"]["workers"])
    predictions=[]
    for r in scor:
        out=job("score",r["score_id"])["judgments"]
        for j in out:
            assert j["query"]=="current"
            predictions.append({k:r[k] for k in ["task_id","arm","gen_id","score_id","source_query"]}|
                 {"endpoint":j["endpoint"],"state":j["state"],"reason":j["reason"],"source_evidence":[r["query_event_aliases"][eid] for eid in j["evidence"]]})
    assert len(predictions)==16
    write(HERE/"predictions.json",{"rows":predictions})
    cost={}
    for phase,rows in [("gen",gen),("score",scor)]:
        tries=[load(a) for a in (HERE/"attempts"/phase).glob("*/*.json")];usage=Counter()
        for a in tries:usage.update(a.get("usage",{}))
        cost[phase]={"logical_cells":len(rows),"distinct_jobs":len({r[phase+"_id"] for r in rows}),"attempts":len(tries),
                     "successful":sum(a["status"]=="ok" for a in tries),"unknown_usage_attempts":sum(not a.get("usage") for a in tries),
                     "wire_bytes_by_logical_job":[r["wire_bytes"] for r in rows],"provider_tokens":dict(usage),
                     "over_input_token_audit_target":sum(a.get("usage",{}).get("input_tokens",0)>48000 for a in tries),
                     "over_output_token_audit_target":sum(a.get("usage",{}).get("output_tokens",0)>3000 for a in tries)}
    write(HERE/"costs.json",cost)
    verify(HERE/"score_inputs.lock.json")
    lock(HERE/"predictions.lock.json",[HERE/"score_inputs.lock.json",HERE/"predictions.json",HERE/"costs.json",
            *(HERE/"score_outputs").glob("*.json"),*(HERE/"attempts/score").glob("*/*.json")])
    print("Predictions sealed, 16 C/R rows. No reference accessed.",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["register","run"]);a=p.parse_args()
    register() if a.stage=="register" else work()
