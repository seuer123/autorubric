"""Web development replication. Run all from immutable, content-addressed packets."""
from pathlib import Path
import copy
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import hashlib

HERE=Path(__file__).resolve().parent
EXP=HERE.parent.parent
V1=EXP/'scale_v1'
SRC=V1/'runs'/'web'
sys.path.insert(0,str(V1))
import run_study as v1
from study_io import key,load,save,sha,packed,projection,task_ids,materials
ARMS=('random','coverage','contrast_direct','evidence_stages')
TASKS=task_ids('web')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def path_id(p):return str(p.relative_to(EXP))
def seal(name,paths):
    save(HERE/name,{'files':{path_id(p):sha(p) for p in sorted(set(paths))}})
def verify(name):
    for p,d in load(HERE/name)['files'].items():need(sha(EXP/p)==d,'changed '+p)
def artifact(phase,kind,h,old=False):
    return (SRC if old else HERE)/(phase+'_'+kind)/(h+'.json')
def payload_bytes(p):
    return (p['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in p.items() if k!='instruction'})+'\n</protocol_data>').encode()
def strict(raw,phase,inp):
    obj=original_validate(raw,phase,inp)
    if phase=='gen':
        need(all(len(r['rule'].split())<=120 for r in obj['criteria']),'criterion exceeds 120 words')
    return obj
original_validate=v1.checked_obj
def prepare():
    need(len(set(TASKS))==10,'ten development tasks')
    original_index=load(SRC/'gen_index.json')
    need(set(TASKS)==set(original_index),'v1 development set')
    new_instruction=load(HERE.parent/'protocol.json')['instruction']
    paths=[HERE/'study.py',HERE.parent/'protocol.json',V1/'study_io.py',V1/'run_study.py',V1/'web/development.json',SRC/'gen_index.json',SRC/'generation.lock.json',SRC/'predictions.lock.json']
    idx={}; plan=[]
    for task in TASKS:
        gen=V1/'web'/'generation'/(task+'.json');score=V1/'web'/'scoring'/(task+'.json')
        sel=SRC/'selection'/(task+'.json');pick=load(sel)['contrast']
        h=original_index[task]['contrast_direct'];gpath=artifact('gen','inputs',h,True);g=load(gpath)
        d=load(gen);pool={x['trajectory_id']:x for x in d['support_pool']}
        expected=dict(instruction=v1.GEN+' '+v1.VARIANT['direct'],input=v1.spec(d),support=[projection(pool[s],'web') for s in pick])
        need(payload_bytes(expected)==payload_bytes(g) and key(g)==h,'old direct packet unequal')
        candidate=dict(g);candidate['instruction']=v1.GEN+' '+new_instruction
        newh=key(candidate);p=artifact('gen','inputs',newh);save(p,candidate)
        plan.append(dict(task=task,support_ids=pick,direct_sha256=h,candidate_sha256=newh,pool_bytes=len(packed(d['support_pool']).encode()),direct_wire_bytes=len(payload_bytes(g)),candidate_wire_bytes=len(payload_bytes(candidate)),query_source_sha256=sha(score)))
        idx[task]=newh
        paths += [gen,score,sel,gpath,p]
    save(HERE/'gen_index.json',idx)
    save(HERE/'design.json',dict(tasks=plan,arms=ARMS,source='v1 ordinary web development, no formal candidates',query_grouping='one query and two endpoints in a scoring call per task',reference='consensus of original expert trajectory_success and trajectory_side_effect, no labels until forecasts sealed',workers={'gen':2,'score':3},budget='same v1 model/medium, 2 attempts per unique job; 120 whitespace-delimited words per endpoint; same event/order/character budgets. Record actual bytes and native token use including retries. Reconstruct/compare entire serialized historical requests before receipt reuse.'))
    seal('design.lock.json',paths+[HERE/'design.json',HERE/'gen_index.json'])
def jobs(phase):
    os.environ['SCALE_JOB_WORK']=str(HERE/'_work')
    v1.jdir=lambda domain:HERE
    v1.checked_obj=strict
    idx=load(HERE/(phase+'_index.json'))
    need(len(set(idx.values()))==10,'ten unique jobs required')
    with ThreadPoolExecutor(max_workers={'gen':2,'score':3}[phase]) as pool:
        for h,status in zip(idx.values(),pool.map(v1.call_job,[('web',phase,h) for h in idx.values()])):
            print(phase,h[:9],status,flush=True)
    for h in idx.values():
        p=load(artifact(phase,'inputs',h));rec=load(artifact(phase,'outputs',h))
        need(key(p)==h and rec['output']==strict(rec['raw'],phase,p) and not rec['tool_events'] and rec['packet_sha256']==h,'replay')
def generate():
    verify('design.lock.json');jobs('gen')
    seal('generation.lock.json',[HERE/'design.lock.json']+list((HERE/'gen_outputs').glob('*.json'))+list((HERE/'attempts/gen').glob('*/*.json')))
def score():
    verify('design.lock.json');verify('generation.lock.json')
    idx={}
    for t,gen in load(HERE/'gen_index.json').items():
        ids=load(SRC/'score_index.json')[t]
        h=ids['contrast_direct'];s=load(artifact('score','inputs',h,True))
        orig_gen=load(SRC/'gen_index.json')[t]['contrast_direct']
        raw=load(artifact('gen','outputs',orig_gen,True))['raw']
        rules=original_validate(raw,'gen',load(artifact('gen','inputs',orig_gen,True)))['criteria']
        d=materials('web',t,query=True);qs=[projection(q,'web',query=True) for q in d['queries']]
        expected=dict(instruction=v1.JUDGE,input=v1.spec(d),rubric=rules,queries=qs)
        need(key(s)==h and payload_bytes(expected)==payload_bytes(s) and len(qs)==1,'unmatched original scoring packet')
        p=dict(s);p['rubric']=load(artifact('gen','outputs',gen))['output']['criteria']
        ident=key(p);save(artifact('score','inputs',ident),p);idx[t]=ident
    save(HERE/'score_index.json',idx)
    seal('score_inputs.lock.json',[HERE/'score_index.json',HERE/'generation.lock.json']+list((HERE/'score_inputs').glob('*.json')))
    jobs('score');rows=[]
    for task,h in idx.items():
        for r in load(artifact('score','outputs',h))['output']['judgments']:rows.append(dict(task=task,arm='evidence_stages',**r))
    save(HERE/'predictions.json',{'rows':rows})
    seal('predictions.lock.json',[HERE/'predictions.json',HERE/'score_inputs.lock.json']+list((HERE/'score_outputs').glob('*.json'))+list((HERE/'attempts/score').glob('*/*.json')))
if __name__=='__main__':
    stages=sys.argv[1:] or ['prepare','generate','score']
    for stage in stages: {'prepare':prepare,'generate':generate,'score':score}[stage]()
