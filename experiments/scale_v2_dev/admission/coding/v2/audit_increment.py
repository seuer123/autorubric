"""Extend the frozen formal coding structural check without opening official report bodies."""
import argparse
import collections
import concurrent.futures
import hashlib
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import audit as original

V2=original.V2
V1=original.V1
LIMIT=100*1024*1024


def read(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def put(name,data):
    (HERE/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')


class Bounded:
    def __init__(self):
        self.bytes=0
        self.count=collections.Counter()
        self.allowed={}
        self.lock=threading.Lock()

    def head(self,url):
        if not url.startswith('https://swe-bench-submissions.s3.amazonaws.com/bash-only/'):
            raise ValueError('Unexpected official object location')
        with self.lock:
            self.count['HEAD']+=1
        with urllib.request.urlopen(urllib.request.Request(url,method='HEAD'),timeout=30) as resp:
            return resp.status,int(resp.headers['Content-Length']) if 'Content-Length' in resp.headers else None

    def fetch(self,url,method='GET'):
        if method=='HEAD':
            status,_=self.head(url)
            return status,b''
        # Default deny. No report.json URL is registered as an allowed body.
        if url not in self.allowed or not (url.endswith('.traj.json') or url.endswith('/patch.diff')):
            raise ValueError('Body not provisioned')
        size=self.allowed[url]
        with self.lock:self.count['GET']+=1
        with urllib.request.urlopen(url,timeout=40) as resp:
            length=resp.headers.get('Content-Length')
            if length is None or int(length)!=size:raise ValueError('Size no longer matches budget reservation')
            data=bytearray()
            while len(data)<size:
                chunk=resp.read(min(256*1024,size-len(data)))
                if not chunk:break
                with self.lock:
                    self.bytes+=len(chunk)
                    if self.bytes>LIMIT:raise ValueError('Exhausted transfer budget')
                data.extend(chunk)
            if len(data)!=size:raise ValueError('Incomplete object transfer')
            return resp.status,bytes(data)

    def provision(self,task,roles):
        allowed={r['native_source_url']:r['native_bytes'] for r in roles['support'][:4]+roles['query'][:3]}
        unknown=[]
        urls=[r['native_source_url'].split('/trajs/',1)[0]+'/logs/'+task+'/patch.diff' for r in roles['query'][:3]]
        def size(url):
            try:
                status,n=self.head(url)
                if status==200 and n is not None:return url,n
            except (ValueError,OSError):
                pass
            return url,None
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
            for url,n in ex.map(size,urls):
                if n is None:unknown.append(url)
                else:allowed[url]=n
        total=sum(allowed.values())
        self.allowed=allowed if self.bytes+total<=LIMIT else {}
        return total,unknown


def handle(net,t,idx,source,prior):
    iid=t['id']
    row=idx[iid];roles=row['roles']
    assert row['repo'] in prior['repo_order'] and row['repo']==source[iid]['repo'] and row['base_commit']==source[iid]['base_commit']
    assert all(r['model'] in prior['role_order'][role] for role,entries in roles.items() for r in entries)
    result=dict(rank=t['rank'],task_id=iid,repository=row['repo'],topic_proxy=t['family'],source_revision_base_commit=row['base_commit'],
                prior_neutral_scope_metadata_filter=True,indexed_support_run_count=len(roles['support']),indexed_query_run_count=len(roles['query']),
                records=[],unverified=['independent case-level ordinary function scope and near-duplicate semantic examination',
                                      'upstream hidden-test coverage/semantics; no report body read','independent evidence on runtime base environment and formal reference plan'])
    if len(roles['support'])<4 or len(roles['query'])<2:
        result.update(technical_status='excluded',reason='insufficient_designated_sources_under_frozen_size_cap',full_formal_admission='excluded')
        return result
    projected,unknown=net.provision(iid,roles)
    result['whole_task_provision_bytes']=projected
    result['patch_size_preflight_unverified_count']=len(unknown)
    if not net.allowed:
        result.update(technical_status='budget_stop',reason='next_complete_task_exceeds_remaining_budget',full_formal_admission='pending')
        return result
    startbytes=net.bytes
    jobs=[(iid,kind,n,r) for kind,entries in [('support',roles['support'][:4]),('query',roles['query'][:2])] for n,r in enumerate(entries)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        result['records']=list(ex.map(lambda job:original.project(net,*job),jobs))
    seen=set();rs={'support':[],'query':[]}
    def count(x):
        if x.get('structure')!='usable': return
        if x['behavior_sha256'] in seen:
            x['structural_duplicate']=True
            return
        seen.add(x['behavior_sha256']);rs[x['role']].append(x)
    for x in result['records']:count(x)
    if len(rs['support'])==4 and len(rs['query'])<2 and len(roles['query'])>2:
        x=original.project(net,iid,'query',2,roles['query'][2]);result['records'].append(x);count(x)
    sup,qs=rs['support'],rs['query']
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        for x,refs in zip(qs,ex.map(lambda x:original.ref(net,iid,x),qs)):
            x['sealed_upstream']=refs
            x['same_patch_as_support']=[s['record'] for s in sup if x['patch_sha256']==s['patch_sha256']]
    complete=len(sup)==4 and len(qs)==2
    matched=complete and all(x['sealed_upstream'].get('report_head_http_status')==200 and x['sealed_upstream'].get('matches_query_patch_by_sha256') is True for x in qs)
    result.update(usable_support_ids=[x['record'] for x in sup],usable_query_ids=[x['record'] for x in qs],
                  structural_role_independence=complete,transfer_bytes=net.bytes-startbytes,
                  technical_status='structural_pass' if matched else 'pending_evidence',
                  reason='independent_4S_2Q_plus_sealed_report_and_exact_patch' if matched else 'role_distinctness_or_upstream_linkage_not_confirmed',
                  full_formal_admission='pending')
    assert result['transfer_bytes']<=projected
    return result


def counts(cases):
    outcome=collections.Counter(r['technical_status'] for r in cases)
    trajectories=[x for r in cases for x in r['records']]
    checked=[x for x in trajectories if x.get('structure')=='usable']
    queries=[x for x in trajectories if 'sealed_upstream' in x]
    return {'planned':len(cases),'technical_status':dict(outcome),'full_admission_passed':0,
            'structural_pass':outcome['structural_pass'],'known_role_exclusions':outcome['excluded'],
            'pending_after_role_or_reference_check':outcome['pending_evidence'],'budget_stopped_or_deferred':outcome['budget_stop']+outcome['not_started'],
            'unique_native_runs_observed':len({x['native_sha256'] for x in checked}),'usable_projected_support':sum(x['role']=='support' for x in checked),
            'usable_projected_query':sum(x['role']=='query' for x in checked),'queried_upstream_report_locators':len(queries),
            'upstream_report_HEAD_200':sum(x['sealed_upstream'].get('report_head_http_status')==200 for x in queries),
            'exact_published_patch_matches':sum(x['sealed_upstream'].get('matches_query_patch_by_sha256') is True for x in queries),
            'query_patch_repeated_in_own_support':sum(bool(x.get('same_patch_as_support')) for x in queries)}


def main(parquet):
    import pyarrow.parquet as pq
    index_path=original.CODING/'candidate_index.json';index=read(index_path)
    assert sha(index_path)==read(original.CODING/'slate_freeze.json')['candidate_index_sha256']
    assert sha(parquet)==index['source']['source_sha256']
    source_rows=pq.read_table(parquet,columns=['instance_id','repo','base_commit']).to_pylist()
    source={r['instance_id']:r for r in source_rows}
    idx={r['task_id']:r for r in index['ranked']}
    config=read(original.CODING/'protocol.json');role=read(V2/'formal_planning/planning_protocol.json')['formal_roles']['coding']
    assert role=={'support':4,'query':2,'select':2}
    ladder_path=V2/'formal_planning/coding_candidate_ladder.json';ladder=read(ladder_path)['rows'][:30]
    first=read(HERE.parent/'case_audit.json')['rows']
    assert [r['task_id'] for r in first]==[t['id'] for t in ladder[:10]]
    net=Bounded();new=[];stopped=False
    for t in ladder[10:]:
        if stopped:
            new.append(dict(task_id=t['id'],rank=t['rank'],technical_status='not_started',full_formal_admission='pending',records=[]))
            continue
        result=handle(net,t,idx,source,config)
        new.append(result);stopped=result['technical_status']=='budget_stop'
        print(t['rank'],result['technical_status'],net.bytes,flush=True)
    assert len(new)==20 and net.bytes<=LIMIT
    put('incremental_case_audit.json',{'rank_start':11,'rank_end':30,'rows':new})
    rows=[]
    for r in new:
        excluded=r['technical_status']=='excluded'
        rows.append({'domain':'coding','id':r['task_id'],'structural_status':'exclude' if excluded else 'pending',
                     'reason_code':'insufficient_independent_traces' if excluded else 'pending_review','audit_sha256':original.obj_sha(r)})
    put('incremental_admission_evidence.json',{'rows':rows})
    prior_evidence=read(HERE.parent/'admission_evidence.json')['rows']
    put('cumulative_admission_evidence.json',{'rows':prior_evidence+rows})
    put('summary.json',{'ranks_11_30':counts(new),'ranks_1_30_reusing_previous_10':counts(first+new),'additional_transfer_byte_limit':LIMIT,
        'additional_body_bytes':net.bytes,'additional_requests':dict(net.count),'retained_raw_files':0,'paid_model_API_calls':0,'official_report_bodies_read':0,
        'original_10_file_sha256':{n:sha(HERE.parent/n) for n in ['case_audit.json','admission_evidence.json','summary.json']},
        'input_and_script_sha256':{k:sha(p) for k,p in [('ladder',ladder_path),('frozen_index',index_path),('role_protocol',V2/'formal_planning/planning_protocol.json'),
                                                          ('extension',HERE/'extension_protocol.json'),('original_code',HERE.parent/'audit.py'),('extension_code',Path(__file__))]},
        'interpretation':'Technical evidence only. An unresolved source or missing review is not an observed negative hidden result. No reference labels or task bodies retained. The scope of this check is the frozen first thirty candidates only.'})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pinned_parquet',type=Path);main(p.parse_args().pinned_parquet)
