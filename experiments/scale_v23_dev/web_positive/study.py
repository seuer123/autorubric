"""Outcome-enriched, previously opened ordinary WebArena development. Historical text only."""
import importlib.util
import json
from pathlib import Path
import re
import sys
from collections import Counter
from index import HERE,EXP,get,sha,put
from widgets import widgets,receipt_rows,identity,CLICK

OLD=EXP/"scale_v22_dev/web_transfer"
spec=importlib.util.spec_from_file_location("v22web",OLD/"run.py");v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
T="webarena.718"; BASE=EXP/"scale_v6_dev/web_extension";ROLE=("S1","S2","S3")
def source(role):
    if role=="Q1":v.verify("generation")
    path=BASE/"visible"/T/(role+".json");r=get(BASE/"source_receipts"/(T+"_"+role+".json"))
    assert sha(path)==r["visible_sha256"]
    return get(path)
def view(doc,alias):
    # Append the exact archived enclosing article title, forum and button lines for the
    # current clicked widget and the preceding click's next observation, to every arm.
    rendered=v.render(doc,alias);steps=doc["steps"];pages=[widgets(z) for z in steps]
    for event in rendered["events"]:
        eid=event[0]
        if not eid.endswith("o"):continue
        i=int(eid[1:-1]);receipts=[]
        considered=[CLICK.fullmatch(steps[j]["action"] or "") for j in (i-1,i) if j>=0]
        for bid in dict.fromkeys(m[1] for m in considered if m and m[1] in pages[i]):
            w=pages[i][bid]
            receipts.extend(w["lines"].values())
        if receipts:event[2]+="\n[Archived article and control lines]\n"+"\n".join(dict.fromkeys(receipts))
    return rendered
def choose(docs):
    base=v.select(T,docs);sym={}
    for slot,d in docs.items():
        _,r=receipt_rows(d);g=re.search(r'\bin\s+([\w-]+)\s*[.!?]?\s*$',d["goal"].strip(),re.I)
        assert g
        for w in r:
            if w["before"]["control"]!="Downvote": continue
            side="named_forum" if w['before']['forum'].casefold()==g[1].casefold() else "different_forum"
            sym.setdefault(slot,{}).setdefault(side,w["events"])
    singleton=any(len(x)==2 for x in sym.values());options=[]; ev_key=base["coverage"]
    for r in base["pairs"]:
        a,b=r["pair"];a1=sym.get(a,{});b1=sym.get(b,{})
        w=[] if singleton else [[a,a1[sa],b,b1[sb]] for sa,sb in (("named_forum","different_forum"),("different_forum","named_forum")) if sa in a1 and sb in b1]
        options.append({**r,"matched_vote_scope":w,"rank":int(bool(w))})
    best=max(options,key=lambda z:(z["rank"],z["coverage"]));cov=next(z for z in options if z["pair"]==base["coverage"])
    if best["rank"]>cov["rank"]:ev_key=best["pair"]
    return {**base,"evidence":ev_key,"changed":ev_key!=base["coverage"],"pairs":options,"supported_transitions":sym,
            "receipt_scope":"Same native vote control directed to a forum matching or differing from the forum named in the task. Both paired examples must have a recorded change; no inference from lack of clicks or from missing rankings."}
def prepare():
    # Validate frozen design and independent reference only by their checksums here. No labels enter packet material.
    assert sha(HERE/"reference.lock.json")=="b8ceb8436d3b3b9370909251f0492b292b1e5fae8c439d4737dc1f2066f0d5fa"
    v.HERE=HERE
    docs={s:source(s) for s in ROLE};assert len({d['goal'].strip() for d in docs.values()})==1
    choice=choose(docs);v.save(HERE/"selection.json",{T:choice});idx={}
    limits={"model":v.w.MODEL,"reasoning":"medium","workers":2,"max_attempts":2,"word_limit_per_endpoint":120,"request_cap_bytes":160000,
            "arms":v.ARMS,"generic":v.w.GEN+" "+v.w.VARIANT["direct"],"boundary":v.w.GEN+" "+v.BOUNDARY,"judge":v.w.JUDGE+" "+v.DIRECTION,
            "analysis":"Four logical arms, one preselected positive Q, native official complete goal success and expert side effect analyzed separately. Report all cells and evidence, technical failures, abstention and token cost. Conditioned on human Yes; no claim about population error rates.",
            "projection":"The same v22 observation excerpt, all native actions and event IDs, with generic enclosing article/control context on both sides of an archived vote click; all roles and all arms get the same function."}
    v.save(HERE/"study_protocol.json",limits)
    for arm in v.ARMS:
        ids=choice[arm if arm in ("coverage","random") else "evidence"]
        p=dict(instruction=limits["boundary" if arm=="evidence_boundary" else "generic"],
               input=v.spec(docs["S1"]["goal"].strip()),support=[view(docs[s],"example_"+str(i)) for i,s in enumerate(ids,1)])
        idx[arm]=v.put("gen",p)
    v.save(HERE/"gen_index.json",{T:idx})
    v.seal("design",[HERE/n for n in ("study.py","widgets.py","study_protocol.json","selection.json","gen_index.json","reference.lock.json")]+
           [OLD/"run.py",OLD/"delivery.lock.json",EXP/"scale_v1/run_study.py",EXP/"scale_v1/study_io.py"]+v.inputs("gen"))
    print("design",sha(HERE/"design.lock.json"),'unique generation',len(set(idx.values())),'pairs',choice["random"],choice["coverage"],choice["evidence"],flush=True)
def run():
    v.HERE=HERE;v.verify("design");g=v.load(HERE/"gen_index.json");files=v.physical("gen",g)
    v.seal("generation",[HERE/"design.lock.json",*files]);q=source("Q1");qry=view(q,"Q1");idx={}
    for arm,h in g[T].items():
        f=HERE/"gen_outputs"/(h+".json");idx[arm]=None
        if f.exists():
            idx[arm]=v.put("score",dict(instruction=v.w.JUDGE+" "+v.DIRECTION,input=v.spec(q["goal"].strip()),rubric=v.load(f)["output"]["criteria"],queries=[qry]))
    v.save(HERE/"score_index.json",{T:idx});v.seal("scoring",[HERE/"score_index.json",HERE/"generation.lock.json",BASE/"visible"/T/"Q1.json",*v.inputs("score")])
    scorefiles=v.physical("score",{T:idx});out=[]
    for arm,h in idx.items():
        f=HERE/"score_outputs"/(str(h)+".json")
        rows=v.load(f)["output"]["judgments"] if f.exists() else [dict(query="Q1",endpoint=e,state="missing",evidence=[],reason="No valid result in the registered budget.") for e in v.EP]
        out.extend(dict(task=T,arm=arm,**r) for r in rows)
    assert len(out)==8;v.save(HERE/"predictions.json",{"rows":out});v.seal("predictions",[HERE/"scoring.lock.json",HERE/"predictions.json",*scorefiles])
if __name__=="__main__":
    for arg in sys.argv[1:]:{"prepare":prepare,"run":run}[arg]()
