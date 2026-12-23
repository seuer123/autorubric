"""Independent, offline read of frozen files, archived submitted diffs and SWE-bench JSON. No imported project modules."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
import json
import math

HERE = Path(__file__).resolve().parent
RUN = HERE.parent
REPO = RUN.parents[2]
CACHE = Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/formal-code-visible-cache')


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(data):
    return sha256(data).hexdigest()


def digest(path):
    return fingerprint(path.read_bytes())


def same_value(a, b):
    return a is b if a is None or b is None else math.isclose(a,b,abs_tol=1e-12)


def audit():
    for stage in ('design','generation','evaluation_inputs','predictions','analysis'):
        paths=read(RUN / (stage+'.lock.json'))['files']
        assert all(digest(REPO/p)==h for p,h in paths.items())
    mat=read(RUN/'materials.json')['tasks']
    task_meta={t['task']:t for t in mat}
    official=read(RUN/'official_reference.json')
    grid={(r['task'],r['query']):r for r in official['rows']}
    assert len(grid)==len(official['rows'])==52
    frozen=digest(RUN/'predictions.lock.json')
    assert frozen==official['coding_prediction_lock_sha256']
    cells={}
    want_groups=defaultdict(set)
    strict=set()
    seen_paths=set()
    for t in mat:
        task=t['task']
        allpatch={}
        for role,slot in t['roles'].items():
            loc=CACHE/slot['cache_file']
            assert digest(loc)==slot['file_sha256']
            rec=read(loc)
            assert rec['source_url']==slot['source_url'] and rec['native_sha256']==slot['native_sha256']
            data=rec['submitted_patch'].encode()
            assert fingerprint(data)==slot['patch_sha256'] and bool(data.strip())==slot['nonempty_patch']
            allpatch[role]=data
            if role not in ('Q1','Q2'):
                continue
            raw=grid[task,role]
            assert raw['source_trace_url']==slot['source_url'] and 'missing_reason' in raw and raw['missing_reason'] is None
            u=urlsplit(slot['source_url'])
            assert u.scheme=='https' and u.netloc=='swe-bench-submissions.s3.amazonaws.com' and u.path=='/bash-only/'+slot['source_run']+'/trajs/'+task+'/'+task+'.traj.json'
            for ext,name in [('patch.diff','patch'),('report.json','report')]:
                path=Path(raw['official_'+name+'_path'])
                assert path==(RUN/'official_source'/frozen/task/role/ext)
                assert raw[name+'_url']=='https://'+u.netloc+'/bash-only/'+slot['source_run']+'/logs/'+task+'/'+ext
                assert digest(path)==raw['official_'+name+'_sha256']
                seen_paths.add(path)
            assert Path(raw['official_patch_path']).read_bytes()==data
            report=read(Path(raw['official_report_path']))
            res=report.get(task,report)['resolved']
            assert type(res) is bool and raw['state']==('satisfied' if res else 'violated')
            cells[task,role]=res
        assert len(allpatch)==6
        distinct=len(set(allpatch.values()))==6
        nonempty=all(b.strip() for b in allpatch.values())
        assert distinct==t['strict_six_distinct'] and bool(nonempty)==t['all_six_nonempty']
        if distinct:strict.add(task)
        for q in ('Q1','Q2'):
            for g,ok in [('all',True),('six_distinct_patches',distinct),('six_nonempty_patches',nonempty),('six_distinct_and_nonempty',distinct and nonempty),('no_prior_title_only_exposure',not t['prior_title_review_only']),('query_patch_nonempty',allpatch[q].strip())]:
                if ok:want_groups[g].add((task,q))
    assert len(mat)==26 and len(strict)==16 and len(seen_paths)==104
    pred=read(RUN/'predictions.json')['rows']
    states={(p['task'],p['query'],p['arm']):p['state'] for p in pred}
    assert len(states)==len(pred)==208 and all(p['endpoint']=='function' for p in pred)
    groups=read(RUN/'comparison.json')['groups']
    assert set(groups)==set(want_groups)
    summaries={}
    for g,keys in want_groups.items():
        saved=groups[g]
        assert saved['cells']==len(keys) and saved['tasks']==len({t for t,q in keys})
        byarm={}
        for arm,est in saved['arms'].items():
            bytask=defaultdict(Counter)
            for t,q in keys:
                v=states[t,q,arm]
                b=bytask[t]
                b['positives']+=int(not cells[t,q])
                b['nonviolations']+=int(cells[t,q])
                b['misses']+=int(not cells[t,q] and v!='violated')
                b['false_penalties']+=int(cells[t,q] and v=='violated')
                b['completed']+=int(v is not None)
            for t,ct in bytask.items():
                assert all(est['by_task'][t][k]==v for k,v in ct.items())
            counts=sum(bytask.values(),Counter())
            assert all(est['counts'][k]==counts[k] for k in ('positives','nonviolations','misses','false_penalties','completed'))
            byarm[arm]=bytask
        for name,vals in saved['contrasts'].items():
            method,other=name.split('_vs_')
            for field,num,den,sign in [('miss_reduction','misses','positives',-1),('extra_false_penalty','false_penalties','nonviolations',1)]:
                delta={}
                for t,tm in byarm[method].items():
                    if tm[den]:delta[t]=sign*(tm[num]-byarm[other][t][num])/tm[den]
                actual=vals[field];assert set(delta)==set(actual['task_differences'])
                assert all(same_value(d,actual['task_differences'][t]) for t,d in delta.items())
                assert actual['paired_tasks']==len(delta) and same_value(actual['point'],sum(delta.values())/len(delta) if delta else None)
        focus=saved['arms']['decision_boundary']['counts'];base=saved['arms']['coverage']['counts']
        summaries[g]={'tasks':saved['tasks'],'queries':len(keys),'official_resolved':sum(cells[k] for k in keys),'official_failed':sum(not cells[k] for k in keys),'tasks_with_failed':len({t for t,q in keys if not cells[t,q]}),'candidate_misses_and_false_penalties':[focus['misses'],focus['false_penalties']],'coverage_misses_and_false_penalties':[base['misses'],base['false_penalties']]}
    return {'coding_predictions_sha256':frozen,'comparison_sha256':digest(RUN/'comparison.json'),'static_source_traces':156,'official_originals_read':len(seen_paths),'assigned_queries':len(cells),'source_bound_predictions':len(pred),'groups':summaries,'limits':'Verifies raw submitted patch bytes, including empty patches, pinned source/model/test paths and published resolved Booleans, plus arm/task counts and point estimates. Does not re-execute project code or independently regenerate bootstrap samples.'}


if __name__=='__main__':
    result=audit()
    out=HERE/'audit.json'
    out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(result['groups']['all'],result['groups']['six_distinct_patches'],digest(out))
