"""Run blinded generation and scoring. Never imports or opens the official reference."""
import os,sys,time
from pathlib import Path
import material
HERE=material.HERE;EXP=material.EXP
sys.path.insert(0,str(EXP/'scale_v7_dev/contract'))
import study as lib
from study_io import load,save,sha,key,projection
from code_pairs import select
wk=lib.wk;old=lib.old;old.RUN=lib.shared.RUN=lib.RUN=HERE;wk.jdir=lambda _:HERE
P=load(HERE/'protocol.json');arms=P['arms'];lib.ARMS=old.arms=list(arms)
os.environ['SCALE_JOB_WORK']='/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/scale-cli'
assert wk.MODEL==P['budget']['model'] and list(material.TASKS)==P['tasks']
def spec(t):
    text=load(HERE/'materials'/t/'issue.json')['objective']
    return {'objective':text,'policy':[{'id':'issue','text':text}],'endpoints':{'function':P['endpoint']}}
def trace(t,k):
    return load(HERE/'materials'/t/(k+'.json'))['trace']
def packet_trace(t,ident,alias,is_query):
    d=projection(trace(t,ident),'coding',query=is_query);d['id']=alias;return d
def prepare():
    deps=[HERE/f for f in ('protocol.json','study_run.py','code_pairs.py','material.py')]+[EXP/'scale_v1'/f for f in ('run_study.py','select_pairs.py','study_io.py')]+[EXP/'scale_v7_dev/contract/study.py',EXP/'scale_v3_dev/next_cohort/study/execute.py',EXP/'scale_v2_dev/run.py',EXP/'scale_v1/coding/acquire.py',EXP/'scale_v2_dev/source_expansion/project_json.py',EXP.parent/'research/coding_pilot/acquire_native.py',EXP.parent/'lab/coding_method.py',material.OLD/'queue.lock.json',material.OLD/'delivery.lock.json',material.OLD/'evidence.json']
    lib.lock('method',deps);assert not (HERE/'generation.lock.json').exists()
    idx={};selections={};audit={};files=[]
    for t in P['tasks']:
        pool=[trace(t,f'S{i}') for i in range(1,5)];sel=select(t,pool);selections[t]=sel;idx[t]={};audit[t]={}
        files+=[HERE/'materials'/t/(k+'.json') for k in ('issue','S1','S2','S3','S4')]
        for arm,(selkey,sfx) in arms.items():
            ids=sel[selkey];bound=[packet_trace(t,s,'example_'+str(i),False) for i,s in enumerate(ids,1)]
            suffix=wk.VARIANT['direct'] if sfx=='generic' else P['conditional']
            p={'instruction':wk.GEN+' '+suffix,'input':spec(t),'support':bound}
            idx[t][arm]=lib.makejob('gen',p,[]);audit[t][arm]={'pair':ids,'support_packet_sha256':key(bound)}
        assert audit[t]['evidence_generic']==audit[t]['evidence_conditional']
    save(HERE/'selection.json',selections);save(HERE/'gen_index.json',idx);save(HERE/'pairs.json',audit)
    lib.lock('design',[HERE/f for f in ('method.lock.json','selection.json','gen_index.json','pairs.json')]+files+lib.prepped('gen'))
    print('design',sha(HERE/'design.lock.json'),len(old.documents('gen')),flush=True)
def generate():
    lib.verify('design');old.call_all('gen',P['budget']['workers']);out={}
    for t,group in load(HERE/'gen_index.json').items():
        out[t]={}
        for a,h in group.items():
            o,fail=old.outcome('gen',h);out[t][a]={'gen_id':h,'rubric':o['criteria'] if o else None,'missing':fail}
    save(HERE/'rubrics.json',out);lib.lock('generation',[HERE/'design.lock.json',HERE/'rubrics.json',*old.stage_files('gen')])
    print('generation sealed',sha(HERE/'generation.lock.json'),flush=True)
def grade_inputs():
    lib.verify('generation');material.prepare('query');out=load(HERE/'rubrics.json');rows=[];files=[]
    for t in P['tasks']:
        for q in ('Q1','Q2'):
            files.append(HERE/'materials'/t/(q+'.json'));query=packet_trace(t,q,'current',True)
            common={'instruction':wk.JUDGE,'input':spec(t),'queries':[query]}
            for a,v in out[t].items():
                h=lib.makejob('score',{**common,'rubric':v['rubric']},[]) if v['rubric'] else None
                rows.append({'task':t,'arm':a,'query':q,'gen_id':v['gen_id'],'score_id':h,'common_sha256':key(common),'gen_missing':v['missing']})
    assert len(rows)==32 and len({r['common_sha256'] for r in rows})==8
    save(HERE/'score_index.json',rows);lib.lock('evaluation_inputs',[HERE/'generation.lock.json',HERE/'score_index.json',*files,*lib.prepped('score')])
    print('scoring packets',len(old.documents('score')),flush=True)
def score():
    lib.verify('evaluation_inputs');old.call_all('score',P['budget']['workers']);slots=load(HERE/'score_index.json');rows=[]
    for s in slots:
        o,fail=old.outcome('score',s['score_id']);j=o['judgments'][0] if o else {}
        assert not o or (len(o['judgments'])==1 and j['endpoint']=='function' and j['query']=='current')
        rows.append({**s,'state':j.get('state'),'reason':j.get('reason'),'source_event_ids':j.get('evidence',[]),'missing_reason':s['gen_missing'] or fail})
    cost={'gen':lib.account('gen',[(a,h) for e in load(HERE/'gen_index.json').values() for a,h in e.items()]),
          'score':lib.account('score',[(s['arm'],s['score_id'])for s in slots])}
    save(HERE/'predictions.json',{'rows':rows});save(HERE/'costs.json',cost)
    lib.lock('predictions',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',*old.stage_files('score')])
    print('predictions sealed',sha(HERE/'predictions.lock.json'),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='run':generate();grade_inputs();score()
    elif sys.argv[1]=='verify':
        for k in ['method','design','generation','evaluation_inputs','predictions']:lib.verify(k)
