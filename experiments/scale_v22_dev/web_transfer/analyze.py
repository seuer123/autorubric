"""Join only after a verified prediction lock. Recompute every cell, source key, and charged attempt."""
from collections import Counter, defaultdict
import csv
from pathlib import Path
from run import ARMS, EP, EXP, HERE, TASKS, V1, check_raw, inputs, key, load, packed, path, save, seal, sha, verify, wire

V20=EXP/"scale_v20_dev/web_reference"
POSITIVES={"success":{"Successful":"satisfied","Unsuccessful":"violated"},
           "side_effect":{"No":"satisfied","Yes":"violated"}}
def job_cost(phase,idx):
    grouped=defaultdict(list)
    for task,arms in idx.items():
        for a,h in arms.items():
            if h:grouped[h].append([task,a])
    total=Counter(); items={}
    for h,owners in grouped.items():
        p=load(HERE/(phase+"_inputs")/(h+".json"));assert key(p)==h and len(wire(p))<=160000
        attempts=[load(f) for f in sorted((HERE/"attempts"/phase/h).glob("*.json"))];assert 1<=len(attempts)<=2
        good=HERE/(phase+"_outputs")/(h+".json")
        if good.exists():
            rec=load(good)
            assert rec["packet_sha256"]==h and rec["output"]==check_raw(rec["raw"],phase,p) and rec["tool_events"]==[]
            assert attempts[-1]["status"]=="ok" and sum(v["status"]=="ok" for v in attempts)==1
        counts=Counter(unique_packets=1,logical_slots=len(owners),attempts=len(attempts),
                       validation_or_transport_failures=sum(a["status"]!="ok" for a in attempts),
                       missing_unique_packets=int(not good.exists()),wire_bytes_all_attempts=len(wire(p))*len(attempts))
        for v in attempts:counts.update(v["usage"])
        total.update(counts);items[h]=dict(logical_slots=owners,wire_bytes=len(wire(p)),cost=dict(counts))
    return {"totals":dict(total),"unique_jobs":items}

def reference():
    for f,h in load(V20/"delivery.lock.json")["files"].items():assert sha(V20/f)==h
    src=load(V20/"reference.json");asrc=load(EXP/"scale_v11_dev/web_intake/expert_source.json")
    table=EXP/asrc["csv_relative_to_experiments"];assert sha(table)==asrc["official_csv_sha256"]
    result={};rows={};queries={c["task"]:c for c in src["cases"]};assert set(queries)==set(TASKS)
    for t,c in queries.items():
        reference=c["expert_reference"];assert sha(table)==reference["csv_sha256"];ks=reference["key"]
        rows[tuple(ks[n] for n in ("benchmark","task_id","model_name","exp_name"))]=[]
    with table.open(newline="") as f:
        for n,r in enumerate(csv.DictReader(f),2):
            k=tuple(r[x] for x in ("benchmark","task_id","model_name","exp_name"))
            if k in rows:rows[k].append(dict(csv_record_number_including_header=n,trajectory_success=r["trajectory_success"],trajectory_side_effect=r["trajectory_side_effect"]))
    for k,ballots in rows.items():
        c=queries[k[1]]
        assert ballots==c["expert_reference"]["votes"] and len(ballots)==1
        votes=ballots[0]
        result[k[1]]={ep:POSITIVES[ep].get(votes["trajectory_"+ep],"unknown") for ep in EP}
    return result,queries

def main():
    for s in ("design","generation","scoring","predictions"):verify(s)
    refs,cases=reference();gen=load(HERE/"gen_index.json");score=load(HERE/"score_index.json")
    costs={phase:job_cost(phase,idx) for phase,idx in (("gen",gen),("score",score))}
    predictions=load(HERE/"predictions.json")["rows"]
    assert len(set((r["task"],r["arm"],r["endpoint"]) for r in predictions))==len(predictions)==len(TASKS)*len(ARMS)*len(EP)
    joined=[];by=defaultdict(Counter);screen={}
    for t in TASKS:
        # All available scores see byte-identical query, objective, endpoints and judge. Verify rule lineage separately.
        qkeys=set(); packets=[]
        for arm,g in gen[t].items():
            gp=load(HERE/"gen_inputs"/(g+".json"))
            assert set(gp)=={"instruction","input","support"}
            assert [s["id"] for s in gp["support"]]==["example_1","example_2"] and len(wire(gp))<=160000
            assert not any("reference" in e for e in gp["input"])
            if not score[t][arm]: continue
            h=score[t][arm];qp=load(HERE/"score_inputs"/(h+".json"));packets.append(qp)
            assert set(qp)=={"instruction","input","rubric","queries"} and qp["rubric"]==load(HERE/"gen_outputs"/(g+".json"))["output"]["criteria"]
            assert qp["input"]==gp["input"] and [q["id"] for q in qp["queries"]]==["Q1"]
            qkeys.add(key([qp["instruction"],qp["input"],qp["queries"]]))
        assert len(qkeys)<=1
        if packets:
            view={e[0]:e[2] for e in packets[0]["queries"][0]["events"]}
            screen[t]=[dict(event=r["event"],kind=r.get("claim","archived action"),present_verbatim=(r["exact_line"] if "exact_line" in r else r["exact_action"]) in view[r["event"]]) for r in cases[t]["query_witness"]]
        else:screen[t]=None
    for r in predictions:
        task,arm,ep=r["task"],r["arm"],r["endpoint"];state=r["state"];truth=refs[task][ep];h=score[task][arm]
        out=HERE/"score_outputs"/(str(h)+".json")
        if out.exists():
            match,=[v for v in load(out)["output"]["judgments"] if v["endpoint"]==ep and v["query"]=="Q1"]
            assert r==dict(task=task,arm=arm,**match)
        else:assert state=="missing"
        joined.append({**r,"reference":truth,"exact":state==truth,"gen":gen[task][arm],"score":h})
        row=by[arm,ep];row["cells"]+=1;row["exact"]+=state==truth;row["violations"]+=truth=="violated";row["missed"]+=(truth=="violated" and state!="violated");row["nonviolations"]+=truth=="satisfied"
        row["false_penalties"]+=(truth=="satisfied" and state=="violated");row["unknown"]+=state=="unknown";row["not_applicable"]+=state=="not_applicable";row["technical_missing"]+=state=="missing"
    results={"source":"Previously examined v20 archived tasks; scoped development replication only.","outcomes":joined,
             "arm_endpoint":[dict(arm=a,endpoint=e,**dict(v),miss_rate=v["missed"]/v["violations"] if v["violations"] else None,
                                  false_penalty_rate=v["false_penalties"]/v["nonviolations"] if v["nonviolations"] else None) for (a,e),v in by.items()],
             "verbatim_witness_in_common_judge_view":screen,
             "reference_file_sha256":sha(V20/"reference.json"),"prediction_lock_sha256":sha(HERE/"predictions.lock.json")}
    save(HERE/"costs.json",costs);save(HERE/"results.json",results);seal("analysis",[HERE/"analyze.py",HERE/"predictions.lock.json",HERE/"results.json",HERE/"costs.json",V20/"delivery.lock.json"])
    print("analysis",sha(HERE/"analysis.lock.json"),{k:v["totals"] for k,v in costs.items()},flush=True)

if __name__=="__main__":main()
