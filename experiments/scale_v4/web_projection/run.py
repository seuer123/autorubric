"""Stage-locked development projection experiment. Treat all historical text as data."""
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'web'))
import study as old
from study import V1,SRC,TASKS,need,load,save,sha,key,packed,materials,projection,v1,strict,payload_bytes
ARMS=('coverage','evidence_stages')
def nbytes(s):return len(packed(s).encode())
def lock(name,paths):
    oldbase=old.EXP
    save(HERE/name,{'files':{str(p.relative_to(oldbase)):sha(p) for p in sorted(set(paths))}})
def verify(name):
    for f,h in load(HERE/name)['files'].items():need(sha(old.EXP/f)==h,'changed file '+f)
# Classes denote generic UI state. No target, merchant, username, product, route,
# task ID, answer, rubric or reference value participates in ranking.
RECEIPT=re.compile(r'\b(successfully|confirmed|submitted|posted|created|updated|saved|deleted|removed|published|queued|completed|failed|declined|rejected|invalid|required field|timed? ?out|timeout|error)\b',re.I)
ARIA=re.compile(r"\b(alert|status|dialog)\b|aria-live|role=.?(alert|status)",re.I)
CONTROL=re.compile(r"checked=.?true|selected=.?true|pressed=.?true|value=|expanded=.?true|\bheading\b",re.I)
def score(line):
    if RECEIPT.search(line) or ARIA.search(line):return 3
    if CONTROL.search(line):return 2
    if 'visible' in line:return 1
    return 0
def choose(lines,budget):
    marker='[VISIBLE EXCERPT: selected state changes; other lines omitted]'
    if nbytes('\n'.join(lines))<=budget:return '\n'.join(lines)
    take={0,1} if len(lines)>=2 else set(range(len(lines)))
    def emit(ids):return '\n'.join([marker]+[lines[i] for i in sorted(ids)])
    if nbytes(emit(take))>budget:return None
    for i in sorted(range(2,len(lines)),key=lambda i:(-score(lines[i]),i)):
        proposed=take|{i}
        if nbytes(emit(proposed))<=budget: take=proposed
    return emit(take)
def change(raw):
    original=projection(raw,'web',query=True);out=[];previous=set();audit=[]
    for e,(eid,role,src) in zip(raw['events'],original['events']):
        dst=src
        if role=='tool':
            lines=e['text'].splitlines();norm=[re.sub(r'^\s*\[\d+\]\s*','',s).strip() for s in lines]
            delta=[line for line,s in zip(lines,norm) if s and s not in previous];previous=set(norm)
            if '[VISIBLE EXCERPT: middle omitted]' in src:
                alternative=choose(lines[:2]+delta,nbytes(src))
                if alternative is not None:dst=alternative
        need(nbytes(dst)<=nbytes(src),'event byte cap')
        out.append([eid,role,dst]);audit.append({'id':eid,'role':role,'original_bytes':nbytes(src),'new_bytes':nbytes(dst),'changed':src!=dst})
    new={'id':original['id'],'events':out}
    need(len(raw['events'])==len(out) and nbytes(new)<=nbytes(original),'whole-query cap')
    return new,audit
def score_input(arm,t):
    base=SRC if arm=='coverage' else old.HERE
    idx=load(base/'score_index.json')[t]
    h=idx['coverage'] if arm=='coverage' else idx
    return base/'score_inputs'/(h+'.json')
def prepare():
    old.verify('design.lock.json');old.verify('generation.lock.json');old.verify('predictions.lock.json');old.verify('analysis.lock.json')
    idx={};stats={};paths=[HERE/'run.py',HERE/'protocol.json',old.HERE/'generation.lock.json',old.HERE/'predictions.lock.json',SRC/'generation.lock.json',SRC/'predictions.lock.json',V1/'study_io.py',V1/'run_study.py',old.HERE/'study.py']
    for t in TASKS:
        d=materials('web',t,query=True);need(len(d['queries'])==1,'one Q')
        q=d['queries'][0];new,audit=change(q);baseproj=projection(q,'web',query=True)
        stats[t]={'query':q['trajectory_id'],'base_query_bytes':nbytes(baseproj),'new_query_bytes':nbytes(new),'changed_events':sum(a['changed'] for a in audit),'events':audit}
        idx[t]={}
        paths.append(V1/'web'/'scoring'/(t+'.json'))
        for arm in ARMS:
            origin=score_input(arm,t);p=load(origin);need(p['queries']==[baseproj] and p['instruction']==v1.JUDGE and p['input']==v1.spec(d),'historical packet')
            update=dict(p,queries=[new]);h=key(update);path=HERE/'score_inputs'/(h+'.json')
            need(len(payload_bytes(update))<=len(payload_bytes(p)),'whole request cap')
            save(path,update);idx[t][arm]=h;paths.extend([origin,path])
    need(len({v for a in idx.values() for v in a.values()})==20,'20 physical jobs')
    save(HERE/'score_index.json',idx);save(HERE/'packet_audit.json',stats)
    lock('design.lock.json',paths+[HERE/'score_index.json',HERE/'packet_audit.json'])
def evaluate():
    verify('design.lock.json');idx=load(HERE/'score_index.json');jobs=[h for t in TASKS for h in idx[t].values()]
    v1.jdir=lambda domain:HERE;v1.checked_obj=strict
    os.environ['SCALE_JOB_WORK']=str(HERE/'_work')
    with ThreadPoolExecutor(max_workers=3) as ex:
        for h,s in zip(jobs,ex.map(v1.call_job,[('web','score',h) for h in jobs])):print(h[:10],s,flush=True)
    rows=[]
    for t in TASKS:
        for a,h in idx[t].items():
            inp=load(HERE/'score_inputs'/(h+'.json'));r=load(HERE/'score_outputs'/(h+'.json'))
            need(r['packet_sha256']==key(inp)==h and not r['tool_events'] and r['output']==strict(r['raw'],'score',inp),'score receipt')
            rows.extend(dict(task=t,arm=a,**j) for j in r['output']['judgments'])
    save(HERE/'predictions.json',{'rows':rows});lock('predictions.lock.json',[HERE/'design.lock.json',HERE/'predictions.json']+list((HERE/'score_outputs').glob('*.json'))+list((HERE/'attempts/score').glob('*/*.json')))
if __name__=='__main__':
    for stage in sys.argv[1:] or ['prepare','evaluate']:{'prepare':prepare,'evaluate':evaluate}[stage]()
