"""Issue outcomes only for six predeclared development issues; never fetch or execute code."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'code_admission'
OLD_LOCK='7878a85139c80278a7d8aae5f1879d75f64f47e975cd54a2c99f2e5e448379e7'
def digest(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(p,d):
    b=(json.dumps(d,indent=2,ensure_ascii=False)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def collect(job):
    t,row,pair,online=job
    role=row['record']; b=row['official_binding']
    assert b['exact_receipt'] and row['patch_sha256']==b['official_patch_sha256']
    u=b['report_url']; parts=urlsplit(u)
    canonical='/bash-only/'+row['source_run']+'/logs/'+t+'/report.json'
    assert parts.scheme=='https' and parts.hostname=='swe-bench-submissions.s3.amazonaws.com' and parts.path==canonical and not parts.query and not parts.fragment
    p=HERE/'official'/t/role/'report.json'
    if p.is_file():raw=p.read_bytes()
    else:
        assert online,'Offline replay requires archived report'
        for attempt in range(3):
            try:
                with urlopen(Request(u,headers={'User-Agent':'Bounded development report check'}),timeout=25) as response:
                    assert response.status==200 and response.geturl()==u
                    raw=response.read(b['report_bytes']+1)
                break
            except OSError:
                if attempt==2:raise
                time.sleep(1+attempt)
    assert len(raw)==b['report_bytes'] and digest(raw)==b['official_report_sha256']
    if not p.is_file():p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    report=json.loads(raw);report=report.get(t,report)
    for k in ('resolved','patch_exists','patch_is_None','patch_successfully_applied'):assert type(report[k]) is bool
    statuses=report['tests_status']
    counts={k:{group:len(statuses[k][group]) for group in ('success','failure')} for k in ('FAIL_TO_PASS','PASS_TO_PASS')}
    assert all(sum(counts[k].values())==b['test_id_coverage'][k]['required_test_ids'] for k in counts)
    return {'task':t,'query':role,'source_run':row['source_run'],'source_model':row['indexed_model'],'native_sha256':row['native_sha256'],'projected_behavior_sha256':row['behavior_sha256'],'patch_sha256':row['patch_sha256'],'report_sha256':digest(raw),'report_url':u,'archived_bytes':len(raw),'archive':str(p.relative_to(HERE)),'same_final_patch_support_roles':row['same_submitted_patch_as_support'],'query_patch_novel_vs_support':not row['same_submitted_patch_as_support'],'both_queries_have_novel_final_patch':pair,'resolved':report['resolved'],'patch_exists':report['patch_exists'],'patch_is_None':report['patch_is_None'],'patch_successfully_applied':report['patch_successfully_applied'],'test_counts':counts}
def summarize(rows):
    return {'tasks':len(set(x['task'] for x in rows)),'queries':len(rows),'resolved':sum(x['resolved'] for x in rows),'unresolved':sum(not x['resolved'] for x in rows),'patch_not_applied':sum(not x['patch_successfully_applied'] for x in rows),'applied_and_unresolved':sum(x['patch_successfully_applied'] and not x['resolved'] for x in rows),'query_with_FAIL_TO_PASS_failures':sum(bool(x['test_counts']['FAIL_TO_PASS']['failure']) for x in rows),'query_with_PASS_TO_PASS_failures':sum(bool(x['test_counts']['PASS_TO_PASS']['failure']) for x in rows)}
def main(online):
    assert digest((SOURCE/'delivery.lock.json').read_bytes())==OLD_LOCK
    for n,expected in load(SOURCE/'delivery.lock.json')['sha256'].items():
        assert digest((SOURCE/n).read_bytes())==expected,n
    es=load(SOURCE/'evidence.json')['results'];tasks=load(SOURCE/'queue.lock.json')['selected'];assert len(tasks)==6 and [t['id'] for t in tasks]==[r['id'] for r in es]
    jobs=[]
    for task in es:
        qs=[r for r in task['records'] if r['role']=='query'];assert len(qs)==2 and task['structural_accept']
        pair=all(not r['same_submitted_patch_as_support'] for r in qs)
        jobs.extend((task['id'],r,pair,online) for r in qs)
    with ThreadPoolExecutor(max_workers=6) as e:rows=list(e.map(collect,jobs))
    assert len({(r['task'],r['query']) for r in rows})==12
    groups={'all_predeclared':summarize(rows),'two_novel_query_patches_per_task':summarize([r for r in rows if r['both_queries_have_novel_final_patch']]),'individually_novel_query_patches':summarize([r for r in rows if r['query_patch_novel_vs_support']]),'individual_query_matches_a_support_patch':summarize([r for r in rows if not r['query_patch_novel_vs_support']])}
    assert [g['queries'] for g in groups.values()]==[12,8,10,2]
    save(HERE/'reference.json',{'kind':'unblinded development-only test results for the six exposed issues','source_admission_lock_sha256':OLD_LOCK,'primary_endpoint':'official report.resolved for exact submitted patch','rows':rows,'summary':groups})
    print(json.dumps(groups,indent=1))
if __name__=='__main__':main('--fetch' in sys.argv)
