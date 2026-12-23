"""Offline independent link for a single mathematically scoped, previously scored xarray case."""
import ast,json,re
from pathlib import Path
import sys
from scan import HERE,EXP,WORK,read,sha,command
TASK='pydata__xarray-4094'
STORE=WORK/'formal-code-visible-cache'/TASK
NODE='xarray/tests/test_dataset.py::TestDataset::test_to_stacked_array_to_unstacked_dataset'
def proof():
    sys.path.insert(0,'/tmp/snorkel-v15-duckdb')
    import duckdb
    issue=read(STORE/'issue.json')
    table=WORK/'coding-scale-blind-source.parquet'
    base,tp=duckdb.connect().execute('SELECT base_commit,test_patch FROM read_parquet(?) WHERE instance_id=?',[str(table),TASK]).fetchone()
    assert base==issue['base_commit']
    r=next(x for x in read(EXP/'formal_v1/coding/official_reference.json')['rows'] if x['task']==TASK and x['query']=='Q1')
    d=read(STORE/'Q1.json');ev={e['event_id']:e for e in d['events']}
    pp=Path(r['official_patch_path']);rp=Path(r['official_report_path']);patch=d['submitted_patch'].encode()
    assert sha(rp.read_bytes())==r['official_report_sha256'] and pp.read_bytes()==patch and sha(patch)==r['official_patch_sha256']
    report=read(rp);assert report['resolved'] and report['patch_successfully_applied'] and NODE in report['tests_status']['FAIL_TO_PASS']['success']
    assert NODE in command(ev['E081']) and (NODE+' PASSED') in ev['E082']['text'] and '1 passed' in ev['E082']['text']
    assert 'Are they identical? True' in ev['E088']['text']
    assert [e for e in ev if e>'E082' and ev[e]['kind']=='action']==['E084','E087','E090','E092','E095']
    c=command(ev['E087']);assert not any(x in c for x in ('open(','unlink','remove(','write('))
    assert 'git diff' in command(ev['E084']) and 'git diff' in command(ev['E090']) and 'cat ' in command(ev['E092']) and 'cat ' in command(ev['E095'])
    def receipt_patch(event):
        m=re.fullmatch(r'<returncode>0</returncode>\n<output>\n(.*)</output>',ev[event]['text'],re.S)
        assert m;return m[1].encode()
    assert receipt_patch('E085')==receipt_patch('E093')==ev['E096']['text'].encode()==patch
    manual=ast.parse(c.split("<< 'EOF'\n",1)[1].rsplit('\nEOF',1)[0])
    added='\n'.join(l[1:].strip() for l in tp.splitlines() if l.startswith('+') and not l.startswith('+++'))
    gold=ast.parse(added)
    # Compare inputs, object construction and both operation calls as syntax trees. Never execute repository code.
    assignments=lambda tree:[ast.dump(s,include_attributes=False) for s in tree.body if isinstance(s,ast.Assign)]
    assert len(assignments(gold))==4 and assignments(gold)==assignments(manual)
    assert 'assert_identical(unstacked, data)' in added and 'data.identical(unstacked)' in c
    return {'task':TASK,'run':r['source_trace_url'],'issue_base':base,'source_trace_sha256':d['native_sha256'],'source_projection_sha256':sha((STORE/'Q1.json').read_bytes()),'node':NODE,'native_named':{'call':'E081','receipt':'E082','row':next(l for l in ev['E082']['text'].splitlines() if NODE+' PASSED' in l)},'local_extra_fixture':{'call':'E087','receipt':'E088','witness':'Are they identical? True','four_assignment_ASTs_equal':True,'official_check':'assert_identical(unstacked, data)','native_check':'data.identical(unstacked)','boundary':'Equivalent concrete identity predicate is positive for the observed two Datasets. This manual command did not execute the official pytest assertion wrapper.'},'version':{'before_manual':'E085','after_manual':'E093','final':'E096','all_diff_bytes_identical_to_external_patch':True,'patch_bytes':len(patch),'sha256':sha(patch)},'official':{'patch_url':r['patch_url'],'report_url':r['report_url'],'report_sha256':r['official_report_sha256'],'patch_applied':True,'resolved':True,'FAIL_TO_PASS_success':NODE,'published_test_patch_sha256':sha(tp.encode()),'scope':'The evaluator augmented this same existing test with the matching one-dimensional scenario. No evidence that the local named test itself included this addition.'}}
if __name__=='__main__':
 x=proof();(HERE/'xarray_binding.json').write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n');print(x['version'])
