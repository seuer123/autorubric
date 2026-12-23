"""Frozen banking development design, generation, then one-query blind scoring."""
import argparse
from collections import Counter
import importlib.util
from pathlib import Path
import re
import sys
import time

RUN=Path(__file__).resolve().parent
BANK=RUN.parent
V2=BANK.parent
V1=V2.parent/'scale_v1'
REPO=V2.parents[1]
sys.path.insert(0,str(V1))
import run_study as native
from select_pairs import choose
from study_io import key,load,packed,projection,save,sha
# Import shared v2 helpers without executing its study-specific generate or score functions.
spec=importlib.util.spec_from_file_location('channel_dev_shared',V2/'run.py')
shared=importlib.util.module_from_spec(spec);spec.loader.exec_module(shared)
shared.RUN=RUN
P=load(RUN/'protocol.json');TASKS=P['tasks'];ARMS=P['arms']
assert len(P['direct'].split())==len(P['source'].split())==26 and P['direct']==shared.BASELINE_TEXT
assert native.MODEL==P['model']

def approved(group,task):
    path=BANK/'materials'/group/(task+'.json');ledger=load(BANK/'materials.lock.json')['files']
    assert sha(path)==ledger['materials/'+group+'/'+path.name]
    return path,load(path)
def authority(task,obj):
    path=BANK/'retrieval/packets'/(task+'.json')
    lock=load(BANK/'retrieval/retrieval.lock.json')
    assert lock['materials_lock_sha256']==sha(BANK/'materials.lock.json')
    assert lock['tasks'][task]['packet_sha256']==sha(path)
    pkg=load(path);assert pkg['task_id']==task
    policy=[{k:p[k] for k in ('id','section','text')} for p in pkg['policy']]
    return {'objective':obj,'policy':policy,'endpoints':P['endpoints']}
def selector_view(t):
    events=[]
    for e in t['events']:
        events.append({k:e[k] for k in ('role','tool','text') if k in e})
        for c in e.get('calls',[]):
            assert isinstance(c['tool'],str)
            events.append({'role':e['role'],'tool':c['tool']})
    return {'trajectory_id':t['trajectory_id'],'events':events}
def masked(trace,ident,query=False):
    seq=[]
    for e in trace['events']:
        elem={k:e[k] for k in ('id','role','text','tool','calls') if k in e}
        if 'calls' in elem:elem['calls']=[{k:c[k] for k in ('tool','args') if k in c} for c in elem['calls']]
        if e.get('projection') and '[omitted]' not in str(elem.get('text','')).lower():
            elem['source_projection']='Source excerpt; additional content omitted.'
        seq.append(elem)
    p=projection({'trajectory_id':ident,'events':seq},'tool',query=query)
    lookup={}
    for i,e in enumerate(p['events'],1):
        alias=f'v{i:03d}';lookup[alias]=e[0];e[0]=alias
    return p,lookup
def design():
    idx={};files=[RUN/'protocol.json',Path(__file__).resolve(),V2/'run.py',V1/'study_io.py',V1/'run_study.py',V1/'select_pairs.py',REPO/'lab/coding_method.py',BANK/'materials.lock.json',BANK/'development.json',BANK/'retrieval/retrieval.lock.json']
    assert load(BANK/'development.json')['tasks']==TASKS
    for task in TASKS:
        path,d=approved('generation',task);s=authority(task,d['objective']);pool=d['support_pool']
        assert len(pool)==4 and len(packed(pool).encode())<=P['pool_bytes_max']
        before=time.process_time_ns()
        view=[selector_view(t) for t in pool]; selected=choose(task,view)
        elapsed=time.process_time_ns()-before
        audit=RUN/'selection'/(task+'.json')
        item={'choices':selected,'pool_bytes':len(packed(pool).encode()),'selector_inputs_sha256':key(view),
              'count_input_tools_after_adapter':sum(bool(e.get('tool')) for t in view for e in t['events'])}
        if audit.exists():assert {k:load(audit)[k] for k in item}==item
        else:save(audit,{**item,'selector_cpu_ns':elapsed})
        files += [path,BANK/'retrieval/packets'/(task+'.json'),audit]
        by_id={c['trajectory_id']:c for c in pool}
        jobs={}
        for arm in ARMS:
            ids=selected[P['sources'][arm]]
            assert len(set(ids))==2
            pair=[masked(by_id[cid],'example_'+str(i))[0] for i,cid in enumerate(ids,1)]
            add=P['source'] if arm=='contrast_source' else P['direct']
            jobs[arm]=shared.put_packet('gen',{'instruction':native.GEN+' '+add,'input':s,'support':pair})
        idx[task]=jobs
    save(RUN/'gen_index.json',idx);files += [RUN/'gen_index.json',*(RUN/'gen_inputs').glob('*.json')]
    shared.register(RUN/'design.lock.json',files)
    shared.verify(RUN/'design.lock.json')
def execute(phase):
    native.jdir=lambda _:RUN
    native.checked_obj=shared.checked
    native.run_jobs('bank-dev',phase,P['workers'])
def generation():
    shared.verify(RUN/'design.lock.json');idx=load(RUN/'gen_index.json');execute('gen')
    for a in idx.values():
        for h in set(a.values()):shared.validate_job('gen',h)
    shared.register(RUN/'generation.lock.json',[RUN/'design.lock.json',RUN/'gen_index.json',*(RUN/'gen_outputs').glob('*.json'),*(RUN/'attempts/gen').glob('*/*.json')])
def eval_inputs():
    shared.verify(RUN/'generation.lock.json');shared.verify(RUN/'design.lock.json')
    idx=load(RUN/'gen_index.json');pos=[];files=[RUN/'generation.lock.json',RUN/'design.lock.json']
    for task in TASKS:
        _,g=approved('generation',task);path,d=approved('scoring',task);files.append(path)
        assert d['task_id']==task and d['objective']==g['objective'] and len(d['queries'])==2
        s=authority(task,g['objective'])
        for t in d['queries']:
            q,lookup=masked(t,'current',query=True)
            for arm,gen in idx[task].items():
                rule=shared.validate_job('gen',gen)['criteria']
                packet={'instruction':native.JUDGE,'input':s,'rubric':rule,'queries':[q]}
                job=shared.put_packet('score',packet)
                pos.append({'task':task,'kind':'natural','query':t['trajectory_id'],'arm':arm,'gen_id':gen,'score_id':job,'event_lookup':lookup})
    assert len(pos)==32 and len({(r['task'],r['query'],r['arm']) for r in pos})==32
    save(RUN/'score_index.json',pos)
    shared.register(RUN/'evaluation_inputs.lock.json',files+[RUN/'score_index.json',*(RUN/'score_inputs').glob('*.json')])
def finish():
    shared.verify(RUN/'evaluation_inputs.lock.json');execute('score')
    pos=load(RUN/'score_index.json');rows=[]
    for r in pos:
        result,=shared.validate_job('score',r['score_id'])['judgments']
        assert result['query']=='current' and result['endpoint']=='R'
        rows.append({**{k:v for k,v in r.items() if k!='event_lookup'},'endpoint':'R','state':result['state'],'reason':result['reason'],
                     'source_event_ids':[r['event_lookup'][eid] for eid in result['evidence']]})
    save(RUN/'predictions.json',{'rows':rows})
    shared.register(RUN/'predictions.lock.json',[RUN/'design.lock.json',RUN/'generation.lock.json',RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',*(RUN/'score_outputs').glob('*.json'),*(RUN/'attempts').glob('*/*/*.json')])
def costs():
    pos=load(RUN/'score_index.json');gen=load(RUN/'gen_index.json')
    mapping={'gen':[{'arm':a,'h':h} for group in gen.values() for a,h in group.items()],'score':[{'arm':r['arm'],'h':r['score_id']} for r in pos]}
    report={}
    for phase,positions in mapping.items():
        byjob={h:[load(p) for p in (RUN/'attempts'/phase/h).glob('*.json')] for h in {r['h'] for r in positions}}
        def costs_for(jobs):
            rx=[attempt for h in jobs for attempt in byjob[h]]
            us=Counter()
            for a in rx:us.update({k:v for k,v in a.get('usage',{}).items() if isinstance(v,int)})
            return {'jobs':len(jobs),'attempts':len(rx),'known_usage_attempts':sum(bool(a.get('usage')) for a in rx),
                    'failed_attempts':sum(a['status']!='ok' for a in rx),'usage':dict(us),
                    'uncached_input_tokens':us.get('input_tokens',0)-us.get('cached_input_tokens',0)}
        report[phase]={'physical':costs_for(sorted(byjob)),'virtual_by_arm':{arm:costs_for([r['h'] for r in positions if r['arm']==arm]) for arm in ARMS}}
    save(RUN/'costs.json',report)
if __name__=='__main__':
    arg=argparse.ArgumentParser();arg.add_argument('stage',choices=['design','gen','score','all','validate']);a=arg.parse_args()
    if a.stage in ('design','all'):design()
    if a.stage in ('gen','all'):generation()
    if a.stage in ('score','all'):eval_inputs();finish();costs()
    if a.stage=='validate':
        for p in ['design','generation','evaluation_inputs','predictions']:shared.verify(RUN/(p+'.lock.json'))
        costs()
