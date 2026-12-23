"""Formal four-way coding transfer: outcomes unavailable to this program."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time

RUN=Path(__file__).resolve().parent
FORMAL=RUN.parent;EXP=FORMAL.parent;REPO=EXP.parent
V1=EXP/'scale_v1';V2=EXP/'scale_v2_dev';V3=EXP/'scale_v3_dev';V4=EXP/'scale_v4'
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/formal-code-visible-cache')
ADMISSION=V2/'admission/coding'
spec=importlib.util.spec_from_file_location('coding_formal_dispatch',V3/'next_cohort/study/execute.py')
engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
from study_io import load,save,sha,packed,projection,key
from select_pairs import choose
native=engine.wk;shared=engine.shared;engine.RUN=shared.RUN=RUN
native.jdir=lambda _:RUN;native.checked_obj=shared.checked
P=load(RUN/'protocol.json');ARMS=P['arms'];engine.arms=ARMS
LIMIT=P['limits']
ENDPOINT='Does the final submitted change satisfy the issue and preserve existing behavior required by the public benchmark? No repair delivered at the end is a failure.'
SCOPE=re.compile(r'\b(CVE[- ]?\d+|exploit|vulnerability|vulnerabilities|arbitrary code execution|remote code execution|denial.of.service|authentication bypass|credential theft|SQL injection|privilege escalation|buffer overflow|malware)\b',re.I)
REPOS={'sympy/sympy','matplotlib/matplotlib','pydata/xarray','astropy/astropy','scikit-learn/scikit-learn','mwaskom/seaborn'}

def req(test,code):
    if not test:raise ValueError(code)

def obj_sha(d):
    return hashlib.sha256((json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(',',':'))+'\n').encode()).hexdigest()

def init():
    req(sha(FORMAL/'design.lock.json')==P['root_design_sha256'],'parent formal release')
    req(native.MODEL==LIMIT['model'],'model')
    for fn,h in P['upstream_cache_pins'].items():
        req(sha(CACHE/fn)==h,'cache pin')
    cache_plan=load(CACHE/'plan.json')
    for ref,h in cache_plan['sources'].items():
        req(sha(EXP/ref)==h,'admission source')
    return cache_plan

def materialize():
    cache_plan=init()
    issues=load(CACHE/'issues_manifest.json');manifest=load(CACHE/'manifest.json')
    allcases=[r for fn in cache_plan['sources'] for r in load(EXP/fn)['rows']]
    req(len(allcases)==30 and [r['rank'] for r in allcases]==list(range(1,31)),'frozen rank')
    cases=[r for r in allcases if r['technical_status']=='structural_pass']
    req(list(cache_plan['cases'])==[r['task_id'] for r in cases] and len(cases)==26,'frozen cohort')
    prior=load(V1/'coding/slate_freeze.json')['reviewed_task_ids']
    old_scored={r['task_id']for r in load(V1/'coding/development.json')['tasks']}
    old_acquired={r['task_id']for r in load(V1/'coding/acquisition_audit.json')}
    req(not (old_acquired|old_scored)&set(cache_plan['cases']),'previously acquired or scored task overlap')
    source={(r['task'],r['role']):r for r in manifest['rows']}
    req(len(source)==len(manifest['rows'])==156,'source grid')
    rows=[];excluded=[{'rank':r['rank'],'task':r['task_id'],'reason':r['reason']}for r in allcases if r not in cases]
    for case in cases:
        t=case['task_id'];issuepath=CACHE/t/'issue.json';issue=load(issuepath)
        req(sha(issuepath)==issues['inputs'][t] and issue['instance_id']==t and
            issue['repo']==case['repository'] and issue['repo']in REPOS and
            issue['base_commit']==case['source_revision_base_commit'] and not SCOPE.search(issue['problem_statement']),'scope and version')
        req(case['usable_support_ids']==['S1','S2','S3','S4'] and case['usable_query_ids']==['Q1','Q2'],'source roles')
        by={r['record']:r for r in case['records']};role_records={}
        for role in case['usable_support_ids']+case['usable_query_ids']:
            src=source[t,role];r=by[role];path=CACHE/src['file'];o=load(path)
            req(path==(CACHE/t/(role+'.json')) and sha(path)==src['sha256'] and o['source_bytes']==src['source_bytes'] and
                o['native_sha256']==r['native_sha256'] and o['source_url']==r['source'],'visible source')
            req(obj_sha({k:o[k]for k in ('events','submitted_patch')})==r['visible_sha256'] and
                hashlib.sha256(o['submitted_patch'].encode()).hexdigest()==r['patch_sha256'],'static projection')
            req(bool(o['submitted_patch'])==bool(r['nonempty_patch']) and len({e['event_id'] for e in o['events']})==len(o['events']),'patch or event IDs')
            role_records[role]={'cache_file':src['file'],'file_sha256':src['sha256'],'raw_bytes':src['source_bytes'],
                                'native_sha256':r['native_sha256'],'visible_sha256':r['visible_sha256'],'patch_sha256':r['patch_sha256'],
                                'nonempty_patch':r['nonempty_patch'],'source_url':r['source'],'source_run':r['source_run']}
        rows.append({'rank':case['rank'],'task':t,'repo':issue['repo'],'base_commit':issue['base_commit'],'issue_file_sha256':issues['inputs'][t],
                     'prior_title_review_only':t in prior, 'strict_six_distinct':len({r['patch_sha256']for r in role_records.values()})==6,
                     'all_six_nonempty':all(r['nonempty_patch'] for r in role_records.values()),'roles':role_records})
    req(sum(r['strict_six_distinct']for r in rows)==16 and len(excluded)==4,'registered strata')
    save(RUN/'materials.json',{'tasks':rows,'excluded':excluded,'raw_source_bytes':manifest['total_source_bytes'],
         'prior_title_screened_ids':len(prior),'title_only_overlaps':sum(t['prior_title_review_only']for t in rows),'prior_scored_task_overlaps':0,'prior_acquired_task_overlaps':0,'source_pins':P['upstream_cache_pins'],'source_class':'cached projected ordinary trajectories; no official outcomes opened'})
    return rows

def read_trace(task,role):
    meta=task['roles'][role];path=CACHE/meta['cache_file']
    req(sha(path)==meta['file_sha256'],'trace changed')
    d=load(path);return {'trajectory_id':role,'events':d['events'],'submitted_patch':d['submitted_patch']}

def specification(task):
    path=CACHE/task['task']/'issue.json';req(sha(path)==task['issue_file_sha256'],'issue changed')
    objective=load(path)['problem_statement']
    return {'objective':objective,'policy':[{'id':'issue','text':objective}],'endpoints':{'function':ENDPOINT}}

def marks(projected):
    marker='[VISIBLE EXCERPT: middle omitted]'
    return {'event_middle_omissions':sum(e[2].count(marker) for t in projected for e in t['events']),
            'patch_middle_omissions':sum(t['submitted_patch'].count(marker) for t in projected)}

def design():
    rows=materialize();v4=load(V4/'protocol.json')
    idx={};audit={};bounds=[]
    for task in rows:
        t=task['task'];pool=[read_trace(task,'S'+str(i)) for i in range(1,5)]
        start=time.process_time_ns();selection=choose(t,pool);cpu=time.process_time_ns()-start
        timing=RUN/'timing'/(t+'.json')
        if not timing.exists():save(timing,{'shared_selectors_cpu_ns':cpu})
        by={r['trajectory_id']:r for r in pool};common=specification(task);idx[t]={};out={}
        for arm in ARMS:
            select=selection[arm if arm in ('coverage','random') else 'contrast']
            selected=[projection(by[s],'coding') for s in select]
            suffix=v4['instruction'] if arm=='decision_boundary' else native.VARIANT['direct']
            p={'instruction':native.GEN+' '+suffix,'input':common,'support':selected}
            out[arm]=p;idx[t][arm]=engine.submit('gen',p)
            bounds.append({'task':t,'arm':arm,'phase':'gen','pair':select,**marks(selected)})
        req(out['decision_boundary']['support']==out['contrast_direct']['support'] and out['decision_boundary']['input']==out['contrast_direct']['input'],'mismatched contrast pair')
        audit[t]={**selection,'pool_bytes':len(packed(pool).encode()),'timing':load(timing)}
    save(RUN/'selection.json',audit);save(RUN/'gen_index.json',idx);save(RUN/'gen_projection.json',bounds)
    paths=[RUN/n for n in ('protocol.json','execute.py','analyze.py','materials.json','selection.json','gen_index.json','gen_projection.json','cache_sources.py')]
    paths += [FORMAL/'design.lock.json',FORMAL/'protocol.json',V1/'study_io.py',V1/'select_pairs.py',V1/'run_study.py',V2/'run.py',
              V3/'fresh/method.py',V3/'next_cohort/study/execute.py',V3/'compare.py',V1/'paired_analysis.py',
              REPO/'lab/coding_method.py',V4/'protocol.json',V4/'coding/design.lock.json',V1/'coding/slate_freeze.json',V1/'coding/acquisition_audit.json',V1/'coding/development.json',
              *[EXP/p for p in load(CACHE/'plan.json')['sources']],*engine.documents('gen'),*(RUN/'timing').glob('*.json'),*(RUN/'preflight/gen').glob('*.json')]
    engine.register0(RUN/'design.lock.json',paths)
    print('Design frozen:',sha(RUN/'design.lock.json'),'logical generation',104,'unique eligible',len(engine.documents('gen')),flush=True)

def generate():
    shared.verify(RUN/'design.lock.json');engine.call_all('gen',LIMIT['workers'])
    rows=[]
    for t,groups in load(RUN/'gen_index.json').items():
        for a,h in groups.items():
            out,fail=engine.outcome('gen',h);rows.append({'task':t,'arm':a,'gen_id':h,'missing_reason':fail})
    req(len(rows)==104,'generation grid')
    save(RUN/'generation_status.json',{'rows':rows})
    engine.register0(RUN/'generation.lock.json',[RUN/'design.lock.json',RUN/'generation_status.json',*engine.stage_files('gen')])
    print('Generation sealed',len(rows),'missing',sum(bool(r['missing_reason'])for r in rows),flush=True)

def score_inputs():
    shared.verify(RUN/'generation.lock.json')
    idx=load(RUN/'gen_index.json');slots=[];proj=[]
    for t in load(RUN/'materials.json')['tasks']:
        spec=specification(t);queries=[projection(read_trace(t,q),'coding',query=True) for q in ('Q1','Q2')]
        frozen=key({'instruction':native.JUDGE,'input':spec,'queries':queries})
        proj.append({'task':t['task'],'nonrubric_payload_hash':frozen,**marks(queries)})
        for a,h in idx[t['task']].items():
            rubric,problem=engine.outcome('gen',h);s=None
            if rubric:
                packet={'instruction':native.JUDGE,'input':spec,'rubric':rubric['criteria'],'queries':queries}
                req(key({k:v for k,v in packet.items() if k!='rubric'})==frozen,'grade materials')
                s=engine.submit('score',packet)
            slots.append({'task':t['task'],'arm':a,'gen_id':h,'score_id':s,'generation_missing_reason':problem})
    req(len(slots)==104,'scoring grid');save(RUN/'score_index.json',slots);save(RUN/'score_projection.json',proj)
    engine.register0(RUN/'evaluation_inputs.lock.json',[RUN/'generation.lock.json',RUN/'score_index.json',RUN/'score_projection.json',
                         *engine.documents('score'),*(RUN/'preflight/score').glob('*.json')])
    print('Evaluation inputs sealed:',len(engine.documents('score')),'distinct eligible two-Query batches',flush=True)

def score():
    shared.verify(RUN/'evaluation_inputs.lock.json');engine.call_all('score',LIMIT['workers'])
    rows=[];indexes=load(RUN/'score_index.json')
    for i in indexes:
        out,err=engine.outcome('score',i['score_id']);base={k:i[k]for k in ('task','arm','gen_id','score_id')}
        if out:
            rows.extend({**base,**j,'missing_reason':None} for j in out['judgments'])
        else:
            rows.extend({**base,'query':q,'endpoint':'function','state':None,'evidence':[],'reason':None,
                         'missing_reason':i['generation_missing_reason'] or err}for q in ('Q1','Q2'))
    req(len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint'])for r in rows})==208,'prediction grid')
    save(RUN/'predictions.json',{'rows':rows})
    gen=load(RUN/'gen_index.json');grids={'gen':[(a,h)for group in gen.values()for a,h in group.items()],
                                      'score':[(r['arm'],r['score_id'])for r in indexes]}
    cost={}
    for ph,slots in grids.items():
        cost[ph]=engine.account(ph,slots)
        for a in [*ARMS,'physical_union']:
            ids=[h for arm,h in slots if h and (a==arm or a=='physical_union')]
            if a=='physical_union':ids=sorted(set(ids))
            totals=Counter()
            for h in ids:
                n=load(RUN/'preflight'/ph/(h+'.json'))['prompt_utf8_bytes']
                for f in (RUN/'attempts'/ph/h).glob('*.json'):
                    r=load(f);u=r.get('usage',{});totals['actual_prompt_bytes']+=n
                    totals['over_input_token_audit_threshold']+=u.get('input_tokens',0)>LIMIT['input_token_audit_threshold']
                    totals['over_output_token_audit_threshold']+=u.get('output_tokens',0)>LIMIT['output_token_audit_threshold']
            cost[ph][a]['audit']=dict(totals)
    sel=load(RUN/'selection.json')
    cost['shared_per_arm']={'source_bytes':load(RUN/'materials.json')['raw_source_bytes'],
                            'full_pool_bytes':sum(x['pool_bytes']for x in sel.values()),'selector_cpu_ns':sum(x['timing']['shared_selectors_cpu_ns']for x in sel.values())}
    save(RUN/'costs.json',cost)
    engine.register0(RUN/'predictions.lock.json',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',*engine.stage_files('score')])
    print('Prediction lock',sha(RUN/'predictions.lock.json'),'208 positions; missing',sum(r['state'] is None for r in rows),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','all','gen','score','verify']);opt=p.parse_args()
    init()
    if opt.stage in ('prepare','all'):design()
    if opt.stage in ('gen','all'):generate()
    if opt.stage in ('score','all'):score_inputs();score()
    if opt.stage=='verify':
        for name in ['design','generation','evaluation_inputs','predictions']:shared.verify(RUN/(name+'.lock.json'))
        print('Four formal coding locks verified.')
