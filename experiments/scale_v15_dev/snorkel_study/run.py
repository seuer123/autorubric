"""Run the original text-only worker after selection and freeze every phase."""
from concurrent.futures import ThreadPoolExecutor
import os
from source_io import *
ARMS=('random_generic','coverage_generic','contrast_generic','contrast_conditional')
COND='Compare both executions on the same action and object. Bind authorization to exact terms before commitment; distinguish rejected attempts from changed terms actually recorded. Ground conditional rules and preserve uncertainty.'
assert len(COND.split())==len(wk.VARIANT['direct'].split())
def strict(text,phase,p):
    out=original(text,phase,p)
    if phase=='gen' and any(len(c['rule'].split())>120 for c in out['criteria']):raise ValueError('criterion exceeds 120 words')
    return out
original=wk.checked_obj
def put(stage,p):
    assert len(wire(p))<=160000
    h=key(p);save(HERE/(stage+'_inputs')/(h+'.json'),p);return h
def prepare():
    verify('support.lock.json');r=load(HERE/'selection.json')['history'][-1]
    assert r['launch'];idx={};task=r['task']
    for a in ARMS:
        which=a.split('_')[0];ids=r[which];docs=[]
        for n,i in enumerate(ids,1):
            d=load(HERE/'support'/task/(i+'.json'))
            docs.append(packet_events(d['events'],'history_'+str(n)))
        var=COND if a=='contrast_conditional' else wk.VARIANT['direct']
        idx[a]=put('gen',dict(instruction=wk.GEN+' '+var,input=spec(),support=docs))
    save(HERE/'gen_index.json',idx)
    g=load(HERE/'gen_inputs'/(idx['contrast_generic']+'.json'));c=load(HERE/'gen_inputs'/(idx['contrast_conditional']+'.json'))
    assert g['support']==c['support'] and g['input']==c['input'] and g['instruction']!=c['instruction']
    lock('design.lock.json',[HERE/n for n in ('run.py','support.lock.json','gen_index.json')]+list((HERE/'gen_inputs').glob('*.json'))+[EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py',EXP/'scale_v1/select_pairs.py'])
def physical(phase,hs):
    hs=list(dict.fromkeys(hs));wk.jdir=lambda _:HERE;wk.checked_obj=strict;os.environ['SCALE_JOB_WORK']=str(HERE/'_work')
    with ThreadPoolExecutor(max_workers=4) as ex:
        for h,s in zip(hs,ex.map(wk.call_job,[('tool',phase,h) for h in hs])):print(phase,h[:10],s,flush=True)
    for h in hs:
        att=list((HERE/'attempts'/phase/h).glob('*.json'));o=HERE/(phase+'_outputs')/(h+'.json')
        assert len(att) in (1,2) and (o.exists() or len(att)==2)
        if o.exists():
            rec=load(o);p=load(HERE/(phase+'_inputs')/(h+'.json'));assert key(p)==h==rec['packet_sha256'] and not rec['tool_events'] and rec['output']==strict(rec['raw'],phase,p)
def generate():
    verify('design.lock.json');gs=load(HERE/'gen_index.json');physical('gen',gs.values());lock('generation.lock.json',[HERE/'design.lock.json',*list((HERE/'gen_outputs').glob('*.json')),*list((HERE/'attempts/gen').glob('*/*.json'))])
def scores():
    verify('generation.lock.json');s=load(HERE/'selection.json');t=s['selected_task'];gs=load(HERE/'gen_index.json');idx={};pp=[]
    for q in ('Q1','Q2'):
        qt=packet_events(events(raw(q,t)),'current');save(HERE/'query'/(q+'.json'),qt);idx[q]={}
        for a in ARMS:
            o=HERE/'gen_outputs'/(gs[a]+'.json')
            if o.exists():
                p=dict(instruction=wk.JUDGE,input=spec(),rubric=load(o)['output']['criteria'],queries=[qt])
                idx[q][a]=put('score',p)
    save(HERE/'score_index.json',idx)
    lock('score_inputs.lock.json',[HERE/'generation.lock.json',HERE/'score_index.json',*list((HERE/'query').glob('*.json')),*list((HERE/'score_inputs').glob('*.json'))])
    physical('score',[h for x in idx.values() for h in x.values()]);rows=[]
    for q in idx:
        for a in ARMS:
            h=idx[q].get(a);op=HERE/'score_outputs'/(str(h)+'.json')
            if op.exists():res=load(op)['output']['judgments']
            else:res=[dict(endpoint=ep,state='missing',reason='No valid receipt in fixed budget',evidence=[]) for ep in END]
            for j in res:rows.append(dict(task=t,query=q,arm=a,endpoint=j['endpoint'],state=j['state'],evidence=j['evidence'],reason=j['reason']))
    assert len(rows)==16
    save(HERE/'predictions.json',{'rows':rows});lock('predictions.lock.json',[HERE/'predictions.json',HERE/'score_inputs.lock.json',*list((HERE/'score_outputs').glob('*.json')),*list((HERE/'attempts/score').glob('*/*.json'))])
if __name__=='__main__':
    for stage in sys.argv[1:] or ['prepare','gen','score']:{'prepare':prepare,'gen':generate,'score':scores}[stage]()
