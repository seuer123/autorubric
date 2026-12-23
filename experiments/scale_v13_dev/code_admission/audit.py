"""Compare only inert SWE-bench archives and upstream official test receipts, without emitting test outcomes."""
import collections
import concurrent.futures
import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from urllib.error import HTTPError

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
sys.path.insert(0,str(EXP/'scale_v2_dev/admission/coding'))
import audit as historical
import pyarrow.parquet as pq

QUEUE=HERE/'queue.lock.json'
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/coding-scale-blind-source.parquet')
def sha(data):return hashlib.sha256(data).hexdigest()
def put(dst,data):dst.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
def get(url,cap):
    parts=urlsplit(url);assert parts.scheme=='https' and parts.netloc=='swe-bench-submissions.s3.amazonaws.com' and parts.path.startswith('/bash-only/') and not parts.query
    for i in range(3):
        try:
            with urlopen(Request(url,headers={'User-Agent':'ordinary-maintenance-archive-audit'}),timeout=40) as resp:
                assert resp.status==200 and resp.geturl()==url
                buf=resp.read(cap+1);assert len(buf)<=cap
                return buf
        except OSError as exc:
            if i==2 or isinstance(exc,HTTPError) and 400<=exc.code<500:raise
            time.sleep(i+1)
class Native:
    def __init__(self,entry):self.entry=entry
    def fetch(self,url):
        assert url==self.entry['native_source_url']
        return 200,get(url,self.entry['native_bytes'])
def reference(t,rec,required):
    u=rec['source'].split('/trajs/',1)[0]+'/logs/'+t+'/'
    pu=u+'patch.diff';ru=u+'report.json'
    d={'patch_url':pu,'report_url':ru}
    try:
        patch=get(pu,2_000_000);d['official_patch_sha256']=sha(patch)
        d['byte_identical_patch']=d['official_patch_sha256']==rec.get('patch_sha256')
        b=get(ru,2_000_000);d['official_report_sha256']=sha(b);d['report_bytes']=len(b)
        j=json.loads(b);j=j.get(t,j)
        d['has_official_boolean']=type(j.get('resolved')) is bool
        checks={}
        for k in ['FAIL_TO_PASS','PASS_TO_PASS']:
            groups=j.get('tests_status',{}).get(k,{})
            assert set(groups)=={'success','failure'}
            a=groups['success'];z=groups['failure'];assert isinstance(a,list) and isinstance(z,list)
            alltests=a+z
            checks[k]={'receipt_test_ids':len(alltests),'required_test_ids':len(required[k]),'same_multiset':collections.Counter(alltests)==collections.Counter(required[k]),'no_test_in_both_receipt_groups':not set(a)&set(z)}
        d['test_id_coverage']=checks;d['exact_receipt']=bool(d['byte_identical_patch'] and d['has_official_boolean'] and all(v['same_multiset'] and v['no_test_in_both_receipt_groups'] for v in checks.values()))
    except (OSError,KeyError,ValueError,AssertionError,TypeError) as exc:
        d['error']=type(exc).__name__;d['exact_receipt']=False
    return d
def main():
    q=json.loads(QUEUE.read_bytes());assert sha(QUEUE.read_bytes())=='417d114434b067277952bfd9f0cc4706d54c9ef4a5f493876b2d83351c376105'
    assert sha(CACHE.read_bytes())==q['original_fixed_dataset']['source_sha256']
    ids=[x['id'] for x in q['selected']]
    cols=['instance_id','repo','base_commit','environment_setup_commit','problem_statement','FAIL_TO_PASS','PASS_TO_PASS']
    official={r['instance_id']:r for r in pq.read_table(CACHE,filters=[('instance_id','in',ids)],columns=cols).to_pylist()}
    results=[]
    for task in q['selected']:
        t=task['id'];r=official[t]
        assert r['repo']==task['repo'] and r['base_commit']==task['base_commit'] and sha(r['problem_statement'].encode())==task['source_issue_sha256']
        required={k:json.loads(r[k]) for k in ['FAIL_TO_PASS','PASS_TO_PASS']}
        roles=task['roles'];runs=[c['source_run'] for items in roles.values() for c in items]
        assert len(runs)==len(set(runs))==6 and not {m['model'] for m in roles['support']} & {m['model'] for m in roles['query']}
        for role,items in roles.items():
            for v in items:
                expected=f"https://swe-bench-submissions.s3.amazonaws.com/bash-only/{v['source_run']}/trajs/{t}/{t}.traj.json"
                assert expected==v['native_source_url'] and v['instance_id']==t
        jobs=[(role,n,z) for role,records in roles.items() for n,z in enumerate(records)]
        def process(job):
            role,n,z=job
            rec=historical.project(Native(z),t,role,n,z)
            if role=='query':
                rec['official_binding']=reference(t,rec,required)
            return rec
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:records=list(ex.map(process,jobs))
        hashes=[v.get('behavior_sha256') for v in records];s=[x for x in records if x['role']=='support'];qs=[x for x in records if x['role']=='query']
        exact=all(x['official_binding']['exact_receipt'] for x in qs)
        for x in qs:x['same_submitted_patch_as_support']=[y['record'] for y in s if x.get('patch_sha256') and x.get('patch_sha256')==y.get('patch_sha256')]
        independent=None not in hashes and len(set(hashes))==6
        results.append({'id':t,'rank':task['rank'],'family':task['family'],'title':task['title'],'source_issue_sha256':task['source_issue_sha256'],'base_commit':r['base_commit'],'fixture_environment_setup_commit':r['environment_setup_commit'],'test_set_sha256':{k:sha(json.dumps(sorted(v),ensure_ascii=False,separators=(',',':')).encode()) for k,v in required.items()},'distinct_behavior_4S2Q':independent,'both_exact_references':exact,'structural_accept':independent and exact,'records':records})
        print(t,independent,exact,[(e['record'],e.get('error_type')) for e in records if e.get('structure')!='usable'],flush=True)
    put(HERE/'evidence.json',{'queue_sha256':sha(QUEUE.read_bytes()),'results':results,'official_report_values_disclosed':False,'reference_check':'Exact patch bytes and run path plus official Boolean presence and exact sets of required upstream test IDs across result groups. No outcome-based selection or scoring.','models_called':0,'historical_code_or_tests_executed':0})
if __name__=='__main__':main()
