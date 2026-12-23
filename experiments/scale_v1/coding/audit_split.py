"""Audit overlap, source mix and pre-result observables without reading an evaluation outcome."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse
import difflib
import hashlib
import json
import re

ROOT=Path(__file__).resolve().parent

def read(file):
    return json.loads((ROOT/file).read_text())

def family(repo,title):
    t=title.lower()
    if repo=='astropy/astropy':
        if re.search(r'unit|quantity',t): return 'units and quantities'
        if re.search(r'table|column|fits|card|qdp|header',t): return 'tables, headers and file representation'
        return 'astronomical coordinate API'
    if repo=='matplotlib/matplotlib':
        if re.search(r'spectral|window',t): return 'spectral computation'
        if re.search(r'axis|axes|ticks|lim|formatter|hist\b|scale',t): return 'axis, limits and formatting'
        return 'artist rendering and figure behavior'
    if repo=='mwaskom/seaborn': return 'visual scale and legend'
    if repo=='pydata/xarray':
        if re.search(r'combine|merg|unstack|stack',t): return 'dataset alignment, merge and reshaping'
        if re.search(r'integrate|coarsen|rolling|sum|polyval',t): return 'labelled-array operations'
        return 'dataset index and metadata'
    if repo=='scikit-learn/scikit-learn':
        if re.search(r'pipeline|transform|featureunion|vectorizer|feature_names',t): return 'pipeline and feature representation'
        if re.search(r'cross_val|cross.?val|scorer|stratified|searchcv|regressioncv|ridgeclassifiercv',t): return 'estimator selection and evaluation'
        return 'estimator fit and prediction'
    if re.search(r'print|latex|mathml|srepr|pprint|strprinter|mathematica_code',t): return 'expression representation'
    if re.search(r'matrix|tensor|geometr|vector|quaternion|array|col_insert',t): return 'linear algebra and geometry'
    if re.search(r'unit|dimension',t): return 'units and quantities'
    return 'symbolic expression behavior'

def main(parquet):
    import pyarrow.parquet as pq
    index=read('candidate_index.json')
    assert hashlib.sha256(parquet.read_bytes()).hexdigest()==index['source']['source_sha256']
    raw=pq.read_table(parquet,columns=['instance_id','repo','problem_statement']).to_pylist()
    all_issues={r['instance_id']:r for r in raw}
    dev=read('development.json')['tasks']
    dev_ids={t['task_id'] for t in dev}
    hold=read('reserve_index.json')['tasks']
    history=set(index['history'])
    groups={};rows=[];all_q=[];raw_runs=Counter();raw_hashes=Counter();by_role=defaultdict(Counter)
    eligible={r['task_id']:r for r in index['ranked']}
    for name, tasks in [('development',dev),('reserve',hold)]:
        f=Counter();repositories=Counter();models=defaultdict(Counter)
        for t in tasks:
            key=t['task_id']; rr=eligible[key]
            template=family(t['repo'],t['title']);f[template]+=1;repositories[t['repo']]+=1
            rows.append({'task_id':key,'partition':name,'template_family':template,'repo':t['repo']})
            if name=='reserve':
                for role, pool in rr['roles'].items():
                    models[role].update(x['model'] for x in pool)
                continue
            pool=read(t['pool_path'])['candidates'];qs=read(t['query_manifest_path'])['queries']
            hashes=defaultdict(list)
            for x in pool+qs:
                hashes[x['patch_sha256']].append(x['id']);raw_hashes[x['native_sha256']]+=1; raw_runs[x['source_run']]+=1
                by_role[x['role']][x['source_run']]+=1;models[x['role']][x['source_model_label']]+=1
            for q in qs:
                matches=[x for x in hashes[q['patch_sha256']] if x.startswith('S')]
                peers=[x for x in hashes[q['patch_sha256']] if x.startswith('Q') and x!=q['id']]
                all_q.append({'task_id':key,'query':q['id'],'patch_nonempty':q['descriptors']['submitted_patch_nonempty'],
                              'matching_support':matches,'matching_other_query':peers})
        groups[name]={'template_families':dict(f),'repositories':dict(repositories),'source_labels_by_role':{k:dict(v) for k,v in models.items()},
                      'availability':'obtained full visible projections' if name=='development' else 'source catalog locators only'}
    patterns=[]
    for left in dev_ids:
        for right in set(eligible)|history:
            if right==left or right not in all_issues or all_issues[left]['repo']!=all_issues[right]['repo']:continue
            if right in dev_ids and right<left:continue
            lt=all_issues[left]['problem_statement'];rt=all_issues[right]['problem_statement']
            a,b=[set(re.findall(r'(?<![a-zA-Z0-9])#(\d{3,6})\b',s)) for s in [lt,rt]]
            titles=[re.sub(r'[^\w ]+',' ',s.strip().splitlines()[0].lower()).strip() for s in [lt,rt]]
            similarity=difflib.SequenceMatcher(None,*titles).ratio()
            if a&b or left.rsplit('-',1)[1] in b or right.rsplit('-',1)[1] in a or similarity>0.70:
                patterns.append({'left':left,'right':right,'shared_short_issue_references':sorted(a&b),'title_similarity':similarity})
    filters=Counter(r['reason'].split(' with ')[0] for r in index['exclusions'])
    output={'method':'Metadata-only template family from controlled title keywords per repository. One coarse descriptive family per task; not a human ontology or a model outcome.',
            'index_funnel':{'public_verified_task_count':len(raw),'trajectory_index_entries':index['catalog_rows'],
                            'history_catalogued':len(history),'all_exclusions_disjoint_by_first_reason':dict(filters),'algorithmically_eligible':len(eligible)},
            'groups':groups,'task_families':rows,'same_issue_screens':{'algorithmic_index':'Prior ID, identical normalized title >12 characters, shared explicit same-repo issue URL, or same-repo five-word-shingle Jaccard >=0.55.',
                  'additional_check':'All ten dev tasks vs same-repo history, reserve and each other. Flag literal #NNN references, references to each other and title SequenceMatcher >0.70.',
                  'additional_flags':patterns,'note':'No benchmark-wide assertion that all semantic or backport duplicates can be detected. Website URLs in issue text are treated as data; no linked pages used.'},
            'patch_repetition':{'query_with_any_exact_support_patch':sum(bool(x['matching_support']) for x in all_q),
                                'nonempty_query_with_exact_support_patch':sum(bool(x['matching_support']) and x['patch_nonempty'] for x in all_q),
                                'empty_query_patch':sum(not x['patch_nonempty'] for x in all_q),
                                'queries_with_exact_other_query_patch':sum(bool(x['matching_other_query']) for x in all_q),'per_query':all_q},
            'source_reuse':{'shared_source_run_between_roles':sorted(set(by_role['query'])&set(by_role['support'])),
                            'repeated_native_content_hashes':sum(v>1 for v in raw_hashes.values()),'distinct_source_runs':len(raw_runs),'run_repetitions_across_tasks':dict(raw_runs),
                            'limitation':'All samples come from the mini/bash-only SWE-bench ecosystem, have related prompt/environment conventions, and repeat source model runs across tasks; they are not independent benchmark or provider replications.'},
            'transfer':'Within public scientific Python repair, with short indexed runs prioritized, shared runner conventions, shared repositories and related templates. Reserved issue IDs do not establish template, repository, environment or time out-of-distribution generalization. No hidden tests, Query outcome report bodies or model-generated outcome labels read.'}
    (ROOT/'split_audit.json').write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n')
    print(output['index_funnel'], 'flags',len(patterns),'overlap',output['patch_repetition']['query_with_any_exact_support_patch'],'query-query',output['patch_repetition']['queries_with_exact_other_query_patch'])
    print({k:v['repositories'] for k,v in groups.items()})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parquet',type=Path);main(p.parse_args().parquet)
