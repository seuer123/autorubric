"""Run the frozen fresh protocol on its 18-task extension, accounting for every slot."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
import os
from pathlib import Path
import sys
import time
RUN=Path(__file__).resolve().parent;BASE=RUN.parent;V3=BASE.parent;EXP=V3.parent
sys.path.insert(0,str(V3/'fresh'))
import method as frozen
wk=frozen.worker;shared=frozen.shared
from study_io import load,save,packed,sha,key
plan=load(RUN/'protocol.json');arms=plan['arms']
assert arms==list(frozen.ARMS) and wk.MODEL==plan['budget']['model']
assert sha(BASE/'materials.lock.json')==plan['materials_sha256'] and sha(BASE/'split.lock.json')==plan['split_sha256']
tasks=[r['task_id'] for r in load(BASE/'split.lock.json')['selection']]
assert len(tasks)==len(set(tasks))==18
frozen.RUN=shared.RUN=RUN;frozen.TASKS=tasks
wk.jdir=lambda _:RUN;wk.checked_obj=shared.checked
register0=shared.register;put0=shared.put_packet

def source(phase,t):
    p=BASE/phase/f'{t}.json'
    assert sha(p)==load(BASE/'materials.lock.json')['files'][str(p.relative_to(BASE))]
    return p
frozen.file_for=source

def submit(phase,p):
    h=key(p);prompt=p['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in p.items() if k!='instruction'})+'\n</protocol_data>'
    n=len(prompt.encode());receipt={'phase':phase,'packet_sha256':h,'prompt_utf8_bytes':n,'limit_bytes':160000,'status':'oversize' if n>160000 else 'eligible'}
    save(RUN/'preflight'/phase/f'{h}.json',receipt)
    if n<=160000:assert put0(phase,p)==h
    return h
shared.put_packet=submit

def register(path,files):
    if path.name=='design.lock.json':
        required=[RUN/'protocol.json',Path(__file__),BASE/'materials.lock.json',BASE/'split.lock.json',*sorted((RUN/'preflight/gen').glob('*.json'))]
        register0(path,files+required)
    else:register0(path,files)
shared.register=register

def prepare():
    for t in tasks:
        data=load(source('generation',t));assert len(data['support_pool'])==8 and len(packed(data['support_pool']).encode())<=2000000
    frozen.gen_inputs()
    idx=load(RUN/'gen_index.json');assert list(idx)==tasks and all(list(grid)==arms for grid in idx.values())
    print('design',sha(RUN/'design.lock.json'),flush=True)

def documents(phase):
    return sorted((RUN/f'{phase}_inputs').glob('*.json'))
def attempt_files(phase):
    return sorted((RUN/'attempts'/phase).glob('*/*.json'))
def stage_files(phase):
    return [*(RUN/f'{phase}_outputs').glob('*.json'),*attempt_files(phase),*(RUN/'exceptions'/phase).glob('*.json')]
def call_all(phase,nworkers):
    jobs=documents(phase)
    with ThreadPoolExecutor(max_workers=nworkers) as ex:
        pending={ex.submit(wk.call_job,('extended-eight',phase,p.stem)):p.stem for p in jobs}
        for n,f in enumerate(as_completed(pending),1):
            h=pending[f]
            try:status=f.result()
            except Exception as error:
                status='driver_exception';save(RUN/'exceptions'/phase/(h+'.json'),{'packet':h,'exception_class':type(error).__name__,'detail':str(error)[:450]})
            print(phase,n,'/',len(jobs),h[:9],status,flush=True)

def outcome(phase,h):
    if h is None:return None,'missing_generation'
    pf=load(RUN/'preflight'/phase/f'{h}.json')
    if pf['status']=='oversize':return None,'oversize_prompt'
    pp=RUN/f'{phase}_outputs'/f'{h}.json'
    if not pp.exists():
        if (RUN/'exceptions'/phase/f'{h}.json').exists():return None,'driver_exception'
        tries=list((RUN/'attempts'/phase/h).glob('*.json'))
        assert len(tries)==2,('missing terminal accounting',phase,h,len(tries))
        return None,'exhausted_two_attempts'
    try:return shared.validate_job(phase,h),None
    except Exception as error:return None,'receipt_validation_error:'+type(error).__name__

def gen(nworkers):
    shared.verify(RUN/'design.lock.json');call_all('gen',nworkers);rows=[]
    for t,groups in load(RUN/'gen_index.json').items():
        for a,h in groups.items():
            out,fail=outcome('gen',h);rows.append({'task':t,'arm':a,'gen_id':h,'status':'missing' if fail else 'ok','missing_reason':fail})
    assert len(rows)==72;save(RUN/'generation_status.json',{'rows':rows})
    register0(RUN/'generation.lock.json',[RUN/'design.lock.json',RUN/'generation_status.json',*stage_files('gen')])
    print('generation lock',sha(RUN/'generation.lock.json'),Counter(r['status'] for r in rows),flush=True)

def score_inputs():
    shared.verify(RUN/'generation.lock.json');rows=[];paths=[]
    for t,groups in load(RUN/'gen_index.json').items():
        p=source('scoring',t);paths.append(p);data=load(p);spec={k:data[k] for k in ('objective','policy','endpoints')}
        for q in data['queries']:
            tr,lookup=frozen.evidence(q,'current')
            for a,h in groups.items():
                out,fail=outcome('gen',h);s=None
                if out is not None:
                    packet={'instruction':wk.JUDGE,'input':spec,'rubric':out['criteria'],'queries':[tr]}
                    s=submit('score',packet)
                rows.append({'task':t,'query':q['trajectory_id'],'arm':a,'gen_id':h,'score_id':s,'event_lookup':lookup,'generation_missing_reason':fail})
    assert len(rows)==144;save(RUN/'score_index.json',rows)
    register0(RUN/'evaluation_inputs.lock.json',[RUN/'generation.lock.json',RUN/'score_index.json',*paths,*documents('score'),*(RUN/'preflight/score').glob('*.json')])
    print('scoring inputs',len(documents('score')),sha(RUN/'evaluation_inputs.lock.json'),flush=True)

def account(phase,slots):
    totals={}
    for arm in arms+['physical_union']:
        ids=[h for a,h in slots if (arm=='physical_union' or a==arm) and h]
        if arm=='physical_union':ids=sorted(set(ids))
        stats=Counter();metrics=Counter()
        for h in ids:
            pf=load(RUN/'preflight'/phase/f'{h}.json')
            stats['positions_or_unique_packets']+=1;stats['oversize']+=int(pf['status']=='oversize')
            for path in (RUN/'attempts'/phase/h).glob('*.json'):
                x=load(path);stats['attempts']+=1;stats['failed_attempts']+=int(x['status']!='ok');stats['attempts_without_usage']+=int(not x.get('usage'))
                stats['attempts_with_tool_events']+=int(bool(x.get('tool_events')))
                if x.get('usage'):metrics.update(x['usage'])
        totals[arm]={'counts':dict(stats),'observed_usage_sum':dict(metrics),'logical_slots_without_input':sum(1 for a,h in slots if h is None and (arm=='physical_union' or a==arm))}
    return totals
def score(nworkers):
    shared.verify(RUN/'evaluation_inputs.lock.json');call_all('score',nworkers);rows=[]
    positions=load(RUN/'score_index.json')
    for p in positions:
        out,fail=outcome('score',p['score_id']);base={k:p[k] for k in ['task','query','arm','gen_id','score_id']}
        if out is None:
            for e in ['C','R']:rows.append({**base,'endpoint':e,'state':None,'source_event_ids':[],'reason':None,'missing_reason':p['generation_missing_reason'] or fail})
        else:
            for j in out['judgments']:rows.append({**base,'endpoint':j['endpoint'],'state':j['state'],'source_event_ids':[p['event_lookup'][v] for v in j['evidence']],'reason':j['reason'],'missing_reason':None})
    assert len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==288
    save(RUN/'predictions.json',{'rows':rows})
    gens=load(RUN/'gen_index.json');c={'gen':account('gen',[(a,h) for g in gens.values() for a,h in g.items()]),'score':account('score',[(r['arm'],r['score_id']) for r in positions])}
    save(RUN/'costs.json',c)
    register0(RUN/'predictions.lock.json',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',*stage_files('score')])
    print('prediction lock',sha(RUN/'predictions.lock.json'),'missing',sum(r['state'] is None for r in rows),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','all','gen','score','verify']);p.add_argument('--workers',type=int,default=5);a=p.parse_args()
    if a.phase in ('all','prepare'):prepare()
    if a.phase in ('all','gen'):gen(a.workers)
    if a.phase in ('all','score'):score_inputs();score(a.workers)
    if a.phase=='verify':
        for n in ['design','generation','evaluation_inputs','predictions']:shared.verify(RUN/f'{n}.lock.json')
        print('All four locks verified')
