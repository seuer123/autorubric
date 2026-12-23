"""Four prospective development arms. Every model receives only its sealed packet."""
import argparse
from pathlib import Path
import sys
import time
from collections import Counter

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V1=EXP/'scale_v1'
V2=EXP/'scale_v2_dev'
sys.path[:0]=[str(V2),str(V2/'grounded_selector'),str(V1)]
import selector as grounded
import run as shared
import run_study as worker
from study_io import load, save, key, sha, packed
from select_pairs import choose

RUN=HERE/'study'
shared.RUN=RUN
ARMS=load(HERE/'protocol.json')['arms']
TASKS=[r['task'] for r in load(HERE/'cohort.json')['allocation'] if r['eligible']]
SUPPLEMENT="The optional index links policy and observations in historical examples. Check those sources. It is incomplete and does not imply required steps or supply authority."
def requirement(ok,msg):
    if not ok:raise ValueError(msg)

def evidence(trace,alias):
    rows=[];lookup={}
    for i,e in enumerate(trace['events'],1):
        a=f'v{i:03}';lookup[a]=e['id']
        body={k:v for k,v in e.items() if k not in ('id','role')}
        text=body['text'] if set(body)=={'text'} else packed(body)
        rows.append([a,e['role'],text])
    requirement(len(lookup)==len(set(lookup.values())), 'Non-unique original event')
    return {'id':alias,'events':rows},lookup

def file_for(phase,task):
    p=HERE/phase/(task+'.json')
    requirement(sha(p)==load(HERE/'materials.lock.json')['files'][str(p.relative_to(HERE))], 'Input changed')
    return p
def run_jobs(phase,workers):
    worker.jdir=lambda _:RUN
    worker.checked_obj=shared.checked
    worker.run_jobs('expanded-fresh',phase,workers)
def gen_inputs():
    inputs=[];index={};sel={}
    for t in TASKS:
        path=file_for('generation',t);inputs.append(path)
        data=load(path);pool=data['support_pool'];by={x['trajectory_id']:x for x in pool}
        requirement(len(packed(pool).encode())<=2_000_000 and len(pool)>=3,'Pool budget')
        start=time.process_time_ns()
        old=choose(t,pool)
        policies={p['id'] for p in data['policy']}
        units={i:grounded.extract(s,policies) for i,s in by.items()}
        ids,why,_=grounded.select(units,old['coverage'])
        cpu=time.process_time_ns()-start
        idx={}; audit={'coverage':old['coverage'],'random':old['random'],'grounded':ids,'reason':why,
            'pool_bytes':len(packed(pool).encode()),'units_in_grounded_pair':sum(len(units[i]) for i in ids)}
        for a in ARMS:
            selected=old[a] if a in ('random','coverage') else ids
            pair=[];ledger=[]
            for n,i in enumerate(selected,1):
                alias='example_'+str(n)
                tr,lookup=evidence(by[i],alias)
                anchors={v:k for k,v in lookup.items()};pair.append(tr)
                for u in units[i]:
                    requirement(u['policy_id'] in policies,'Unknown referenced policy')
                    ledger.append(dict(example=alias,policy=u['policy_id'],events=[anchors[e] for e in u['event_ids']],
                        object=u['object_id'],operation=u['operation'],facet=u['facet'],value=u['value']))
            packet={'instruction':worker.GEN+' '+shared.BASELINE_TEXT,
                    'input':{k:data[k] for k in ('objective','policy','endpoints')},'support':pair}
            if a=='grounded_ledger' and ledger:
                packet['instruction']+=' '+SUPPLEMENT
                packet['observation_index']=ledger
            idx[a]=shared.put_packet('gen',packet)
        sel[t]=audit;index[t]=idx
        p=RUN/'timing'/(t+'.json')
        if not p.exists():save(p,{'pool_selection_extraction_cpu_ns':cpu})
    save(RUN/'gen_index.json',index);save(RUN/'selection.json',sel)
    files=[HERE/'protocol.json',HERE/'materials.lock.json',HERE/'split.json',Path(__file__),V2/'run.py',
           V2/'grounded_selector/selector.py',V1/'select_pairs.py',V1/'run_study.py',V1/'study_io.py',
           EXP.parent/'lab/coding_method.py',RUN/'gen_index.json',RUN/'selection.json',
           *inputs,*(RUN/'gen_inputs').glob('*.json'),*(RUN/'timing').glob('*.json')]
    shared.register(RUN/'design.lock.json',files)
    print('Frozen generation',len(TASKS),'tasks',len(list((RUN/'gen_inputs').glob('*.json'))),'unique packets',flush=True)
def generate(workers):
    shared.verify(RUN/'design.lock.json');run_jobs('gen',workers)
    for p in (RUN/'gen_inputs').glob('*.json'):shared.validate_job('gen',p.stem)
    shared.register(RUN/'generation.lock.json',[RUN/'design.lock.json',*(RUN/'gen_outputs').glob('*.json'),*(RUN/'attempts/gen').glob('*/*.json')])
def prepare_score():
    shared.verify(RUN/'generation.lock.json');paths=[];positions=[]
    for t,arms in load(RUN/'gen_index.json').items():
        p=file_for('scoring',t);data=load(p);paths.append(p);spec={k:data[k] for k in ('objective','policy','endpoints')}
        for q in data['queries']:
            trace,lookup=evidence(q,'current')
            for a,g in arms.items():
                rules=shared.validate_job('gen',g)['criteria']
                pack={'instruction':worker.JUDGE,'input':spec,'rubric':rules,'queries':[trace]}
                s=shared.put_packet('score',pack)
                positions.append(dict(task=t,query=q['trajectory_id'],arm=a,gen_id=g,score_id=s,event_lookup=lookup))
    save(RUN/'score_index.json',positions)
    shared.register(RUN/'evaluation_inputs.lock.json',[RUN/'generation.lock.json',RUN/'score_index.json',*paths,*(RUN/'score_inputs').glob('*.json')])
def predict(workers):
    shared.verify(RUN/'evaluation_inputs.lock.json');run_jobs('score',workers)
    positions=load(RUN/'score_index.json');rows=[]
    for r in positions:
        for e in shared.validate_job('score',r['score_id'])['judgments']:
            rows.append({**{k:v for k,v in r.items() if k!='event_lookup'},'endpoint':e['endpoint'],'state':e['state'],
                         'source_event_ids':[r['event_lookup'][i] for i in e['evidence']],'reason':e['reason']})
    requirement(len(rows)==len(TASKS)*2*len(ARMS)*2,'Incomplete prediction grid')
    save(RUN/'predictions.json',{'rows':rows})
    shared.register(RUN/'predictions.lock.json',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',
                      *(RUN/'score_outputs').glob('*.json'),*(RUN/'attempts/score').glob('*/*.json')])
def costs():
    gens=load(RUN/'gen_index.json');scores=load(RUN/'score_index.json');out={}
    def count(phase,jobs):
        c=Counter()
        for job in jobs:
            c['jobs']+=1
            for f in (RUN/'attempts'/phase/job).glob('*.json'):
                attempt=load(f)
                c['attempts']+=1;c['failed']+=int(attempt['status']!='ok')
                c['missing_usage']+=int(not attempt.get('usage'))
                c.update(attempt.get('usage',{}))
        return dict(c)
    for ph in ('gen','score'):
        grid={a:[v[a] for v in gens.values()] if ph=='gen' else [r['score_id'] for r in scores if r['arm']==a] for a in ARMS}
        out[ph]={'per_arm':{a:count(ph,js) for a,js in grid.items()},'physical':count(ph,sorted(set().union(*grid.values())))}
    save(RUN/'costs.json',out)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','all','gen','score','verify']);p.add_argument('--workers',type=int,default=4)
    args=p.parse_args()
    if args.stage in ('prepare','all'):gen_inputs()
    if args.stage in ('gen','all'):generate(args.workers)
    if args.stage in ('score','all'):prepare_score();predict(args.workers);costs()
    if args.stage=='verify':
        for lock in ['design','generation','evaluation_inputs','predictions']:shared.verify(RUN/(lock+'.lock.json'))
        costs()
