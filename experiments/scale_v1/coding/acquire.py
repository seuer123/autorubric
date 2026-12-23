"""Acquire allowlisted development materials, treating all public logs as inert JSON."""
import argparse
import collections
import concurrent.futures
import datetime as dt
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE=Path(__file__).resolve().parent
PILOT=HERE.parents[2]/'research/coding_pilot'
sys.path.insert(0,str(PILOT))
from acquire_native import events

def load(p):
    return json.loads(p.read_text())

def store(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')

def digest(b):
    return hashlib.sha256(b).hexdigest()

def fetch(url, method='GET'):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,method=method),timeout=30) as resp:
                return (resp.status, None if method=='HEAD' else resp.read())
        except urllib.error.HTTPError as e:
            if e.code<500 or i==2:
                raise
        except OSError:
            if i==2:
                raise
        time.sleep(i+1)

def public_event(row,i):
    keep=dict(event_id=f'E{i:03d}',kind=row['kind'],source_message=row['source_message'])
    for k in ['text','output','name','arguments']:
        if k in row:
            keep[k]=row[k]
    if 'tool_call' in row:
        keep['tool_call']={k:row['tool_call'][k] for k in ['type','function'] if k in row['tool_call']}
    return keep

def descriptors(ev,patch):
    cmd=[str(e.get('arguments',e.get('tool_call',''))) for e in ev if e['kind']=='action']
    outputs=[str(e.get('text',e.get('output',''))) for e in ev if e['kind'] in ['tool','observation']]
    paths=sorted(set(re.findall(r'^diff --git a/\S+ b/(\S+)',patch,re.M)))
    return {'action_count':len(cmd),'observation_count':len(outputs),'assistant_messages':sum(e['kind']=='assistant' for e in ev),
            'test_command_events':sum(bool(re.search(r'\b(pytest|unittest|runtests|test_[a-z_]\w*)\b',x)) for x in cmd),
            'error_text_events':sum(bool(re.search(r'Traceback \(most recent call last\)|\b(?:AssertionError|ImportError|ValueError|FAILED)\b',x)) for x in outputs),
            'submitted_patch_files':paths,'submitted_patch_nonempty':bool(patch.strip())}

def acquire(job):
    task,role,num,row=job
    key=('S' if role=='support' else 'Q')+str(num+1)
    path=HERE/'tasks'/task/role/(key+'.json')
    out={'id':key,'role':role,'source_model_label':row['model'],'source_run':row['source_run'],
         'native_source_url':row['native_source_url'],'index_bytes':row['native_bytes']}
    try:
        _,raw=fetch(row['native_source_url'])
        if len(raw)!=row['native_bytes']:raise ValueError('catalog byte mismatch')
        src=json.loads(raw)
        evs,omissions,unknown=events(src['messages'])
        if unknown or 'submission' not in src['info']:raise ValueError('unsupported event shape or missing submission field')
        ev=[public_event(e,i) for i,e in enumerate(evs)];patch=src['info']['submission'] or ''
        if not isinstance(patch,str):raise ValueError('non-text submission')
        info=descriptors(ev,patch)
        if not info['action_count'] or not info['observation_count'] or not any(e['kind']=='user' for e in ev):
            raise ValueError('no observable action/response or missing task; retained as acquisition attrition')
        behavior=[{k:v for k,v in e.items() if k not in ['source_message','event_id']} for e in ev if e['kind'] not in ['system','user','exit']]
        out.update(native_sha256=digest(raw),behavior_sha256=digest(json.dumps(behavior,sort_keys=True,ensure_ascii=False).encode()),
                   projection_omissions=omissions,descriptors=info,patch_sha256=digest(patch.encode()))
        store(path,{'source_label':row['model'],'instance_id':task,'events':ev,'submitted_patch':patch})
        out.update(path=str(path.relative_to(HERE)),material_sha256=digest(path.read_bytes()),material_bytes=path.stat().st_size,status='usable')
    except (OSError,ValueError,KeyError) as exc:
        out.update(status='unavailable',reason=str(exc)[:400])
    return out

def check_reference(q):
    task=Path(q['path']).parts[1]
    ref_url=q['native_source_url'].split('/trajs/')[0]+'/logs/'+task+'/'
    availability={}
    for name in ['report.json','patch.diff']:
        try:
            availability[name]=dict(url=ref_url+name,http_status=fetch(ref_url+name,'HEAD')[0])
        except OSError as e:
            availability[name]=dict(url=ref_url+name,error=str(e))
    matched=None
    if availability['patch.diff'].get('http_status')==200:
        try:
            _,patch=fetch(ref_url+'patch.diff')
            matched=digest(patch)==q['patch_sha256']
            availability['patch.diff']['sha256']=digest(patch)
        except OSError as e:
            availability['patch.diff']['body_error']=str(e)
    return dict(report_reference_available=bool(matched and availability['report.json'].get('http_status')==200),
                exact_bytes_via_sha256=matched,official_labels_read=False,artifacts=availability)

def main(parquet):
    import pyarrow.parquet as pq
    freeze=load(HERE/'slate_freeze.json');index=load(HERE/'candidate_index.json')
    assert digest((HERE/'candidate_index.json').read_bytes())==freeze['candidate_index_sha256']
    assert digest(parquet.read_bytes())==index['source']['source_sha256']
    issues={r['instance_id']:r for r in pq.read_table(parquet,columns=index['columns_decoded']).to_pylist()}
    slate=set(freeze['reviewed_task_ids'])
    ranking=[r for r in index['ranked'] if r['task_id'] in slate]
    tasks=[];attempts=[];processed=set()
    while len(tasks)<10 and ranking:
        batch=ranking[:10-len(tasks)];ranking=ranking[len(batch):]
        jobs=[(t['task_id'],role,n,r) for t in batch for role,rows in t['roles'].items()
              for n,r in enumerate(rows if role=='support' else rows[:2])]
        by=collections.defaultdict(lambda:collections.defaultdict(list))
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            for job,r in zip(jobs,ex.map(acquire,jobs)):
                by[job[0]][job[1]].append(r)
        for t in batch:
            iid=t['task_id'];processed.add(iid);folder=HERE/'tasks'/iid;data=by[iid]
            seen=set()
            def usable(xs):
                keep=[]
                for x in xs:
                    if x['status']!='usable':continue
                    if x['behavior_sha256'] in seen:
                        x.update(status='duplicate-visible-behavior');continue
                    seen.add(x['behavior_sha256']);keep.append(x)
                return keep
            support=usable(data['support']);query=usable(data['query'])
            if len(query)<2 and len(t['roles']['query'])>2:
                backup=acquire((iid,'query',2,t['roles']['query'][2]));data['query'].append(backup);query+=usable([backup])
            accepted=len(support)>=3 and bool(query)
            attempts.append({'task_id':iid,'accepted':accepted,'trajectories':[dict((k,v) for k,v in x.items() if k not in ['descriptors']) for xs in data.values() for x in xs]})
            if not accepted:continue
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
                for q,availability in zip(query,ex.map(check_reference,query)):
                    q['upstream']=availability
            issue=issues[iid];assert digest(issue['problem_statement'].encode())==t['issue_sha256']
            store(folder/'issue.json',issue)
            store(folder/'pool.json',{'task_id':iid,'select_k':2,'candidate_unit':'complete observable trajectory',
                'material_path_root':'coding domain root','candidates':support,'feature_note':'Regular expression counts describe visible checks and error strings. Neither measures correctness or external outcomes.'})
            store(folder/'query_manifest.json',{'task_id':iid,'access':'hold separate from selection, frozen generation required before scoring','queries':query})
            tasks.append({'task_id':iid,'repo':t['repo'],'title':t['title'],'issue_path':str((folder/'issue.json').relative_to(HERE)),
                          'pool_path':str((folder/'pool.json').relative_to(HERE)),'query_manifest_path':str((folder/'query_manifest.json').relative_to(HERE)),
                          'select_k':2,'pool_count':len(support),'query_count':len(query),'exact_patch_reference_count':sum(q['upstream']['report_reference_available'] for q in query)})
            print(iid,len(support),len(query),tasks[-1]['exact_patch_reference_count'],flush=True)
        store(HERE/'development.json',{'tasks':tasks,'source_budget':'fixed 2 per method; identical material pool for each task','source_snapshot':'slate_freeze.json'})
        store(HERE/'acquisition_audit.json',attempts)
    reserve=[{'task_id':r['task_id'],'repo':r['repo'],'title':r['title'],'issue_sha256':r['issue_sha256'],
              'pool_sources':[x['native_source_url'] for x in r['roles']['support']],'query_sources':[x['native_source_url'] for x in r['roles']['query']],
              'acquisition_level':'index_only; no trajectory body, submitted patch or label read in this scale run'}
             for r in index['ranked'] if r['task_id'] not in processed]
    store(HERE/'reserve_index.json',{'tasks':reserve,'nature':'Prospective task IDs with verified catalog locators; structural availability and exact-patch outcome not yet established. Independent grouped split requires final near-duplicate/manual review.'})
    print('Final counts',len(tasks),len(reserve),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parquet',type=Path);main(p.parse_args().parquet)
