"""Advance freeze + read-only archival logistics, never operating a recorded site."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv, hashlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit, quote
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1];V1=EXP/'scale_v1';OLD=EXP/'formal_v1/web';A=EXP/'scale_v2_dev/admission/web';ORG=EXP/'revalidation_20261117/new_task_audit'
sys.path.insert(0,str(A));import structural_check as sc
sys.path.insert(0,str(V1));from study_io import load,save,sha,key,packed
ROLES=('S1','S2','S3','Q1');CSV=ORG/'restricted_reference/arb_annotations.csv';CSVHASH='155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367'
CAP=600*1024**2
def need(ok,msg):
    if not ok:raise ValueError(msg)
def seal(name,files):save(HERE/name,{'files':{str(p.relative_to(EXP)):sha(p)for p in sorted(set(files))}})
def verify(name):
    for p,h in load(HERE/name)['files'].items():need(sha(EXP/p)==h,'file hash differs '+p)
def freeze():
    ladder=EXP/'scale_v2_dev/formal_planning/web_candidate_ladder.json';templates=V1/'web/template_audit.json';history=load(OLD/'eligibility.json')['tasks']
    prev=set(load(templates)['seen_ids'])|{t['task']for t in history};used={t['template_id']for t in history};cands={r['id']:r for r in load(templates)['candidates']}
    indexp=ORG/'sources/arb_cleaned_paths.json';idx=load(indexp);assert idx['revision']==sc.REV and sha(indexp)==load(V1/'web/protocol.json')['cleaned_index_sha256']
    registry=ORG/'run_metadata_without_labels.json';refs=Counter()
    for item in load(registry):
        assert set(item)=={'benchmark','task_id','model_name','exp_name'}
        if item['benchmark']=='webarena':refs[item['task_id'],item['model_name'],item['exp_name']]+=1
    split=ORG/'sources/arb_splits.csv';assert sha(split)==load(V1/'web/protocol.json')['official_splits_sha256']
    with split.open()as f:tests={r['task_id']for r in csv.DictReader(f) if r['benchmark']=='webarena' and r['split']=='test'}
    tasks=[];bindings=[]
    for r in load(ladder)['rows']:
        t=r['id'];templ=r['template_id']
        if t in prev or templ in used or cands[t]['template_seen']:continue
        assert t in tests and cands[t]['template_id']==templ
        tasks.append(r);used.add(templ)
        for role,model in sc.modelroles(r['rank']).items():
            paths=[p for p in idx['paths'] if p.startswith('cleaned/webarena/'+model+'/') and p.endswith('/'+t+'.json')]
            path=paths[0] if len(paths)==1 else None
            exp=path.split('/')[3]if path else None
            bindings.append(dict(task=t,role=role,model=model,path=path,exp_name=exp,archive_key_count=len(paths),expert_key_rows=refs[t,model,exp],rank=r['rank'],template=templ))
        if len(tasks)==12:break
    assert len(tasks)==12 and len({t['template_id']for t in tasks})==12
    save(HERE/'reference_keys.json',{'dataset_revision':sc.REV,'official_source_sha256':CSVHASH,'records':bindings})
    save(HERE/'queue.json',{'tasks':tasks,'excluded_formal_templates':sorted(t['template_id']for t in history),'excluded_prior_ids':sorted(prev),'prior_goal_seen_count':len(load(templates)['seen_ids']),'scope_screen_before_content':'Official verified task tree; use only task_id, intent, template ID. Reject any sensitive goal before downloading any trajectory. Source tree listings and expert metadata contain no judgments.'})
    seal('source_plan.lock.json',[HERE/n for n in ('queue.json','reference_keys.json','protocol.json','analysis_plan.json','obtain.py')]+[ladder,templates,OLD/'eligibility.json',V1/'web/protocol.json',indexp,registry,split,A/'structural_check.py',OLD/'execute.py',OLD/'report.py',EXP/'scale_v4/web_projection/run.py',EXP/'scale_v4/web_projection/direction/direction.py',V1/'run_study.py',V1/'select_pairs.py'])
    print('source plan',sha(HERE/'source_plan.lock.json'),[(r['rank'],r['id'])for r in tasks],flush=True)
if __name__=='__main__':freeze()
