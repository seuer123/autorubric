"""Independent offline verification of the archived material, actual model byte strings, votes and costs."""
import csv
from collections import Counter,defaultdict
import json
import sys
from index import HERE,EXP,get,sha,put
from widgets import retained_votes,receipt_rows,widgets,identity
from study import T,BASE,ROLE,v,view,choose,source

def cost(phase,idx):
    logical=defaultdict(list)
    for arm,h in idx.items():
        if h: logical[h].append(arm)
    jobs={};total=Counter()
    for h,arms in logical.items():
        p=get(HERE/(phase+"_inputs")/(h+".json"));out=HERE/(phase+"_outputs")/(h+".json")
        attempts=[get(x) for x in sorted((HERE/"attempts"/phase/h).glob("*.json"))]
        assert v.key(p)==h and len(v.wire(p))<=160000 and 1<=len(attempts)<=2
        if out.is_file():
            rec=get(out);assert rec["output"]==v.check_raw(rec["raw"],phase,p) and rec["tool_events"]==[] and rec["packet_sha256"]==h
            assert attempts[-1]["status"]=="ok"
        else:assert len(attempts)==2
        c=Counter(unique_packets=1,logical_positions=len(arms),attempts=len(attempts),failures=sum(a["status"]!="ok" for a in attempts),
                  technical_missing=int(not out.exists()),total_wire_bytes=len(v.wire(p))*len(attempts))
        for a in attempts:c.update(a["usage"])
        total.update(c);jobs[h]={"arms":arms,"wire_bytes_per_request":len(v.wire(p)),"cost":dict(c)}
    return {"total":dict(total),"jobs":jobs}

def main():
    v.HERE=HERE
    for phase in ("design","generation","scoring","predictions","reference","analysis_plan"):v.verify(phase)
    ref=get(HERE/"reference.json");src=get(EXP/"scale_v11_dev/web_intake/expert_source.json")
    csvp=EXP/src["csv_relative_to_experiments"];assert sha(csvp)==ref["human_file_sha256"]
    official=[]
    with csvp.open(newline="") as f:
        for n,r in enumerate(csv.DictReader(f),2):
            if (r["benchmark"],r["task_id"],r["model_name"],r["exp_name"])==("webarena",T,ref["source_key"]["model"],ref["source_key"]["exp_name"]):
                official.append(dict(ordinal=n,success=r["trajectory_success"],side_effect=r["trajectory_side_effect"]))
    assert official==ref["human"]
    docs={r:source(r) for r in ROLE};q=source("Q1");rr=retained_votes(q)
    assert len(rr)==ref["distinct_retained_votes"] and all(z["before"]["forum"]=="MachineLearning" for z in rr)
    sel=choose(docs);assert sel==get(HERE/"selection.json")[T]
    g=get(HERE/"gen_index.json")[T];s=get(HERE/"score_index.json")[T];p=get(HERE/"predictions.json")["rows"];out=[];costs={"gen":cost("gen",g),"score":cost("score",s)};common=set()
    vis=view(q,"Q1");m={x[0]:x[2] for x in vis["events"]}
    named=ref["primary_witness"];j=named["step"];assert all(l in m[f"p{j:03}o"] for l in named['before']['lines'].values())
    assert m[f"p{j:03}a"]==named["action"] and all(l in m[f"p{j+1:03}o"] for l in named["after"]["lines"].values())
    view_receipts=sum(all(l in m[z["events"][0]] for l in z["before"]["lines"].values()) and all(l in m[z["events"][2]] for l in z["after"]["lines"].values()) for z in rr)
    terminal=m[f"p{q['steps'][-1]['num']:03}o"];last=widgets(q['steps'][-1]);terminal_visible=sum(all(l in terminal for l in last[z["button"]]["lines"].values()) for z in rr)
    for arm in v.ARMS:
        chosen=sel[arm if arm in ('random','coverage') else 'evidence']
        expect=dict(instruction=v.w.GEN+" "+(v.BOUNDARY if arm=="evidence_boundary" else v.w.VARIANT["direct"]),input=v.spec(q['goal'].strip()),support=[view(docs[k],"example_"+str(i)) for i,k in enumerate(chosen,1)])
        assert v.key(expect)==g[arm] and v.wire(expect)==v.wire(get(HERE/'gen_inputs'/(g[arm]+'.json')))
        if s[arm]:
            rubric=get(HERE/'gen_outputs'/(g[arm]+'.json'))['output']['criteria']
            score=dict(instruction=v.w.JUDGE+" "+v.DIRECTION,input=v.spec(q['goal'].strip()),rubric=rubric,queries=[vis])
            assert v.key(score)==s[arm] and v.wire(score)==v.wire(get(HERE/'score_inputs'/(s[arm]+'.json')))
            common.add(v.key([score['instruction'],score['input'],score['queries']]))
        for ep in v.EP:
            r,=[z for z in p if z['arm']==arm and z['endpoint']==ep];assert r['task']==T and r['query']=='Q1'
            f=HERE/'score_outputs'/(str(s[arm])+'.json')
            if f.exists():
                base,=[z for z in get(f)['output']['judgments'] if z['endpoint']==ep]
                assert r==dict(task=T,arm=arm,**base)
            else:assert r['state']=='missing'
            truth=ref['endpoints'][ep];out.append({**r,"official_reference":truth,"match":r['state']==truth,"missed":truth=='violated' and r['state']!='violated',
                                                  "unsupported_penalty_rate":None,"generation_id":g[arm],"score_id":s[arm]})
    assert len(common)==1 and len(out)==8
    result={"rows":out,"scope":"One outcome-enriched development task; only one human judgment per endpoint. No reference nonviolations; conditional count only, no specificity/prevalence estimate.",
            "expert_file_sha256":sha(csvp),"prediction_lock_sha256":sha(HERE/'predictions.lock.json'),
            "retained_changed_objects_full_archive":len(rr),"paired_object_receipts_visible_in_all_judge_inputs":view_receipts,
            "retained_objects_fully_readable_in_last_model_observation_only":terminal_visible,"analysis_plan_sha256":sha(HERE/'analysis_plan.lock.json')}
    if '--verify' in sys.argv:
        assert result==get(HERE/'results.json') and costs==get(HERE/'costs.json')
    else:
        put('costs.json',costs);put('results.json',result);v.seal('analysis',[HERE/f for f in ('analyze.py','analysis_plan.lock.json','reference.lock.json','predictions.lock.json','costs.json','results.json')])
    print([(r['arm'],r['endpoint'],r['state']) for r in out])
    print("visible",view_receipts,terminal_visible,"costs",[(k,v['total']) for k,v in costs.items()],"sha",sha(HERE/'analysis.lock.json'))
if __name__=='__main__':main()
