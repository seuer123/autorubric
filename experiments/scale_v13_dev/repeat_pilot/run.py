"""Run the pinned three-task return-fee development comparison. Never reads labels."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys,time
from zipfile import ZipFile
import material as mat

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
sys.path.insert(0,str(EXP/'scale_v7_dev/contract'))
import study as lib
from study_io import load,save,sha,key,packed
from support_branches import analyze_support,rank

engine=lib.old
engine.RUN=lib.shared.RUN=lib.RUN=HERE
lib.wk.jdir=lambda _: HERE
P=load(HERE/'protocol.json')
ARMS=list(P['arms'])
lib.ARMS=engine.arms=ARMS

def historical_selection(task,group,tools):
    rows={};pool=[]
    for i,s in enumerate(x for x in group['shots'] if x['role']=='S'):
        with ZipFile(mat.CACHE/f"submission-{s['submission']}.zip") as z: raw=z.read(s['source_member'])
        assert mat.digest(raw)==s['source_member_sha256']
        sid=f'S{i+1}'
        events,rows[sid]=analyze_support(raw,tools)
        pool.append(dict(trajectory_id=sid,events=events))
    tick=time.process_time_ns()
    baseline=lib.choose(task,pool)
    ns1=time.process_time_ns()-tick
    tick=time.process_time_ns()
    candidates=[(list(x),rank(x,rows)) for x in combinations(rows,2)]
    best=max(candidates,key=lambda x:len(x[1]))
    coverage=baseline['coverage']
    pair=best[0] if len(best[1])>len(rank(coverage,rows)) else coverage
    selected=set(rank(pair,rows))
    solo={sid:set(rank([sid,sid],rows)) for sid in rows}
    pair_only=selected-solo[pair[0]]-solo[pair[1]]
    ns2=time.process_time_ns()-tick
    return baseline,pair,dict(coverage=ns1,preview_commit_ranking=ns2),{'targets':len(selected),'pair_only_targets':len(pair_only),
                          'singleton_target_counts':{s:len(v) for s,v in solo.items()},'coverage_targets':len(rank(coverage,rows))}

def prepare():
    groups,ends,clocks,tools=mat.assets()
    historical={r['id']:r for r in load(mat.SOURCE/'support_capacity.json')['rows']}
    planfiles=[HERE/'protocol.json',HERE/'run.py',HERE/'material.py',mat.SOURCE/'capacity.py',mat.SOURCE/'cohort.py',
               mat.SOURCE/'support_capacity.json',*[mat.SOURCE/k for k in mat.PINS],
               EXP/'scale_v12_dev/state_queue/support_branches.py', EXP/'scale_v1/select_pairs.py',EXP/'scale_v1/run_study.py',
               EXP/'scale_v1/study_io.py',EXP/'scale_v7_dev/contract/study.py',EXP/'scale_v3_dev/next_cohort/study/execute.py',
               EXP/'scale_v3_dev/fresh/method.py',EXP/'scale_v2_dev/run.py']
    lib.lock('method',planfiles)
    roster={};selections={};times={};sources=[];inputs={};pairs={};common_hash=set()
    for task in mat.TASKS:
        tr=[mat.read_role(groups[task],ends[task],tools,'S',i) for i in range(6)]
        opener=tr[0][1][0]['content']
        assert all(t[0]['role']=='user' and t[0]['content']==opener for _,t,_ in tr)
        assert mat.digest(opener.encode())==clocks[task]['opening_sha256']
        pii=set().union(*(mat.identity_values(t) for _,t,_ in tr))
        sp=[mat.project(task,id_,t,pii) for id_,t,_ in tr]
        primary_opts=[];proofs=[]
        for sid,ts,src in tr:
            pol=[c['result'] for t in ts for c in t['tool_calls'] if c['name']=='get_policies'
                 and c['arguments'].get('topic')=='return' and c['result'].get('topic')=='return']
            assert pol and len({key(p) for p in pol})==1
            primary_opts.append(mat.business_rules(pol[0]))
            proofs.append({'support':sid,'same_policy_calls':len(pol),'original_policy_sha256':key(pol[0]),
                           'shared_business_projection_sha256':key(primary_opts[-1])})
        assert len({p['original_policy_sha256'] for p in proofs})==1;common_hash.add(proofs[0]['original_policy_sha256'])
        spec={'objective':sp[0]['events'][0]['text'],'as_of':clocks[task]['clock'],
              'policy':[{'source':'get_policies(topic=return)','rules':primary_opts[0]}],'endpoints':{'R':P['R']}}
        alias='t'+task.split('-')[0];gf=HERE/'generation'/(alias+'.json')
        save(gf,{**spec,'support_pool':sp});sources.append(gf)
        base,broad,clock,cap=historical_selection(task,groups[task],tools)
        frozen=historical[task]
        assert base['coverage']==frozen['coverage_pair'] and base['random']==frozen['random_pair'] and broad==frozen['structured_pair']
        assert cap['pair_only_targets']==frozen['pair_only_target_count']
        tick=time.process_time_ns();narrow=mat.choose_evidence(sp,base['coverage']);clock['narrow_ranking']=time.process_time_ns()-tick
        times[task]=clock
        selections[task]={'random':base['random'],'coverage':base['coverage'],'narrow':narrow,'broad':broad,'broad_evidence':cap}
        roster[task]={'alias':alias,'coordinate_source':'../state_development/structure.json','support':[r for _,_,r in tr],
                      'query':[{'id':f'Q{i+1}','submission':r['submission'],'trial':r['trial'],'member_sha256':r['source_member_sha256']}
                               for i,r in enumerate(g for g in groups[task]['shots'] if g['role']=='Q')],
                      'policy_reconciliation':proofs,'opening_sha256':clocks[task]['opening_sha256'],'clock':clocks[task]['clock']}
    assert len(common_hash)==1
    fallback=all(r['narrow']['pair']==r['coverage'] for r in selections.values())
    for task,r in selections.items():
        alias=roster[task]['alias']; gen=load(HERE/'generation'/(alias+'.json'))
        pool={s['trajectory_id']:s for s in gen.pop('support_pool')}
        evidence=r['broad'] if fallback else r['narrow']['pair']
        r['evidence_primary']=evidence
        r['primary_rule']='frozen_v12_preview_commit' if fallback else 'same_category_before_after'
        inputs[alias]={};pairs[alias]={}
        for arm,config in P['arms'].items():
            ids={'random':r['random'],'coverage':r['coverage'],'evidence':evidence}[config[0]]
            p={'instruction':lib.wk.GEN+' '+(lib.shared.BASELINE_TEXT if config[1]=='generic' else P['condition_text']),
               'input':gen,'support':[engine.frozen.evidence(pool[s],f'example_{i}')[0] for i,s in enumerate(ids,1)]}
            inputs[alias][arm]=lib.makejob('gen',p,[]);pairs[alias][arm]=ids
    if not (HERE/'selection_timing.json').exists():save(HERE/'selection_timing.json',times)
    save(HERE/'selection.json',selections);save(HERE/'pairs.json',pairs);save(HERE/'roster.json',roster);save(HERE/'gen_index.json',inputs)
    allfiles=[HERE/f for f in ['method.lock.json','roster.json','selection.json','selection_timing.json','gen_index.json','pairs.json']]
    lib.lock('design',[*allfiles,*sources,*lib.prepped('gen')])
    print('Design',sha(HERE/'design.lock.json'),len(engine.documents('gen')),'unique eligible generations;',[(t.split('-')[0],r['coverage'],r['narrow']['pair'],r['evidence_primary'],r['narrow']['singletons_with_both']) for t,r in selections.items()],flush=True)

def generate():
    lib.verify('design')
    engine.call_all('gen',P['workers'])
    rubrics={}
    for t,group in load(HERE/'gen_index.json').items():
        rubrics[t]={}
        for a,h in group.items():
            v,fail=engine.outcome('gen',h)
            rubrics[t][a]={'gen_id':h,'criteria':None if not v else v['criteria'],'missing_reason':fail}
    save(HERE/'rubrics.json',rubrics);lib.lock('generation',[HERE/'design.lock.json',HERE/'rubrics.json',*engine.stage_files('gen')])
    print('Generation',sha(HERE/'generation.lock.json'),flush=True)

def grade_inputs():
    lib.verify('generation');groups,ends,clocks,tools=mat.assets()
    rubric=load(HERE/'rubrics.json');rows=[];paths=[]
    for task,data in load(HERE/'roster.json').items():
        alias=data['alias'];spec=load(HERE/'generation'/(alias+'.json'));spec.pop('support_pool')
        support=[mat.read_role(groups[task],ends[task],tools,'S',i)[1] for i in range(6)]
        pii=set().union(*(mat.identity_values(turns) for turns in support))
        for i,r in enumerate(data['query']):
            q,turns,receipt=mat.read_role(groups[task],ends[task],tools,'Q',i)
            assert q==r['id'] and r['member_sha256']==receipt['source_member_sha256']
            projected=mat.project(task,q,turns,pii)
            assert projected['events'][0]['text']==spec['objective']
            path=HERE/'scoring'/f'{alias}_{q}.json'
            save(path,{'query':projected,'source':receipt});paths.append(path)
            trace,lookup=engine.frozen.evidence(projected,'current')
            common=dict(instruction=lib.wk.JUDGE,input=spec,queries=[trace])
            for a,v in rubric[alias].items():
                job=lib.makejob('score',{**common,'rubric':v['criteria']},[]) if v['criteria'] else None
                rows.append(dict(task=alias,query=q,arm=a,endpoint='R',gen_id=v['gen_id'],score_id=job,
                                 common_hash=key(common),lookup=lookup,generation_missing=v['missing_reason']))
    assert len(rows)==30 and len({r['common_hash'] for r in rows})==6
    save(HERE/'score_index.json',rows)
    lib.lock('evaluation_inputs',[HERE/'generation.lock.json',HERE/'score_index.json',*paths,*lib.prepped('score')])
    print('Scoring',len(engine.documents('score')),'unique eligible requests;',sha(HERE/'evaluation_inputs.lock.json'),flush=True)

def score():
    lib.verify('evaluation_inputs');engine.call_all('score',P['workers']);slots=load(HERE/'score_index.json');rows=[]
    for s in slots:
        a,fail=engine.outcome('score',s['score_id'])
        base={k:s[k] for k in ('task','query','arm','endpoint','gen_id','score_id')}
        if a:
            j,=a['judgments'];assert j['endpoint']=='R'
            rows.append({**base,'state':j['state'],'reason':j['reason'],'source_event_ids':[s['lookup'][v] for v in j['evidence']],'missing_reason':None})
        else:
            rows.append({**base,'state':None,'reason':None,'source_event_ids':[],'missing_reason':s['generation_missing'] or fail})
    assert len(rows)==len({(r['task'],r['query'],r['arm']) for r in rows})==30
    costs={'gen':lib.account('gen',[(a,h) for g in load(HERE/'gen_index.json').values() for a,h in g.items()]),
           'score':lib.account('score',[(r['arm'],r['score_id']) for r in slots])}
    save(HERE/'costs.json',costs);save(HERE/'predictions.json',{'rows':rows})
    lib.lock('predictions',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',*engine.stage_files('score')])
    print('Predictions',sha(HERE/'predictions.lock.json'),Counter(r['missing_reason'] for r in rows),flush=True)

if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='run':
        lib.verify('design');generate();grade_inputs();score()
    else:raise ValueError('prepare or run')
