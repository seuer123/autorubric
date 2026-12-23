"""Blind reserve structure and exact patch identity. No official report GET and no raw files."""
import argparse
import collections
import concurrent.futures
import hashlib
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1];V1=V2.parent/'scale_v1';CODING=V1/'coding';PILOT=V1.parents[1]/'research/coding_pilot'
sys.path.insert(0,str(PILOT))
from acquire_native import events
sys.path.insert(0,str(CODING))
from acquire import public_event
sys.path.insert(0,str(V2/'source_expansion'))
from project_json import Document
P=json.loads((HERE/'structural_protocol.json').read_text())

def sha(b):return hashlib.sha256(b).hexdigest()
def obj_sha(x):return sha((json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode())
def read(p):return json.loads(p.read_text())
def store(name,obj):(HERE/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def code(exc):return {'error_type':type(exc).__name__,'http_status':getattr(exc,'code',None)}

class Budget:
    def __init__(self):
        self.used=0;self.requests=0;self.methods=collections.Counter();self.lock=threading.Lock()
    def fetch(self,url,method='GET'):
        # Restrict request types and sources; no implicit GET of a published result.
        if not url.startswith('https://swe-bench-submissions.s3.amazonaws.com/bash-only/'):raise ValueError('Unexpected URL')
        if url.endswith('/report.json') and method!='HEAD':raise ValueError('Official report body is sealed')
        for attempt in range(2):
            try:
                req=urllib.request.Request(url,method=method)
                with self.lock:self.requests+=1;self.methods[method]+=1
                with urllib.request.urlopen(req,timeout=45) as resp:
                    if method=='HEAD':return resp.status,b''
                    declared=int(resp.headers.get('Content-Length',0))
                    if declared>P['per_request_cap_bytes']:raise ValueError('File over permitted size')
                    chunks=[];length=0
                    while chunk:=resp.read(256*1024):
                        length+=len(chunk)
                        with self.lock:
                            self.used+=len(chunk)
                            if self.used>P['network_budget_bytes'] or length>P['per_request_cap_bytes']:raise ValueError('Byte limit exhausted')
                        chunks.append(chunk)
                    return resp.status,b''.join(chunks)
            except (urllib.error.URLError,TimeoutError) as e:
                if attempt or isinstance(e,urllib.error.HTTPError) and 400<=e.code<500:raise
                time.sleep(1)

def project(net,iid,role,n,entry):
    url=entry['native_source_url'];rid=('S' if role=='support' else 'Q')+str(n+1)
    result={'record':rid,'role':role,'source':url,'source_run':entry['source_run'],'indexed_model':entry['model'],'indexed_native_bytes':entry['native_bytes']}
    try:
        assert '/'+iid+'/'+iid+'.traj.json' in url
        _,raw=net.fetch(url)
        if len(raw)!=entry['native_bytes']:raise ValueError('Indexed byte mismatch')
        doc=Document(raw);root=doc.fields();info=doc.fields(root['info'][0])
        if 'submission' not in info:raise ValueError('Missing submission')
        a,b=root['messages'];msgs=json.loads(raw[a:b])
        # Projection code in the previous coding development run removes provider-only wrappers;
        # message values and submitted patches exist only transiently to compute digests.
        ev,omitted,unknown=events(msgs)
        if unknown:raise ValueError('Unrecognized visible event form')
        visible=[public_event(e,i) for i,e in enumerate(ev)]
        counts=collections.Counter(e['kind'] for e in visible)
        if not (counts['action'] and counts['tool']+counts['observation'] and counts['user']):raise ValueError('No usable action/observation/user sequence')
        submitted=doc.scalar(info['submission']) or ''
        if not isinstance(submitted,str):raise ValueError('Non-string submission')
        behavior=[{k:v for k,v in e.items() if k not in ('event_id','source_message')} for e in visible if e['kind'] not in ('user','system','exit')]
        result.update(structure='usable',native_sha256=sha(raw),visible_sha256=obj_sha({'events':visible,'submitted_patch':submitted}),
                      behavior_sha256=obj_sha(behavior),patch_sha256=sha(submitted.encode()),nonempty_patch=bool(submitted.strip()),
                      retained_event_count=len(visible),observable_action_count=counts['action'],observable_response_count=counts['tool']+counts['observation'],
                      ignored_provider_reasoning_blocks=omitted.get('typed_reasoning',0),unhandled_event_shapes=0)
    except (AssertionError,KeyError,OSError,ValueError,TypeError) as e:
        result.update(structure='failed',**code(e))
    return result

def ref(net,iid,row):
    u=row['source'].split('/trajs/',1)[0]+'/logs/'+iid+'/'
    result={'report_url':u+'report.json','patch_url':u+'patch.diff','report_body_read':False}
    try:result['report_head_http_status']=net.fetch(result['report_url'],'HEAD')[0]
    except (OSError,ValueError) as e:result.update(report_error=code(e))
    try:
        _,patch=net.fetch(result['patch_url']);h=sha(patch)
        result.update(published_patch_sha256=h,patch_bytes=len(patch),matches_query_patch_by_sha256=h==row['patch_sha256'])
    except (OSError,ValueError) as e:result.update(patch_error=code(e))
    return result

def main(parquet):
    import pyarrow.parquet as pq
    net=Budget()
    paths={'ladder':V2/'formal_planning/coding_candidate_ladder.json','formal_protocol':V2/'formal_planning/planning_protocol.json',
           'index':CODING/'candidate_index.json','prior_index_freeze':CODING/'slate_freeze.json','original_protocol':CODING/'protocol.json','local_protocol':HERE/'structural_protocol.json'}
    fixed=read(paths['prior_index_freeze'])
    assert sha(paths['index'].read_bytes())==fixed['candidate_index_sha256'] and sha(paths['original_protocol'].read_bytes())==fixed['protocol_sha256']
    coll=read(paths['index']); allowed=read(paths['original_protocol']);idx={r['task_id']:r for r in coll['ranked']}
    assert sha(parquet.read_bytes())==coll['source']['source_sha256']
    assert read(paths['formal_protocol'])['formal_roles']['coding']=={'support':4,'query':2,'select':2}
    # Decode no descriptions, test-related columns, hints or solutions.
    rows=pq.read_table(parquet,columns=['instance_id','repo','base_commit']).to_pylist();rev={r['instance_id']:r for r in rows}
    ladder=read(paths['ladder'])['rows'][:10]
    jobs=[];out={}
    for t in ladder:
        iid=t['id'];task=idx[iid];roles=task['roles']
        assert task['repo'] in allowed['repo_order'] and task['base_commit']==rev[iid]['base_commit'] and task['repo']==rev[iid]['repo']
        support,query=roles['support'],roles['query']
        assert all(x['model'] in allowed['role_order']['support'] for x in support)
        assert all(x['model'] in allowed['role_order']['query'] for x in query)
        out[iid]={'rank':t['rank'],'task_id':iid,'repository':task['repo'],'topic_proxy':t['family'],'source_revision_base_commit':task['base_commit'],
                  'prior_neutral_scope_metadata_filter':True,'individual_formal_semantic_scope_review':'pending',
                  'indexed_support_run_count':len(support),'indexed_query_run_count':len(query),'records':[]}
        if len(support)<4 or len(query)<2:
            out[iid].update(technical_status='excluded',reason='insufficient_designated_sources_under_frozen_size_cap');continue
        jobs += [(iid,role,n,entry) for role,g in [('support',support[:4]),('query',query[:2])] for n,entry in enumerate(g)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as p:
        for job,res in zip(jobs,p.map(lambda x:project(net,*x),jobs)):out[job[0]]['records'].append(res)
    references=[]
    for iid,r in out.items():
        if r.get('technical_status')=='excluded':continue
        modeled=r['records']
        seen=set()
        def valid(x):
            if x.get('structure')!='usable':return False
            if x['behavior_sha256'] in seen:
                x['structural_duplicate']=True;return False
            seen.add(x['behavior_sha256']);return True
        sup=[x for x in modeled if x['role']=='support' and valid(x)]
        q=[x for x in modeled if x['role']=='query' and valid(x)]
        all_q=idx[iid]['roles']['query']
        if len(sup)==4 and len(q)<2 and len(all_q)>2:
            alternate=project(net,iid,'query',2,all_q[2]);r['records'].append(alternate)
            if valid(alternate):q.append(alternate)
        r.update(usable_support_ids=[x['record'] for x in sup],usable_query_ids=[x['record'] for x in q],structural_role_independence=len(sup)==4 and len(q)==2)
        for x in q:
            x['same_patch_as_support']=[s['record'] for s in sup if s['patch_sha256']==x['patch_sha256']]
            references.append((iid,x))
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as p:
        for (iid,x),res in zip(references,p.map(lambda pair:ref(net,*pair),references)):
            x['sealed_upstream']=res
    status_rows=[]
    for iid,r in out.items():
        if 'technical_status' not in r:
            q=[x for x in r['records'] if x.get('record') in r['usable_query_ids']]
            ok=r['structural_role_independence'] and all(x.get('sealed_upstream',{}).get('report_head_http_status')==200 and x['sealed_upstream'].get('matches_query_patch_by_sha256') is True for x in q)
            r.update(technical_status='structural_pass' if ok else 'excluded',reason='independent_4S_2Q_plus_sealed_report_and_exact_patch' if ok else 'incomplete_structure_or_exact_patch_reference')
        r['full_formal_admission']='pending' if r['technical_status']=='structural_pass' else 'excluded'
        r['unverified']=['independent individual non-security scope and near-duplicate semantic review',
                         'upstream test-to-obligation coverage and runtime environment fidelity; report remained sealed',
                         'frozen final reference procedure and independent admission signoff for this task']
        reason='pending_review' if r['technical_status']=='structural_pass' else ('insufficient_independent_traces' if not r.get('structural_role_independence') else 'unusable_reference')
        status_rows.append({'domain':'coding','id':iid,'structural_status':'pending' if r['technical_status']=='structural_pass' else 'exclude',
                            'reason_code':reason,'audit_sha256':obj_sha(r)})
    details=list(out.values());total_ok=sum(r['technical_status']=='structural_pass' for r in details)
    store('case_audit.json',{'hash_format':'SHA-256 of canonical per-case JSON (sort_keys, UTF-8, compact, newline)','rows':details})
    store('admission_evidence.json',{'rows':status_rows})
    results={'planned':len(details),'structural_pass':total_ok,'structural_excluded':len(details)-total_ok,'full_formal_admission':0,
             'reviewed_roles':dict(collections.Counter(x['role'] for r in details for x in r['records'])),
             'upstream_report_HEAD_200':sum(x.get('sealed_upstream',{}).get('report_head_http_status')==200 for _,x in references),
             'exact_upstream_patch':sum(x.get('sealed_upstream',{}).get('matches_query_patch_by_sha256') is True for _,x in references),
             'formal_report_bodies_read':0,'retained_raw_log_or_patch_files':0,'model_calls':0,'model_API_cost_USD':0,'bytes_read':net.used,
             'request_methods':dict(net.methods),'pinned_official_source':coll['source'],'dataset_columns_read':['instance_id','repo','base_commit'],
             'input_sha256':{k:sha(p.read_bytes()) for k,p in paths.items()},'code_sha256':{p.name:sha(p.read_bytes()) for p in [Path(__file__),CODING/'acquire.py',PILOT/'acquire_native.py',V2/'source_expansion/project_json.py']},
             'formal_status_rule':'Status-only admission uses pending for otherwise structurally complete cases until independent scope/reference review; no pass flags are invented.'}
    store('summary.json',results);print(total_ok,len(details),net.used,results['upstream_report_HEAD_200'],results['exact_upstream_patch'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pinned_parquet',type=Path);main(p.parse_args().pinned_parquet)
