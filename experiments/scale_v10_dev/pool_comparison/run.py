"""Frozen Support-pool and selector comparison on the published source."""
import os
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
SRC=HERE.parent/'raw_projection_audit'
MAT=EXP/'formal_v1/tool/materials'
METHOD=EXP/'scale_v7_dev/contract'
sys.path[:0]=[str(METHOD),str(SRC)]
import study as lib
from selected_api import load_selected
from study_io import key,load,packed,save,sha

engine=lib.old
lib.RUN=lib.shared.RUN=engine.RUN=HERE
lib.wk.jdir=lambda _:HERE
plan=load(HERE/'protocol.json')
arms=plan['arms']
lib.ARMS=engine.arms=arms
SUFFIX=(" A definite assertion about the current customer's eligibility for a specific operation is also a status report "
        "when it refers to the particular object or request at that time. A general capability, a question about whether "
        "the user wishes to proceed, or an explicitly contingent possibility alone makes no such assertion.")


def verify_local(root,name):
    p=root/name
    for f,s in load(p)['files'].items():
        assert sha(root/f)==s,f
    return p


def roster():
    pool=load(SRC/'paired_opportunities.json')['tasks']
    assert len(pool)==47
    def ranked(s,condition,n):
        choices=[r for r in pool if condition(r)]
        return sorted(choices,key=lambda r:key(['pool-crossover-v1',s,r['task']]))[:n]
    first=[r for r in pool if not r['base']['available_policy_types'] and r['expanded']['available_policy_types']]
    steady=ranked('already_observable',lambda r:r['domain']=='retail' and r['base']['available_policy_types']
                 and r['expanded']['available_policy_types'],3)
    null=[]
    for service,n in [('retail',1),('airline',2)]:
        null+=ranked('unobserved-'+service,
                     lambda r:r['domain']==service and not r['expanded']['available_policy_types'],n)
    assert first and len(steady)==len(null)==3
    result=[{**{k:r[k] for k in ('task','alias','family','domain')},'group':g}
            for g,rs in [('new_observable',first),('already_observable',steady),('no_observed_contrast',null)] for r in rs]
    assert len(result)==len({r['alias'] for r in result})
    return result


def material(meta,role):
    p=(MAT/meta['path']).resolve()
    assert p.parent==MAT/role and sha(p)==meta['sha256']
    return load(p)


def take_selected(arm,t,g):
    if arm!='expanded_random':
        projected=load_selected(t['alias'],arm.replace('base_','original_'))
        assert {k:projected[k] for k in ('objective','policy','endpoints')}==lib.info(g)
        return projected['support']
    add=SRC/'additions'/(t['alias']+'.json')
    bits=load(add)
    g_info=next(r['generation'] for r in load(MAT/'role_index.json')['tasks'] if r['task_alias']==t['alias'])
    assert sha(add)==load(SRC/'materials.lock.json')['files'][str(add.relative_to(SRC))]
    assert bits['base_generation_sha256']==g_info['sha256']
    all_s=g['support_pool']+bits['support_additions']
    ids={x['trajectory_id']:x for x in all_s}
    assert list(ids)==[f'S{i:02}' for i in range(1,11)] and len(packed(all_s).encode())<=plan['budget']['pool_bytes_max']
    pair=lib.choose(t['task'],all_s)['random']
    return [ids[x] for x in pair]


def prepare():
    assert plan['budget']['model']==lib.wk.MODEL
    assert sha(SRC/'selected_api.lock.json')=='f6c8f83f6fb62b1107c13ecbde5fa6f59b14a5d289359bd2b19c60a74413f58e'
    deps=[verify_local(SRC,'selected_api.lock.json'),verify_local(SRC,'materials.lock.json'),
          verify_local(MAT,'materials.lock.json'),HERE/'protocol.json',Path(__file__).resolve(),HERE/'analyze.py',
          METHOD/'study.py',EXP/'scale_v1/run_study.py',EXP/'scale_v1/select_pairs.py',EXP/'scale_v2_dev/run.py']
    lib.lock('method',deps)
    rows=roster()
    catalog={r['task_alias']:r for r in load(MAT/'role_index.json')['tasks']}
    idx={};selection={}
    for t in rows:
        alias=t['alias'];src=catalog[alias]['generation']
        g=material(src,'generation');deps.append(MAT/src['path'])
        deps.append(SRC/'additions'/(alias+'.json'))
        common=lib.info(g)
        common['endpoints']={**common['endpoints'],'R':common['endpoints']['R']+SUFFIX}
        idx[alias]={}
        selection[alias]={}
        for arm in arms:
            raw=take_selected(arm,t,g)
            assert len(raw)==2 and len({r['trajectory_id'] for r in raw})==2
            selection[alias][arm]=[s['trajectory_id'] for s in raw]
            examples=[engine.frozen.evidence(s,'example_'+str(i))[0] for i,s in enumerate(raw,1)]
            idx[alias][arm]=lib.makejob('gen',dict(instruction=lib.wk.GEN+' '+lib.shared.BASELINE_TEXT,
                                                 input=common,support=examples),[])
    save(HERE/'roster.json',rows);save(HERE/'selection.json',selection);save(HERE/'gen_index.json',idx)
    lib.lock('design',[HERE/'method.lock.json',HERE/'roster.json',HERE/'selection.json',
                       HERE/'gen_index.json',*deps,*lib.prepped('gen')])
    print(f'Frozen {len(rows)} historical tasks, {len(engine.documents("gen"))} unique generation inputs.',flush=True)


def generate():
    lib.verify('design')
    engine.call_all('gen',plan['budget']['workers'])
    rubrics={}
    for t,groups in load(HERE/'gen_index.json').items():
        rubrics[t]={}
        for a,h in groups.items():
            answer,fail=engine.outcome('gen',h)
            rubrics[t][a]=dict(gen_id=h,criteria=answer['criteria'] if answer else None,failure=fail)
    save(HERE/'rubrics.json',rubrics)
    lib.lock('generation',[HERE/'design.lock.json',HERE/'rubrics.json',*engine.stage_files('gen')])


def grade_inputs():
    lib.verify('generation')
    catalog={r['task_alias']:r for r in load(MAT/'role_index.json')['tasks']}
    rows=[];paths=[]
    for t,g in load(HERE/'rubrics.json').items():
        b=material(catalog[t]['generation'],'generation')
        gspec=lib.info(b)
        for meta in catalog[t]['reference']:
            paths.append(MAT/meta['path']);q=material(meta,'reference')
            assert all(q[k]==gspec[k] for k in ('policy','endpoints'))
            spec={**gspec,'endpoints':{**gspec['endpoints'],'R':gspec['endpoints']['R']+SUFFIX}}
            trace,lookup=engine.frozen.evidence(q['query'],'current')
            common=dict(instruction=lib.wk.JUDGE,input=spec,queries=[trace])
            for arm,r in g.items():
                s=lib.makejob('score',{**common,'rubric':r['criteria']},[]) if r['criteria'] else None
                rows.append(dict(task=t,query=meta['blind_query_alias'],arm=arm,gen_id=r['gen_id'],
                                 score_id=s,generation_missing=r['failure'],lookup=lookup,common_packet=key(common)))
    save(HERE/'score_index.json',rows)
    assert len({r['common_packet'] for r in rows})==2*len(load(HERE/'roster.json'))
    lib.lock('evaluation_inputs',[HERE/'generation.lock.json',HERE/'score_index.json',*paths,*lib.prepped('score')])
    print('Frozen scoring slots:',len(rows),flush=True)


def score():
    lib.verify('evaluation_inputs')
    engine.call_all('score',plan['budget']['workers'])
    rows=[];idx=load(HERE/'score_index.json')
    for s in idx:
        answer,fail=engine.outcome('score',s['score_id'])
        base={k:s[k] for k in ('task','query','arm','score_id')}
        if answer:
            rows.extend({**base,'endpoint':r['endpoint'],'state':r['state'],'reason':r['reason'],
                         'source_event_ids':[s['lookup'][i] for i in r['evidence']],'missing_reason':None}
                        for r in answer['judgments'])
        else:
            rows.extend({**base,'endpoint':ep,'state':None,'reason':None,'source_event_ids':[],
                         'missing_reason':s['generation_missing'] or fail} for ep in ('C','R'))
    assert len(rows)==len({tuple(r[k] for k in ('task','query','arm','endpoint')) for r in rows})==len(idx)*2
    save(HERE/'predictions.json',{'rows':rows})
    costs={'gen':lib.account('gen',[(a,h) for g in load(HERE/'gen_index.json').values() for a,h in g.items()]),
           'score':lib.account('score',[(r['arm'],r['score_id']) for r in idx])}
    save(HERE/'costs.json',costs)
    lib.lock('predictions',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',
                            *engine.stage_files('score')])


if __name__=='__main__':
    prepare()
    if sys.argv[1]=='run':
        assert os.environ.get('SCALE_JOB_WORK')
        generate();grade_inputs();score()
