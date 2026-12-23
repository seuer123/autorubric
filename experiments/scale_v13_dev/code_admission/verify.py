"""Offline checks, provenance, and bounded issue-identity comparison. Does not execute archived material."""
from collections import Counter
import hashlib,json,re
from pathlib import Path
import pyarrow.parquet as pq

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/coding-scale-blind-source.parquet')
def read(path):return json.loads(path.read_bytes())
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    q=read(HERE/'queue.lock.json');a=read(HERE/'evidence.json')
    assert h(HERE/'queue.lock.json')==a['queue_sha256']
    for path,d in q['source_hashes'].items():assert h(ROOT/path)==d
    assert h(CACHE)==q['original_fixed_dataset']['source_sha256']
    ids=[r['id'] for r in q['selected']]
    exposed=set(q['old30'])|set(q['prior_title_screen'])
    assert len(exposed)==44 and not exposed&set(ids)
    formal=read(ROOT/'experiments/formal_v1/coding/materials.json')
    assert {r['task'] for r in formal['tasks']}==set(q['old26'])
    docs=pq.read_table(CACHE,filters=[('instance_id','in',list(exposed)+ids)],columns=['instance_id','repo','problem_statement']).to_pylist()
    assert len(docs)==len(exposed)+len(ids)
    lookup={r['instance_id']:r for r in docs}
    case_notes={
       'sympy__sympy-13974':'Symbolic algebra: evaluate powers of tensor product expressions.',
       'scikit-learn__scikit-learn-13124':'Statistical model selection: fold composition under within-class shuffle.',
       'pydata__xarray-4356':'Labeled-array reduction: min_count while reducing multiple dimensions.',
       'sympy__sympy-20428':'Polynomial representation: zero coefficients after clearing denominators.',
       'matplotlib__matplotlib-24627':'Plot object lifecycle: reset artist axes/figure references when their containers clear.',
       'scikit-learn__scikit-learn-12682':'Estimator parameters: exposing Lasso iteration limit through SparseCoder.'
    }
    assert set(case_notes)==set(ids) and a['models_called']==0
    actual_rows=[]
    for r in a['results']:
        target=lookup[r['id']];closest=[]
        for oid in exposed:
            old=lookup[oid]
            if old['repo']!=target['repo']:continue
            def points_to(body,num):
                return bool(re.search(r'(?:#|/(?:issues|pull)/)'+re.escape(num)+r'\b',body))
            if points_to(old['problem_statement'],r['id'].rsplit('-',1)[1]) or points_to(target['problem_statement'],oid.rsplit('-',1)[1]):
                closest.append(oid)
        records=r['records'];queries=[x for x in records if x['role']=='query']
        assert len(records)==6 and len(queries)==2 and len(set(x['source_run'] for x in records))==6
        independent=all(x.get('structure')=='usable' for x in records) and len({x.get('behavior_sha256') for x in records})==6
        assert independent==r['distinct_behavior_4S2Q']
        for x in queries:
            d=x['official_binding']
            if 'official_report_sha256' in d and 'test_id_coverage' in d:
                assert d['exact_receipt']==(x.get('patch_sha256')==d.get('official_patch_sha256') and d['has_official_boolean'] and all(v['same_multiset'] and v['no_test_in_both_receipt_groups'] for v in d['test_id_coverage'].values()))
        assert r['structural_accept']==(independent and all(x['official_binding']['exact_receipt'] for x in queries))
        actual_rows.append({'id':r['id'],'rank':r['rank'],'functional_scope':case_notes[r['id']],'known_repo_topic':r['family'],'explicit_cross_refs_in_compared_historical_same_repo_problems':sorted(closest),'distinct_visible_behaviors':len({e['behavior_sha256'] for e in records if 'behavior_sha256' in e}),'usable_support':sum(e['role']=='support' and e.get('structure')=='usable' for e in records),'usable_queries':sum(e['role']=='query' and e.get('structure')=='usable' for e in records),'exact_query_reference_count':sum(x['official_binding']['exact_receipt'] for x in queries),'new_query_patches_vs_support':sum(not x['same_submitted_patch_as_support'] for x in queries),'both_query_patches_novel_vs_support':all(not x['same_submitted_patch_as_support'] for x in queries),'two_query_patch_hashes_differ_within_task':len({x.get('patch_sha256') for x in queries})==2,'same_patch_Q_support_pairs':sum(len(x['same_submitted_patch_as_support']) for x in queries),'eligible':r['structural_accept']})
    out={'original99_dispositions':dict(Counter(t['state'] for t in q['original99_dispositions'].values())),'comparison_history_count_including_prior_v1_titles_outside_original_ladder':len(exposed),'older_formal_admitted':len(q['old26']),'formal_materials_sha256':h(ROOT/'experiments/formal_v1/coding/materials.json'),'query_patches_new_vs_support':sum(row['new_query_patches_vs_support'] for row in actual_rows),'tasks_with_2_new_query_patches':sum(row['both_query_patches_novel_vs_support'] for row in actual_rows),'prior_admitted_rows_are_old':True,'predeclared_n':len(ids),'structural_eligible_n':sum(row['eligible'] for row in actual_rows),'stable_source_method':'SWE-bench Verified source version + issue/commit + prior vetted six native execution roles + visible behavior hashes + full official submitted patch hash + report/test-ID membership; includes transport and projection failures in denominator.','new_repo_topic_count':len(q['new_proxy_groups']),'newly_audited_rows':actual_rows,'issue_id_novelty_limits':'Against retained issue identifiers and proxy groups. No per-model pretraining/dedup proof, hidden-test semantic completeness, byte-identical runtime snapshot, family independence, or new method superiority inferred.'}
    (HERE/'summary.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print('eligible/planned',out['structural_eligible_n'],len(ids))
if __name__=='__main__':main()
