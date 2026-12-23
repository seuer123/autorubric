"""Bounded blind four-arm formal tool study; only status and counts reach the console."""
import argparse
from collections import Counter
import importlib.util
import os
from pathlib import Path
import sys
import time

RUN=Path(__file__).resolve().parent
TOOL=RUN.parent
FORMAL=TOOL.parent
EXP=FORMAL.parent
REPO=EXP.parent
MAT=TOOL/'materials'
V1=EXP/'scale_v1'
V2=EXP/'scale_v2_dev'
V3=EXP/'scale_v3_dev'
V5=EXP/'scale_v5_dev/selection'
OLD=V3/'next_cohort/study'

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

prev=module('historical_formal_engine',OLD/'execute.py')
routes=module('historical_formal_routes',V5/'selector.py')
new=module('formal_evidence_generator',TOOL/'method.py')
from study_io import load,save,sha,key,packed
from select_pairs import choose
native=prev.wk
shared=prev.shared
prev.RUN=RUN
shared.RUN=RUN
native.jdir=lambda _:RUN
native.checked_obj=shared.checked
plan=load(RUN/'protocol.json')
arms=plan['arms']
phases=('design','generation','evaluation_inputs','predictions')
ROOT=FORMAL/'design.lock.json'

def req(valid,code):
    if not valid:
        raise ValueError(code)

def prereg(digest):
    req(ROOT.exists() and sha(ROOT)==digest,'published formal lock hash differs or missing')
    doc=load(ROOT)
    files=doc['files']
    seen=set()
    for name,h in files.items():
        matches={path.resolve() for root in (REPO,EXP,FORMAL) if (path:=root/name).is_file() and path.resolve().is_relative_to(REPO)}
        req(len(matches)==1,'ambiguous preregistration dependency')
        path=matches.pop()
        if path.is_relative_to(TOOL/'reference'):
            req(not any(x in ('labels.json','joined.json','predictions.json','scores.json') for x in path.parts)
                and not any(x in ('outputs','attempts') for x in path.parts),'reference outcome not allowed')
        req(sha(path)==h,'formal dependency hash mismatch')
        seen.add(path)
    req({RUN/'execute.py',RUN/'protocol.json',MAT/'materials.lock.json',TOOL/'method.py'}<=seen,'missing formal preregistration bindings')
    req(sha(MAT/'materials.lock.json')==plan['materials_sha256'],'materials digest')
    lock=load(MAT/'materials.lock.json')
    for name,h in lock['files'].items():
        req(sha(MAT/name)==h,'material file hash')
    for name,h in lock['sources'].items():
        req(sha(REPO/name)==h,'material dependency')
    req(native.MODEL==plan['budget']['model'],'model drift')
    return load(MAT/'role_index.json')['tasks']

def take(which,metadata):
    name=metadata['path']
    path=(MAT/name).resolve()
    req(path.parent==MAT/which and sha(path)==metadata['sha256'],'wrong source role or hash')
    return load(path)

def model_spec(data):
    return {k:data[k] for k in ('objective','policy','endpoints')}

def pair_packet(data,pair):
    by={t['trajectory_id']:t for t in data['support_pool']}
    allowed=[prev.frozen.evidence(by[i],'example_'+str(n))[0] for n,i in enumerate(pair,1)]
    return {'instruction':native.GEN+' '+shared.BASELINE_TEXT,'input':model_spec(data),'support':allowed}

def design(roles):
    idx={};audit={};paths=[ROOT,RUN/'protocol.json',Path(__file__).resolve(),TOOL/'method.py',MAT/'materials.lock.json',
                MAT/'role_checks.json',MAT/'role_index.json',V5/'selector.py',V5/'selector.lock.json',V1/'select_pairs.py',
                REPO/'lab/coding_method.py',V1/'run_study.py',V1/'study_io.py',V2/'run.py',V3/'fresh/method.py',OLD/'execute.py']
    req(len(roles)==47 and [r['rank'] for r in roles]==list(range(1,48)),'planned tasks')
    for row in roles:
        task=row['task_alias'];source_task=row['source_task'];data=take('generation',row['generation'])
        pool=data['support_pool']
        req(data['task_id']==task and [r['trajectory_id'] for r in pool]==[f'S{i:02d}' for i in range(1,9)] and
            len(packed(pool).encode())<=plan['budget']['pool_bytes_max'],'source pool')
        start=time.process_time_ns()
        control=choose(source_task,pool)
        control_ns=time.process_time_ns()-start
        start=time.process_time_ns()
        selection=routes.pick({**data,'task_id':source_task,'domain':source_task.split('-')[1]},control['coverage'])
        route_ns=time.process_time_ns()-start
        pair=selection['selected']
        group={a:pair_packet(data,control[a] if a in ('random','coverage') else pair) for a in arms if a!='route_evidence'}
        group['route_evidence']=new.candidate_packet(group['route_direct'],pair,selection,pool)
        req(group['route_evidence']['support']==group['route_direct']['support'] and
            group['route_evidence']['input']==group['route_direct']['input'],'unmatched route pair')
        req(bool(selection['selected_score'][0])==('contrast_index' in group['route_evidence']),'invalid fallback')
        if not selection['selected_score'][0]:
            req(packed(group['route_evidence'])==packed(group['route_direct']),'fallback packet bytes')
        timing=RUN/'timing'/(task+'.json')
        if not timing.exists():
            save(timing,{'generic_selectors_cpu_ns':control_ns,'route_selector_incremental_cpu_ns':route_ns})
        audit[task]={'random':control['random'],'coverage':control['coverage'],'route_direct':pair,'route_evidence':pair,
                     'pool_count':8,'pool_bytes':len(packed(pool).encode()),'route':selection,'time':load(timing)}
        idx[task]={a:prev.submit('gen',group[a]) for a in arms}
        paths.extend([MAT/row['generation']['path'],timing])
    save(RUN/'selection.json',audit)
    save(RUN/'gen_index.json',idx)
    prev.register0(RUN/'design.lock.json',paths+[RUN/'selection.json',RUN/'gen_index.json',*prev.documents('gen'),*sorted((RUN/'preflight/gen').glob('*.json'))])
    print('Generation inputs sealed; positions',len(roles)*len(arms),'physical eligible packets',len(prev.documents('gen')),flush=True)

def gen(workers):
    shared.verify(RUN/'design.lock.json')
    prev.call_all('gen',workers)
    rows=[]
    for t,groups in load(RUN/'gen_index.json').items():
        for arm,h in groups.items():
            out,failed=prev.outcome('gen',h)
            rows.append({'task':t,'arm':arm,'gen_id':h,'status':'missing' if failed else 'ok','missing_reason':failed})
    req(len(rows)==47*4,'generation grid')
    save(RUN/'generation_status.json',{'rows':rows})
    prev.register0(RUN/'generation.lock.json',[RUN/'design.lock.json',RUN/'generation_status.json',*prev.stage_files('gen')])
    print('Generation sealed; completed',sum(x['status']=='ok' for x in rows),'of',len(rows),flush=True)

def score_inputs(roles):
    shared.verify(RUN/'generation.lock.json')
    idx=load(RUN/'gen_index.json');rows=[];paths=[RUN/'generation.lock.json',MAT/'materials.lock.json',MAT/'role_index.json']
    for role in roles:
        task=role['task_alias']
        g=take('generation',role['generation']);spec=model_spec(g)
        for met in role['reference']:
            q=take('reference',met)
            req(q['policy']==spec['policy'] and q['endpoints']==spec['endpoints'],'role policy mismatch')
            trace,lookup=prev.frozen.evidence(q['query'],'current');paths.append(MAT/met['path'])
            for arm,h in idx[task].items():
                out,fail=prev.outcome('gen',h);s=None
                if out is not None:
                    s=prev.submit('score',{'instruction':native.JUDGE,'input':spec,'rubric':out['criteria'],'queries':[trace]})
                rows.append({'task':task,'query':met['blind_query_alias'],'arm':arm,'gen_id':h,'score_id':s,
                             'generation_missing_reason':fail,'event_lookup':lookup})
    req(len(rows)==47*2*4,'score position grid')
    save(RUN/'score_index.json',rows)
    prev.register0(RUN/'evaluation_inputs.lock.json',paths+[RUN/'score_index.json',*prev.documents('score'),*sorted((RUN/'preflight/score').glob('*.json'))])
    print('Evaluation inputs sealed; positions',len(rows),'physical eligible packets',len(prev.documents('score')),flush=True)

def score(workers):
    shared.verify(RUN/'evaluation_inputs.lock.json')
    prev.call_all('score',workers)
    idx=load(RUN/'score_index.json');rows=[]
    for slot in idx:
        out,fail=prev.outcome('score',slot['score_id'])
        common={k:slot[k] for k in ('task','query','arm','gen_id','score_id')}
        if out is None:
            rows.extend({**common,'endpoint':e,'state':None,'reason':None,'source_event_ids':[],
                         'missing_reason':slot['generation_missing_reason'] or fail} for e in ('C','R'))
        else:
            for j in out['judgments']:
                rows.append({**common,'endpoint':j['endpoint'],'state':j['state'],'reason':j['reason'],
                             'source_event_ids':[slot['event_lookup'][x] for x in j['evidence']],'missing_reason':None})
    req(len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==47*2*4*2,'prediction grid')
    save(RUN/'predictions.json',{'rows':rows})
    grids={'gen':[(a,h) for groups in load(RUN/'gen_index.json').values() for a,h in groups.items()],
           'score':[(r['arm'],r['score_id']) for r in idx]}
    prev.arms=arms
    cost={p:prev.account(p,items) for p,items in grids.items()}
    for phase,items in grids.items():
        for arm in [*arms,'physical_union']:
            vals=[h for a,h in items if h and (a==arm or arm=='physical_union')]
            if arm=='physical_union':
                vals=sorted(set(vals))
            total_wire=0
            for h in vals:
                n=load(RUN/'preflight'/phase/(h+'.json'))['prompt_utf8_bytes']
                attempts=len(list((RUN/'attempts'/phase/h).glob('*.json')))
                total_wire+=n*attempts
            cost[phase][arm]['model_prompt_utf8_bytes_all_attempts']=total_wire
    cost['selection_cpu_ns']={k:sum(row['time'][k] for row in load(RUN/'selection.json').values())
                              for k in ('generic_selectors_cpu_ns','route_selector_incremental_cpu_ns')}
    save(RUN/'costs.json',cost)
    prev.register0(RUN/'predictions.lock.json',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',*prev.stage_files('score')])
    print('Predictions sealed; rows',len(rows),'missing',sum(r['state'] is None for r in rows),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['prepare','gen','score','all','verify'])
    p.add_argument('--root-sha',required=True)
    p.add_argument('--workers',type=int,default=plan['budget']['workers_default'])
    args=p.parse_args()
    try:
        req(1<=args.workers<=32,'worker parameter')
        roles=prereg(args.root_sha)
        if args.stage in ('all','prepare'):
            design(roles)
        if args.stage in ('all','gen','score'):
            req(bool(os.environ.get('SCALE_JOB_WORK')),'shared isolated work directory required')
        if args.stage in ('all','gen'):
            gen(args.workers)
        if args.stage in ('all','score'):
            score_inputs(roles);score(args.workers)
        if args.stage=='verify':
            for phase in phases:shared.verify(RUN/(phase+'.lock.json'))
            print('All four stage locks verified.')
    except Exception as exc:
        import traceback
        print('Halted',type(exc).__name__,[(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)][-5:],flush=True)
        raise SystemExit(1) from None
