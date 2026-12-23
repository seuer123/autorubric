"""Same generic rubric and judge as v3. Reuse an old model receipt only on exact packet identity."""
import argparse
from collections import Counter
import hashlib
import os
from pathlib import Path
import sys
from select_once import HERE,EXP,REPO,BASE,OLD,lock,verify,load,save,sha,packed
sys.path.insert(0,str(OLD));import execute as prev
from study_io import key
ARM='intent_route_pair';prev.RUN=HERE;prev.shared.RUN=HERE;prev.wk.jdir=lambda _:HERE;prev.wk.checked_obj=prev.shared.checked
os.environ['SCALE_JOB_WORK']=str(HERE/'.scratch')
def bytes_except(o,field):return packed({k:v for k,v in o.items() if k!=field}).encode()
def stages(ph):return prev.stage_files(ph)
def status(ph,h):
    if h is None:return {'origin':'missing_upstream','hash':None}
    return load(HERE/'job_source'/ph/(h+'.json'))
def submit(ph,packet):
    h=prev.submit(ph,packet);target=HERE/f'{ph}_inputs'/f'{h}.json';old=OLD/f'{ph}_inputs'/f'{h}.json';out=OLD/f'{ph}_outputs'/f'{h}.json'
    meta={'hash':h,'origin':'new'}
    if target.exists() and old.exists() and out.exists():
        assert sha(target)==sha(old) and target.read_bytes()==old.read_bytes()
        prev.shared.verify(OLD/('generation.lock.json' if ph=='gen' else 'predictions.lock.json'))
        tmp=HERE/f'{ph}_outputs'/f'{h}.json';tmp.parent.mkdir(parents=True,exist_ok=True)
        if not tmp.exists():tmp.write_bytes(out.read_bytes())
        assert sha(tmp)==sha(out)
        meta={'hash':h,'origin':'exact_v3_reuse','old_input':str(old.relative_to(REPO)),'old_output':str(out.relative_to(REPO)),'old_output_sha256':sha(out),'old_attempts':[str(p.relative_to(REPO)) for p in sorted((OLD/'attempts'/ph/h).glob('*.json'))]}
    save(HERE/'job_source'/ph/f'{h}.json',meta);return h
def design():
    verify('selector.lock.json');verify('selection.lock.json')
    for name in ('design','generation','evaluation_inputs','predictions'):prev.shared.verify(OLD/f'{name}.lock.json')
    selected=load(HERE/'selection.json')['rows'];oldidx=load(OLD/'gen_index.json');new={};sources=[]
    for r in selected:
        t=r['task'];gp=BASE/'generation'/f'{t}.json';data=load(gp);by={tr['trajectory_id']:tr for tr in data['support_pool']}
        template=OLD/'gen_inputs'/(oldidx[t]['coverage']+'.json');baseline=load(template)
        assert baseline['instruction']==prev.wk.GEN+' '+prev.shared.BASELINE_TEXT and 'observation_index' not in baseline
        support=[prev.frozen.evidence(by[ID],'example_'+str(n))[0] for n,ID in enumerate(r['selected'],1)]
        packet={**baseline,'support':support};assert bytes_except(baseline,'support')==bytes_except(packet,'support')
        h=submit('gen',packet);new[t]={ARM:h};sources.extend([gp,template])
        if r['matches_historical_arms']:assert any(oldidx[t][a]==h for a in r['matches_historical_arms'])
    assert len(new)==18;save(HERE/'gen_index.json',new)
    files=[HERE/'protocol.json',HERE/'selection.lock.json',Path(__file__),OLD/'execute.py',OLD/'design.lock.json',OLD/'generation.lock.json',OLD/'predictions.lock.json',OLD/'evaluation_inputs.lock.json',BASE/'materials.lock.json',EXP/'scale_v3_dev/fresh/method.py',EXP/'scale_v2_dev/run.py',EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py',HERE/'gen_index.json',*sources,*sorted((HERE/'job_source/gen').glob('*.json')),*sorted((HERE/'preflight/gen').glob('*.json')),*sorted((HERE/'gen_inputs').glob('*.json'))]
    lock('design.lock.json',files);print('design',sha(HERE/'design.lock.json'),Counter(status('gen',a[ARM])['origin'] for a in new.values()),flush=True)
def gen():
    verify('design.lock.json');prev.call_all('gen',6);records=[]
    for t,v in load(HERE/'gen_index.json').items():
        h=v[ARM];out,fail=prev.outcome('gen',h);records.append({'task':t,'arm':ARM,'gen_id':h,'missing_reason':fail,'origin':status('gen',h)['origin']})
    save(HERE/'generation_status.json',{'rows':records});lock('generation.lock.json',[HERE/'design.lock.json',HERE/'generation_status.json',*stages('gen')]);print('generation',sha(HERE/'generation.lock.json'),flush=True)
def score_inputs():
    verify('generation.lock.json');idx=load(HERE/'gen_index.json');old=load(OLD/'score_index.json');rows=[];sources=[]
    for r in old:
        if r['arm']!='coverage':continue
        gp=idx[r['task']][ARM];rubric,fail=prev.outcome('gen',gp);s=None;template=OLD/'score_inputs'/f"{r['score_id']}.json";orig=load(template);sources.append(template)
        if rubric:
            packet={**orig,'rubric':rubric['criteria']};assert orig['instruction']==prev.wk.JUDGE and bytes_except(orig,'rubric')==bytes_except(packet,'rubric')
            s=submit('score',packet)
        rows.append({'task':r['task'],'query':r['query'],'arm':ARM,'gen_id':gp,'score_id':s,'template_score_id':r['score_id'],'generation_missing_reason':fail,'event_lookup':r['event_lookup'],'origin':status('score',s)['origin']})
    assert len(rows)==36;save(HERE/'score_index.json',rows);lock('evaluation_inputs.lock.json',[HERE/'generation.lock.json',HERE/'score_index.json',*sources,*sorted((HERE/'job_source/score').glob('*.json')),*sorted((HERE/'preflight/score').glob('*.json')),*sorted((HERE/'score_inputs').glob('*.json'))]);print('scoring',sha(HERE/'evaluation_inputs.lock.json'),Counter(r['origin'] for r in rows),flush=True)
def cost_one(where,ph,h):
    c=Counter();u=Counter()
    for p in sorted((where/'attempts'/ph/h).glob('*.json')):
        a=load(p);c['attempts']+=1;c['failed']+=int(a['status']!='ok');c['without_usage']+=int(not a.get('usage'));c['with_transport_notes']+=int(bool(a.get('transport_notes')));c['with_tool_events']+=int(bool(a.get('tool_events')));u.update(a.get('usage',{}))
    return {'attempts':dict(c),'usage':dict(u)}
def costs(gens,scores):
    positions=[{'task':x['task'],'query':None,'phase':'gen','arm':ARM,'id':x['gen_id'],'origin':x['origin']} for x in gens]+[{'task':x['task'],'query':x['query'],'phase':'score','arm':ARM,'id':x['score_id'],'origin':x['origin']} for x in scores]
    oi=load(OLD/'gen_index.json');os=load(OLD/'score_index.json')
    for t,arms in oi.items():
        for a,h in arms.items():positions.append(dict(task=t,query=None,phase='gen',arm=a,id=h,origin='historical_comparator'))
    positions.extend(dict(task=r['task'],query=r['query'],phase='score',arm=r['arm'],id=r['score_id'],origin='historical_comparator') for r in os)
    for p in positions:
        h=p['id'];ph=p['phase'];directory=HERE if p['origin']=='new' else OLD
        p.update(cost_one(directory,ph,h) if h else {'attempts':{},'usage':{}})
        p['receipt_path']=str((directory/(ph+'_outputs')/(h+'.json')).relative_to(REPO)) if h and (directory/(ph+'_outputs')/(h+'.json')).exists() else None
        p['incremental_attempts']=p['attempts'].get('attempts',0) if p['origin']=='new' else 0
    sums=[]
    for arm in [*prev.arms,ARM]:
        for ph in ['gen','score']:
            sub=[p for p in positions if p['phase']==ph and p['arm']==arm];c=Counter();u=Counter();inc=Counter()
            for p in sub:
                c.update(p['attempts']);u.update(p['usage'])
                if p['origin']=='new':inc.update(p['usage'])
            sums.append({'arm':arm,'phase':ph,'logical':len(sub),'origin_counts':dict(Counter(p['origin'] for p in sub)),'amortized_attempts':dict(c),'amortized_usage':dict(u),'incremental_usage':dict(inc),'incremental_attempts':sum(p['incremental_attempts'] for p in sub)})
    save(HERE/'costs.json',{'position_costs':positions,'arm_totals':sums,'old_physical_union_source':str((OLD/'costs.json').relative_to(REPO)),'old_physical_union_sha256':sha(OLD/'costs.json')})
def score():
    verify('evaluation_inputs.lock.json');prev.call_all('score',6);rows=[];idx=load(HERE/'score_index.json')
    for r in idx:
        out,fail=prev.outcome('score',r['score_id']);base={k:r[k] for k in ('task','query','arm','gen_id','score_id')}
        if not out:
            for ep in ['C','R']:rows.append({**base,'endpoint':ep,'state':None,'source_event_ids':[],'reason':None,'missing_reason':r['generation_missing_reason'] or fail})
        else:
            for e in out['judgments']:rows.append({**base,'endpoint':e['endpoint'],'state':e['state'],'source_event_ids':[r['event_lookup'][v] for v in e['evidence']],'reason':e['reason'],'missing_reason':None})
    assert len(rows)==len({(x['task'],x['query'],x['endpoint']) for x in rows})==72;save(HERE/'predictions.json',{'rows':rows});costs(load(HERE/'generation_status.json')['rows'],idx)
    lock('predictions.lock.json',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',*stages('score')]);print('predictions',sha(HERE/'predictions.lock.json'),'missing',sum(x['state'] is None for x in rows),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['all','prepare','gen','score','verify']);a=p.parse_args()
    if a.stage in ['all','prepare']:design()
    if a.stage in ['all','gen']:gen()
    if a.stage in ['all','score']:score_inputs();score()
    if a.stage=='verify':
        for n in ['selector','selection','design','generation','evaluation_inputs','predictions']:verify(n+'.lock.json')
        print('All six locks verified.')
