"""Recover two archived rubric pairs, then separately score each single archived Query."""
from pathlib import Path
import json
import os
import subprocess
import sys
from functools import cache

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
CONTRACT = HERE.parent/'generation_contract'
sys.path.insert(0,str(CONTRACT))
import contract_run as shared
lib = shared.lib
engine = shared.ENGINE
source = EXP/'formal_v1/tool/study'
aligned = EXP/'scale_v11_dev/aligned_replay'
tasks = {'t-0964a7e0f9fdbe0dfe':'q-87d0610cfd53ea5946','t-1ec99f18f712bb8124':'q-6ac71b4e8b76fb045b'}
arms = ['coverage','route_evidence']
lib.RUN = lib.shared.RUN = engine.RUN = HERE
lib.ARMS = engine.arms = arms
lib.wk.jdir = lambda _: HERE
os.environ['SCALE_JOB_WORK'] = str(HERE/'_work')
assert lib.wk.MODEL==shared.LIMIT['model']=='gpt-6.2-astra'
@cache
def manifest(path):return lib.load(path)['files']
def pinned(path,lock):
    assert lib.sha(path)==manifest(lock)[str(path.relative_to(EXP.parent))], path
    return lib.load(path)
def keep(name,data):lib.save(HERE/name,data)

def design():
    old_lock=source/'design.lock.json'
    idx=pinned(source/'gen_index.json',old_lock)
    selection=pinned(source/'selection.json',old_lock)
    paths=[Path(__file__),HERE/'protocol.json',CONTRACT/'protocol.json',CONTRACT/'contract_run.py',shared.SCHEMA,old_lock,source/'gen_index.json',source/'selection.json',EXP/'scale_v1/run_study.py',EXP/'scale_v7_dev/contract/study.py',EXP/'scale_v2_dev/run.py',EXP/'scale_v3_dev/next_cohort/study/execute.py']
    rows=[]
    for task in tasks:
        for arm in arms:
            ident=idx[task][arm]
            path=source/'gen_inputs'/(ident+'.json')
            old=pinned(path,old_lock)
            assert lib.key(old)==ident and len(old['support'])==2
            new=shared.new_generation(old)
            assert new['instruction']==old['instruction']+shared.PLAN['shared_generation_change']
            assert {k:v for k,v in old.items() if k!='instruction'}=={k:v for k,v in new.items() if k!='instruction'}
            key=shared.add_job('gen',new)
            rows.append(dict(task=task,arm=arm,prior_gen=ident,prior_source_sha=lib.sha(path),gen_id=key,pair=selection[task][arm]))
            paths.append(path)
    keep('gen_index.json',rows)
    lib.lock('design',[*paths,HERE/'gen_index.json',*lib.prepped('gen')])
    print('DESIGN',len(rows),'real generation slots',flush=True)

def generate():
    lib.verify('design')
    try:
        lib.wk.subprocess=shared.SchemaSubprocess()
        engine.call_all('gen',4)
    finally:lib.wk.subprocess=subprocess
    status=[]
    for row in lib.load(HERE/'gen_index.json'):
        response,miss=engine.outcome('gen',row['gen_id'])
        rules=response['criteria'] if response else None
        assert not rules or all(len(r['rule'].split())<=120 for r in rules)
        status.append(dict(**row,rubric=rules,missing=miss))
    keep('rubrics.json',status)
    keep('generation_costs.json',lib.account('gen',[(r['arm'],r['gen_id']) for r in status]))
    lib.lock('generation',[HERE/'design.lock.json',HERE/'rubrics.json',HERE/'generation_costs.json',*engine.stage_files('gen')])
    print('GENERATION',sum(bool(r['rubric']) for r in status),'of',len(status),flush=True)

def make_scores():
    lib.verify('generation')
    source_lock=aligned/'evaluation_inputs.lock.json'
    index=pinned(aligned/'score_index.json',source_lock)
    rows=[];paths=[source_lock,aligned/'score_index.json']
    for task,q in tasks.items():
        entries=[i for i in index if i['task']==task and i['query']==q]
        common=None;mapping=None;prior_ids=[]
        for i in entries:
            if not i['score_id']:continue
            path=aligned/'score_inputs'/(i['score_id']+'.json')
            p=pinned(path,source_lock)
            assert lib.key(p)==i['score_id'] and p['instruction']==lib.wk.JUDGE
            # These historical arms differ only in the rubric. No earlier outcome is read.
            body={k:v for k,v in p.items() if k!='rubric'}
            assert common is None or common==body
            common=body
            assert mapping is None or i['event_lookup']==mapping
            mapping=i['event_lookup'];paths.append(path);prior_ids.append(i['score_id'])
        assert len(prior_ids)>=2 and len(common['queries'])==1
        for gen in lib.load(HERE/'rubrics.json'):
            if gen['task']!=task:continue
            score=shared.add_job('score',{**common,'rubric':gen['rubric']}) if gen['rubric'] else None
            rows.append(dict(task=task,query=q,arm=gen['arm'],gen_id=gen['gen_id'],gen_missing=gen['missing'],score_id=score,template_ids=prior_ids,template_sha=lib.key(common),event_lookup=mapping))
    keep('score_index.json',rows)
    lib.lock('scoring',[HERE/'generation.lock.json',HERE/'score_index.json',*paths,*lib.prepped('score')])

def score():
    lib.verify('scoring')
    engine.call_all('score',4)
    rows=[];idx=lib.load(HERE/'score_index.json')
    for i in idx:
        r,m=engine.outcome('score',i['score_id'])
        for v in (r['judgments'] if r else [dict(endpoint=e,state=None,reason=None,evidence=[]) for e in ('C','R')]):
            rows.append({k:i[k] for k in ('task','query','arm','gen_id','score_id')}|{k:v[k] for k in ('endpoint','state','reason')}|dict(events=[i['event_lookup'][e] for e in v['evidence']],missing=i['gen_missing'] or m))
    keep('predictions.json',rows);keep('scoring_costs.json',lib.account('score',[(r['arm'],r['score_id']) for r in idx]))
    lib.lock('predictions',[HERE/'scoring.lock.json',HERE/'predictions.json',HERE/'scoring_costs.json',*engine.stage_files('score')])
    print('PREDICTIONS',len(rows),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='run':
        design();generate();make_scores();score()
    else:
        for stage in ('design','generation','scoring','predictions'):lib.verify(stage)
