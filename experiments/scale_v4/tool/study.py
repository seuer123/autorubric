"""Run the registered v4 instruction on the v3 same-pair direct inputs."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import os
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1];REPO=EXP.parent;V4=HERE.parent
OLD=EXP/'scale_v3_dev/next_cohort/study'
sys.path.insert(0,str(OLD))
import execute as prev
from study_io import sha,key,packed,save,load

ARM='grounded_boundary';DIRECT='grounded_direct';oldarms=prev.arms
plan=load(V4/'protocol.json');old_submit=prev.submit
prev.RUN=HERE;prev.shared.RUN=HERE;prev.wk.jdir=lambda _:HERE
prev.wk.checked_obj=prev.shared.checked
assert prev.wk.MODEL=='gpt-6.2-astra' and prev.shared.BUDGET['prompt_utf8_bytes_max']==160000
os.environ['SCALE_JOB_WORK']=str(HERE/'.scratch')
def verified_copy(src,dest):
    data=src.read_bytes()
    if dest.exists():assert dest.read_bytes()==data
    else:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    return sha(src)
def after_drop(obj,field):
    return packed({k:v for k,v in obj.items() if k!=field}).encode()
def check_change(before,after,field):
    assert list(before)==list(after) and after_drop(before,field)==after_drop(after,field)
def budget_receipt(phase,h):
    return load(HERE/'preflight'/phase/f'{h}.json')
def recost(phase,h,root):
    files=sorted((root/'attempts'/phase/h).glob('*.json'))
    tokens=Counter();c=Counter()
    for p in files:
        x=load(p);c['attempts']+=1;c['failed']+=int(x['status']!='ok');c['missing_usage']+=int(not x.get('usage'));c['tool_attempts']+=int(bool(x.get('tool_events')));tokens.update(x.get('usage',{}))
    return {'attempt_counts':dict(c),'usage':dict(tokens),'attempts':[p.name for p in files]}
def lock(stage,files):prev.register0(HERE/f'{stage}.lock.json',files)
def stage(phase):return prev.stage_files(phase)
def prepare():
    for l in ['design','generation','evaluation_inputs','predictions']:
        prev.shared.verify(OLD/f'{l}.lock.json')
    idx=load(OLD/'gen_index.json');si=load(OLD/'score_index.json');tas=list(idx)
    assert len(tas)==18 and len(si)==144 and len({(r['task'],r['query']) for r in si})==36
    # Copy sealed original method receipts byte-for-byte. Historic prediction values are not viewed here.
    files=[];records=[];by_phase={'gen':set(),'score':set()}
    for t,arms in idx.items():
        for a,h in arms.items():
            by_phase['gen'].add(h);records.append({'phase':'gen','task':t,'arm':a,'id':h,'query':None})
    for s in si:
        h=s['score_id'];by_phase['score'].add(h);records.append({'phase':'score','task':s['task'],'arm':s['arm'],'id':h,'query':s['query']})
    hashes={}
    for phase,hs in by_phase.items():
        for h in sorted(hs):
            src=[OLD/(phase+'_outputs')/(h+'.json'),*sorted((OLD/'attempts'/phase/h).glob('*.json'))]
            for p in src:
                rp=p.relative_to(OLD);new=HERE/'inherited'/rp
                hashes[str(rp)]=verified_copy(p,new);files.append(new)
    for n in ['predictions.json','costs.json','predictions.lock.json','gen_index.json','score_index.json','selection.json']:
        new=HERE/'inherited'/n;hashes[n]=verified_copy(OLD/n,new);files.append(new)
    ih=HERE/'inherited_receipts.json';save(ih,{'old_study':str(OLD.relative_to(REPO)),'old_prediction_lock':sha(OLD/'predictions.lock.json'),'copied_bytes_sha256':hashes,'logical_positions':records});files.append(ih)
    newidx={};pairs=[];sources=[]
    for t,arms in idx.items():
        h=arms[DIRECT];src=OLD/'gen_inputs'/f'{h}.json';before=load(src)
        assert key(before)==h and 'observation_index' not in before and len(before['support'])==2
        assert before['instruction']==prev.wk.GEN+' '+prev.shared.BASELINE_TEXT
        new={**before,'instruction':prev.wk.GEN+' '+plan['instruction']}
        check_change(before,new,'instruction')
        nh=old_submit('gen',new);newidx[t]={ARM:nh}
        pairs.append({'task':t,'baseline_packet':h,'new_packet':nh,'unchanged_generation_body_sha256':__import__('hashlib').sha256(after_drop(new,'instruction')).hexdigest(),'old_gen_input_path':str(src.relative_to(REPO))})
        sources.append(src)
    save(HERE/'gen_index.json',newidx);save(HERE/'same_pair.json',pairs)
    # Six concurrent workers match the previous extension. No other arm is executed.
    design={'arm':ARM,'tasks':tas,'logical_generation':18,'logical_score':36,'logical_endpoint_predictions':72,'workers':6,'same_pair':'grounded_direct','template_generation_instruction_sha256':__import__('hashlib').sha256((prev.wk.GEN+' '+plan['instruction']).encode()).hexdigest(),'missing':'Preserve null state in both endpoints for upstream missing/oversize/exhausted attempts. Never substitute task or score input.','root_relative_locks':True}
    save(HERE/'registration.json',design)
    files.extend([V4/'protocol.json',Path(__file__),OLD/'execute.py',EXP/'scale_v3_dev/fresh/method.py',EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py',EXP/'scale_v2_dev/run.py',OLD/'design.lock.json',OLD/'generation.lock.json',OLD/'evaluation_inputs.lock.json',OLD/'predictions.lock.json',OLD.parent/'materials.lock.json',HERE/'registration.json',HERE/'gen_index.json',HERE/'same_pair.json',*sources,*(HERE/'preflight/gen').glob('*.json'),*(HERE/'gen_inputs').glob('*.json')])
    lock('design',files);print('design',sha(HERE/'design.lock.json'),'unique gen',len(set(x[ARM] for x in newidx.values())),flush=True)

def gen():
    prev.shared.verify(HERE/'design.lock.json');prev.call_all('gen',6)
    rows=[]
    for t,v in load(HERE/'gen_index.json').items():
        h=v[ARM];out,fail=prev.outcome('gen',h);rows.append({'task':t,'arm':ARM,'gen_id':h,'missing_reason':fail})
    assert len(rows)==18;save(HERE/'generation_status.json',{'rows':rows})
    lock('generation',[HERE/'design.lock.json',HERE/'generation_status.json',*stage('gen')]);print('generation lock',sha(HERE/'generation.lock.json'),flush=True)

def prepare_score():
    prev.shared.verify(HERE/'generation.lock.json')
    idx=load(HERE/'gen_index.json');old=load(OLD/'score_index.json')
    rows=[];sources=[]
    for r in old:
        if r['arm']!=DIRECT:continue
        h=idx[r['task']][ARM];out,fail=prev.outcome('gen',h);s=None
        orig=OLD/'score_inputs'/f"{r['score_id']}.json";before=load(orig)
        assert before['instruction']==prev.wk.JUDGE and key(before)==r['score_id'] and len(before['queries'])==1 and before['queries'][0]['id']=='current'
        if out:
            new={**before,'rubric':out['criteria']};check_change(before,new,'rubric');s=old_submit('score',new)
        rows.append({'task':r['task'],'query':r['query'],'arm':ARM,'gen_id':h,'score_id':s,'old_score_id':r['score_id'],'unchanged_scoring_body_sha256':__import__('hashlib').sha256(after_drop(before,'rubric')).hexdigest(),'event_lookup':r['event_lookup'],'generation_missing_reason':fail})
        sources.append(orig)
    assert len(rows)==len({(x['task'],x['query']) for x in rows})==36
    save(HERE/'score_index.json',rows)
    lock('evaluation_inputs',[HERE/'generation.lock.json',HERE/'score_index.json',*sources,*(HERE/'preflight/score').glob('*.json'),*(HERE/'score_inputs').glob('*.json')])
    print('score inputs',sha(HERE/'evaluation_inputs.lock.json'),flush=True)

def account():
    olds=load(HERE/'inherited_receipts.json')['logical_positions']
    new=[dict(phase='gen',task=t,arm=ARM,id=v[ARM],query=None) for t,v in load(HERE/'gen_index.json').items()]+[dict(phase='score',task=r['task'],arm=ARM,id=r['score_id'],query=r['query']) for r in load(HERE/'score_index.json')]
    side=[];grouped=defaultdict(list);union=defaultdict(set)
    for r in olds+new:
        inherited=r['arm']!=ARM;root=HERE/'inherited' if inherited else HERE;h=r['id'];ph=r['phase']
        if h:
            usage=recost(ph,h,root);f=root/f'{ph}_outputs'/f'{h}.json'
            row={**r,**usage,'receipt':str(f.relative_to(HERE)) if f.exists() else None}
        else:row={**r,'usage':{},'attempt_counts':{},'attempts':[],'receipt':None}
        row['incremental_model_charges_this_run']=not inherited;side.append(row);grouped[r['task'],r['arm'],ph].append(row)
        if h:union['inherited' if inherited else 'new',ph].add(h)
    g=[]
    for (t,a,ph),items in grouped.items():
        c=Counter();u=Counter()
        for r in items:c.update(r['attempt_counts']);u.update(r['usage'])
        g.append({'task':t,'arm':a,'phase':ph,'logical_positions':len(items),'attempts':dict(c),'usage':dict(u),'cost_mode':'historical_amortized' if a!=ARM else 'current_run'})
    physical=[]
    for (side_id,ph),hs in union.items():
        root=HERE/'inherited' if side_id=='inherited' else HERE
        c=Counter();u=Counter()
        for h in sorted(hs):
            x=recost(ph,h,root);c.update(x['attempt_counts']);u.update(x['usage'])
        physical.append({'side':side_id,'phase':ph,'physical_packets':len(hs),'attempts':dict(c),'usage':dict(u)})
    save(HERE/'costs.json',{'logical_position_costs':side,'per_task_arm_phase':g,'physical_deduplicated':physical,'historical_incremental_calls':0,'interpretation':'Per-arm history is amortized across original identical packet hashes. Physical unions count each old or new job once. References and elapsed time are excluded from token counts.'})

def score():
    prev.shared.verify(HERE/'evaluation_inputs.lock.json');prev.call_all('score',6)
    rows=[]
    for r in load(HERE/'score_index.json'):
        o,err=prev.outcome('score',r['score_id']);base={k:r[k] for k in ['task','query','arm','gen_id','score_id']}
        if o is None:
            for e in ('C','R'):rows.append({**base,'endpoint':e,'state':None,'missing_reason':r['generation_missing_reason'] or err,'source_event_ids':[],'reason':None})
        else:
            for e in o['judgments']:rows.append({**base,'endpoint':e['endpoint'],'state':e['state'],'missing_reason':None,'source_event_ids':[r['event_lookup'][i] for i in e['evidence']],'reason':e['reason']})
    assert len(rows)==len({(r['task'],r['query'],r['endpoint']) for r in rows})==72;save(HERE/'predictions.json',{'rows':rows})
    account();lock('predictions',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',*stage('score')])
    print('prediction lock',sha(HERE/'predictions.lock.json'),'missing',sum(r['state'] is None for r in rows),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','all','gen','score','verify']);a=p.parse_args()
    if a.phase in ['prepare','all']:prepare()
    if a.phase in ['gen','all']:gen()
    if a.phase in ['score','all']:prepare_score();score()
    if a.phase=='verify':
        for phase in ['design','generation','evaluation_inputs','predictions']:prev.shared.verify(HERE/f'{phase}.lock.json')
        print('All four v4 locks verified')
