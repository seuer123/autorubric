"""Offline delivery verifier; all project-source inputs are treated as inert bytes."""
import json,re
from collections import Counter
from pathlib import Path
from scan import HERE,EXP,WORK,read,sha,command,scan
from bind import TASK,NODE,proof
from study_run import STUDY,shared
from witness_sources import prove
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True)
def put(path,x):
 raw=(json.dumps(x,indent=2,ensure_ascii=False)+'\n').encode()
 if path.exists():assert path.read_bytes()==raw,path
 else:path.write_bytes(raw)
def unchanged_control():
    task,role='matplotlib__matplotlib-22871','Q2';node='lib/matplotlib/tests/test_dates.py::test_tz_utc'
    rec=next(r for r in read(EXP/'formal_v1/coding/official_reference.json')['rows'] if (r['task'],r['query'])==(task,role))
    d=read(WORK/'formal-code-visible-cache'/task/(role+'.json'));ev={r['event_id']:r for r in d['events']}
    assert node+' PASSED' in ev['E133']['text'] and 'pytest lib/matplotlib/tests/test_dates.py' in command(ev['E132'])
    assert [k for k in ev if k>'E133' and ev[k]['kind']=='action']==['E135','E138','E141','E144']
    assert 'plt.subplots()' in command(ev['E135']) and all(s not in command(ev['E135']) for s in ('open(','write(','touch','apply('))
    patch=Path(rec['official_patch_path']).read_bytes();report=read(Path(rec['official_report_path']));assert report['resolved'] and node in report['tests_status']['PASS_TO_PASS']['success']
    assert sha(patch)==rec['official_patch_sha256'] and ev['E145']['text'].encode()==patch
    assert re.search(r'<output>\n(.*)</output>',ev['E139']['text'],re.S)[1].encode()==patch
    import duckdb
    tp=duckdb.connect().execute('SELECT test_patch FROM read_parquet(?) where instance_id=?',[str(WORK/'coding-scale-blind-source.parquet'),task]).fetchone()[0]
    hunks=[l for l in tp.splitlines() if l.startswith('@@')];assert len(hunks)==1 and hunks[0].endswith('def test_offset_changes():')
    assert 'test_tz_utc' not in tp and b'lib/matplotlib/tests/test_dates.py' not in patch
    return {'task':task,'role':role,'named_test':node,'scope':'Existing unchanged PASS_TO_PASS control; not the modified date-offset regression. Recorded runner command piped to tail, so the named item PASSED line, rather than pipeline return code, is decisive.','events':['E132','E133','E139','E145'],'native_status_line':next(l for l in ev['E133']['text'].splitlines() if node+' PASSED' in l),'official_test_patch_only_hunk':hunks[0],'same_patch_sha256':sha(patch),'report_sha256':rec['official_report_sha256'],'official_report_url':rec['report_url']}
def changed_test_control():
    import duckdb
    task='sympy__sympy-13974'
    rec=next(r for r in read(HERE/'candidate_scan.json') if r['task']==task and r['role']=='Q1')
    events={e['event_id']:e for e in read(Path(rec['material']))['trace']['events']}
    name='test_tensor_product_simp'
    line=next(l for l in events['E123']['text'].splitlines() if ('::'+name+' PASSED') in l)
    official=read(Path(rec['report']));official=official.get(task,official)
    assert name in official['tests_status']['FAIL_TO_PASS']['failure'] and not official['resolved']
    change=duckdb.connect().execute('SELECT test_patch FROM read_parquet(?) where instance_id=?',[str(WORK/'coding-scale-blind-source.parquet'),task]).fetchone()[0]
    assert '# tests for Pow-expressions' in change
    later=[(k,command(e)) for k,e in events.items() if k>'E123' and e['kind']=='action']
    assert [k for k,c in later]==['E125','E128','E131','E133','E135','E138'] and 'rm -f test_issue.py fix_tensorproduct.py' in command(events['E128'])
    assert sha(events['E139']['text'].encode())==rec['patch_sha256']
    return {'task':task,'role':'Q1','local_test':name,'native_events':['E122','E123','E131','E132','E138','E139'],'local_line':line,'official_named_result':'failure','official_report_sha256':rec['report_sha256'],'final_patch_sha256':rec['patch_sha256'],'benchmark_test_patch_sha256':sha(change.encode()),'scope':'The evaluator added powers-of-tensor-product assertions to the existing local test. Its native pass and official failure are consistent with that difference, and a matching test name cannot establish identical test content.'}
def check():
    for s in ('design','generation','score_inputs','predictions'):shared.check(s)
    assert canon(scan())==canon(read(HERE/'candidate_scan.json'))
    assert canon(proof())==canon(read(HERE/'xarray_binding.json'))
    assert canon(prove())==canon(read(HERE/'source_receipts.json'))
    put(HERE/'protection_control.json',unchanged_control())
    put(HERE/'changed_test_control.json',changed_test_control())
    preds=read(STUDY/'predictions.json')['rows']
    validated={'native_named_pass':{'E081','E082'},'issue_roundtrip':{'E087','E088'}}
    assert len(preds)==4
    ref=read(HERE/'xarray_binding.json')
    cases=[]
    for r in preds:
        cases.append(dict(arm=r['arm'],endpoint=r['endpoint'],state=r['state'],direct_reference='satisfied',state_matches=r['state']=='satisfied',cites_result_pair=validated[r['endpoint']]<=set(r['evidence']),cites_version={'E085','E096'}<=set(r['evidence'])))
    g=read(STUDY/'gen_index.json');s=read(STUDY/'score_index.json')
    def packets(f,tab):
        return [read(STUDY/f/(tab[a]['hash']+'.json')) for a in shared.ARMS]
    gs=packets('gen_inputs',g);ss=packets('score_inputs',s)
    assert gs[0]['input']==gs[1]['input'] and gs[0]['support']==gs[1]['support'] and all(p['queries']==ss[0]['queries'] and p['instruction']==ss[0]['instruction'] and p['input']==gs[0]['input'] for p in ss)
    costs={}
    for a in shared.ARMS:
        rows=[r for r in read(STUDY/'usage.json')['logical_rows'] if r['arm']==a];totals=Counter()
        for row in rows:
            for attempt in row['attempts']:
                totals.update(attempt.get('usage',{}))
        costs[a]={'wire_bytes_by_phase':{r['phase']:r['wire_bytes'] for r in rows},'attempts':sum(len(r['attempts']) for r in rows),'tokens':dict(totals)}
    grid=read(HERE/'candidate_scan.json')
    hits=[x for x in grid if any(c['category']=='FAIL_TO_PASS' for c in x['candidates'])]
    src=read(HERE/'source_receipts.json')
    info={'scope':'One selected known positive: no generalization or selection effect. Method adapted to this evidence-boundary question after case discovery. Distinct labels local worktree node pass, independent manual fixture, external augmented official test. No zero-shot claim.','lite_first_pass':read(EXP/'scale_v18_dev/code_source/audit.json')['counts'],'v19_v22_additional_native_roles_without_named_target':len(read(EXP/'scale_v19_dev/code_source/claim_scan.json')['rows']),'scanned_roles':len(grid),'scanned_issues':len({r['task'] for r in grid}),'resolved_roles':sum(r['resolved'] for r in grid),'receipt_like_command_roles':sum(r['runner_like_commands']>0 for r in grid),'named_regression_candidate_roles':len(hits),'candidate_roles_with_official_resolved':sum(r['resolved'] for r in hits),'candidate_resolved_tasks':sorted({r['task'] for r in hits if r['resolved']}),'actual_compared_supports':2,'available_supports':4,'available_queries':2,'tested_queries':1,'reference_fixture_scope':ref['local_extra_fixture'],'dataset_assertion_helper':src[4]['relevant_source_lines'],'selected_source_network_bytes':sum(r['bytes'] for r in src),'results':cases,'costs':costs}
    put(HERE/'analysis.json',info)
def delivery():
    roots=[HERE/f for f in ('scope.json','scan.py','candidate_scan.json','bind.py','xarray_binding.json','study_run.py','witness_sources.py','source_receipts.json','protection_control.json','changed_test_control.json','analysis.json','finish.py','README.md')]
    roots.extend(STUDY/(s+'.lock.json') for s in ('design','generation','score_inputs','predictions'))
    put(HERE/'delivery.lock.json',{str(p.relative_to(HERE)):sha(p.read_bytes()) for p in roots})
if __name__=='__main__':
    import sys
    sys.path.insert(0,'/tmp/snorkel-v15-duckdb')
    check()
    if sys.argv[1]=='seal':delivery()
    elif sys.argv[1]=='verify':
        lock=read(HERE/'delivery.lock.json');assert all(sha((HERE/p).read_bytes())==h for p,h in lock.items());print('Verified all locks, named and fixture receipts, comparison, 4 native archives, external patch/status and unchanged named control.')
    elif sys.argv[1]!='compare':raise ValueError('compare/seal/verify')
