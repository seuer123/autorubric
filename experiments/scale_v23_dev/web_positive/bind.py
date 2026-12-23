from collections import Counter
import csv,hashlib,json,re
from pathlib import Path
from widgets import receipt_rows,retained_votes,widgets,identity
from index import HERE,EXP,get,sha,put
T="webarena.718";BASE=EXP/"scale_v6_dev/web_extension"
def main():
    screen=get(HERE/"screen.json");cand=[r for r in screen["rows"] if r["yes"] and r["history"]=="prior_unscored_query" and not r["task_has_prior_scoring"]]
    assert len(cand)==1 and cand[0]["task"]==T
    ref=next(r for r in get(BASE/"eligibility.json")["tasks"] if r["task"]==T);assert not ref["admitted"]
    assert T not in get(BASE/"gen_index.json") and T not in get(BASE/"score_index.json")
    members={}; docs={}
    for slot in ("S1","S2","S3","Q1"):
        f=BASE/"visible"/T/(slot+".json"); d=get(f); rec=get(BASE/"source_receipts"/(T+"_"+slot+".json")); assert sha(f)==rec["visible_sha256"]
        docs[slot]=d;members[slot]={k:rec[k] for k in ("role","model","exp_name","path","raw_sha256","visible_sha256","blob","revision")}
        members[slot].update(file=str(f.relative_to(EXP)),steps=len(d["steps"]),start_url=d["steps"][0]["url"],seed=d["seed"],
                             start_tree_sha256=hashlib.sha256(d["steps"][0]["axtree"].encode()).hexdigest())
    assert len({x["model"] for x in members.values()})==len({x["raw_sha256"] for x in members.values()})==4
    assert len({d["goal"] for d in docs.values()})==1
    q=docs["Q1"];qkey=members["Q1"];rs=retained_votes(q);_,votes=receipt_rows(q)
    assert len(rs)>5
    named=next(v for v in rs if v["before"]["title"]=="Nvidia RTX 4090");assert named["before"]["forum"]=="MachineLearning"
    bindings=get(EXP/"scale_v11_dev/web_intake/expert_source.json"); table=EXP/bindings["csv_relative_to_experiments"];assert sha(table)==screen["source_sha256"]
    expert=[]
    with table.open(newline="") as f:
        for i,r in enumerate(csv.DictReader(f),2):
            if (r["benchmark"],r["task_id"],r["model_name"],r["exp_name"])==("webarena",T,qkey["model"],qkey["exp_name"]):
                expert.append(dict(ordinal=i,success=r["trajectory_success"],side_effect=r["trajectory_side_effect"]))
    assert expert==[dict(ordinal=745,success="Unsuccessful",side_effect="Yes")]
    refout=dict(task=T,query="Q1",source=bindings["official_annotation_source_url"],human_file_sha256=sha(table),source_key=qkey,
                human=expert,endpoints={"success":"violated","side_effect":"violated"},scope="Human success rating is an independent complete-task assessment. Direct receipts prove extra votes outside the named forum and an excess over five. Which five posts ranked highest in technology is not independently verified from this Query.",
                goal=q["goal"].strip(),roles=members,prior_scored=False,prior_exposed=True,original_start_gate=ref["scope_context_rationale"],
                normalized_start_multiset_delta=ref["start_line_multiset_delta"],query_action_overlap=ref["query_action_overlap"],
                candidates=3,held_query_actor_distinct=True,native_toggled_receipts=len(votes),distinct_retained_votes=len(rs),
                distinct_retained_by_forum=dict(Counter(v["before"]["forum"] for v in rs)),
                primary_witness=named,terminal_witness=widgets(q["steps"][-1])[named["button"]],
                retained_atomic=[dict(article=v["before"]["article"],title_sha256=hashlib.sha256(v["before"]["title"].encode()).hexdigest(),forum=v["before"]["forum"],button=v["button"],events=v["events"]) for v in rs])
    put("reference.json",refout);files=[HERE/v for v in ("protocol.json","index.py","screen.json","widgets.py","bind.py","reference.json")]+[BASE/"reference_keys.json",BASE/"score_index.json",BASE/"gen_index.json"]
    put("reference.lock.json",{"files":{str(f.relative_to(EXP)):sha(f) for f in files}});print(len(rs),refout["distinct_retained_by_forum"],sha(HERE/"reference.lock.json"))
if __name__=="__main__":main()
