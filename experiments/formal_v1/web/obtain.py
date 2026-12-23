"""Allowlisted reads of the pinned public archive. No interaction with a task's website."""
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from urllib.parse import urlsplit
import urllib.request
HERE=Path(__file__).resolve().parent
EXP=HERE.parent.parent
V1=EXP/'scale_v1'; A=EXP/'scale_v2_dev/admission/web'
sys.path.insert(0,str(A));import structural_check as sc
sys.path.insert(0,str(V1));from study_io import load,save,sha,packed,key
ORG=EXP/'revalidation_20261117/new_task_audit'
CSV=ORG/'restricted_reference/arb_annotations.csv'
CSVHASH='155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367'
ROLES=('S1','S2','S3','Q1')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def seal(name,files):
    save(HERE/name,{'files':{str(p.relative_to(EXP)):sha(p) for p in sorted(set(files))}})
def verify(name):
    for f,h in load(HERE/name)['files'].items():need(sha(EXP/f)==h,'changed '+f)
def prepare():
    old=load(A/'status.json')['tasks'];ladder=load(EXP/'scale_v2_dev/formal_planning/web_candidate_ladder.json')['rows'][:10]
    need(len(old)==10 and [r['id'] for r in old]==[r['id'] for r in ladder] and len({r['template_id'] for r in old})==10,'registered ladder')
    dev=load(V1/'web/development.json')['tasks'];prev=set(load(V1/'web/protocol.json')['historical_ids'])|set(dev)|{'webarena.370','webarena.578'}
    need(not prev.intersection(r['id'] for r in old),'history collision')
    bindings=[]
    for t in old:
        for role in ROLES:
            r=t['runs'][role];c=t['checks'][role];need(r['indexed_count']==1 and r['model']==sc.modelroles(t['rank'])[role],'role/key mapping')
            bindings.append(dict(task=t['id'],template=t['template_id'],rank=t['rank'],role=role,model=r['model'],path=r['path'],exp_name=r['path'].split('/')[3],bytes=c['received_bytes'],raw_sha256=c['raw_sha256']))
    need(sum(r['bytes'] for r in bindings)==441530981,'raw acquisition bytes')
    save(HERE/'reference_keys.json',{'dataset_revision':sc.REV,'official_source_sha256':CSVHASH,'records':bindings,'historical_strict':[t['id'] for t in old if t['status']=='structurally_verified']})
    seal('source_plan.lock.json',[HERE/'reference_keys.json',HERE/'protocol.json',HERE/'obtain.py',HERE.parent/'protocol.json',A/'status.json',EXP/'scale_v2_dev/formal_planning/web_candidate_ladder.json',V1/'web/development.json',V1/'web/protocol.json',A/'structural_check.py',EXP/'scale_v4/web_projection/run.py',EXP/'scale_v4/web_projection/direction/direction.py',EXP/'scale_v4/protocol.json',V1/'run_study.py',V1/'select_pairs.py'])
meter_lock=Lock()
def metered_fetch(r):
    dest=HERE/'visible'/r['task']/(r['role']+'.json')
    log=HERE/'source_receipts'/(r['task']+'_'+r['role']+'.json')
    if dest.exists() and log.exists():
        need(sha(dest)==load(log)['visible_sha256'],'cached projection mismatch');return
    folder=HERE/'transfer_attempts'
    with meter_lock:
        records=[load(f) for f in folder.glob('*.json')]
        need(sum(o['charged_bytes'] for o in records)+r['bytes']<=600*1024**2,'acquisition cap')
        n=1+sum(o['task']==r['task'] and o['role']==r['role'] for o in records)
        meter=folder/(r['task']+'_'+r['role']+'_'+str(n)+'.json')
        base=dict(task=r['task'],role=r['role'])
        save(meter,dict(**base,status='reserved',charged_bytes=r['bytes']))
    received=[0]
    try:
        fetch(r,received)
    except Exception as exc:
        with meter_lock:save(meter,dict(**base,status='failed',charged_bytes=received[0],error=type(exc).__name__),immutable=False)
        raise
    with meter_lock:save(meter,dict(**base,status='complete',charged_bytes=received[0]),immutable=False)
def fetch(r,received):
    dest=HERE/'visible'/r['task']/(r['role']+'.json');log=HERE/'source_receipts'/(r['task']+'_'+r['role']+'.json')
    if dest.exists() and log.exists():
        need(sha(dest)==load(log)['visible_sha256'],'cached projection mismatch');return
    transport=os.environ.get('WEB_ARCHIVE_PROXY','')
    op=urllib.request.build_opener(urllib.request.ProxyHandler({'https':transport,'http':transport}) if transport else urllib.request.ProxyHandler())
    u='https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+sc.REV+'/'+r['path']
    temp=HERE/'_acquisition';temp.mkdir(exist_ok=True);rec=[]
    with tempfile.TemporaryFile(dir=temp) as tmp:
        with op.open(urllib.request.Request(u,headers={'Accept-Encoding':'identity','User-Agent':'WebArena offline research archive verification'}),timeout=90) as resp:
            need(resp.status==200,'http response')
            while tmp.tell()<r['bytes']:
                b=resp.read(min(1024*1024,r['bytes']-tmp.tell()))
                if not b:break
                tmp.write(b);received[0]+=len(b)
        size=tmp.tell()
        need(size==r['bytes'],'incomplete byte count')
        tmp.seek(0);hh=hashlib.file_digest(tmp,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(tmp.read()).hexdigest()
        need(hh==r['raw_sha256'],'source hash');tmp.seek(0)
        doc=json.load(tmp)
        need(doc['agent']==r['model'],'model id')
        steps=[{k:s.get(k) for k in ['num','action','url','axtree','open_pages_urls','last_action_error']} for s in doc['steps']]
        need([s['num'] for s in steps]==list(range(len(steps))) and steps[-1]['action'] is None,'steps')
        data=dict(goal=doc['goal'],seed=doc['seed'],steps=steps);del doc
        save(dest,data);save(log,{**r,'visible_sha256':sha(dest),'acquired_bytes':size})
def main():
    prepare();verify('source_plan.lock.json');rows=load(HERE/'reference_keys.json')['records']
    # Egress is bounded by the fixed per-file sizes; if a failed response transfer
    # is retried, account for the transferred bytes before allowing any new fetch.
    with ThreadPoolExecutor(max_workers=4) as ex:
        for r,_ in zip(rows,ex.map(metered_fetch,rows)): print(r['task'],r['role'],flush=True)
if __name__=='__main__':main()
