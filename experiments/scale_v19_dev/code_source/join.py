"""Join just the selected terminal field to the native prediction, patch and recorded test."""
from range_probe import *
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from json import JSONDecoder
def check_one(job):
    t,r=job; _,n,etag=binding(t,r)
    raw,receipt=get(t,r,n-131072,n-1)
    inf,=list(re.finditer(rb'(?m)^  "info": \{\s*$',raw)); pos=raw.index(b'\n  "replay_config":',inf.end())
    pair,=list(re.finditer(rb'(?m)^    "submission": ',raw[inf.end():pos]))
    begin=inf.end()+pair.end();val,used=JSONDecoder().raw_decode(raw[begin:pos].decode('utf-8'))
    assert isinstance(val,str) and val.startswith('diff --git')
    byte_length=len(raw[begin:pos].decode('utf-8')[:used].encode())
    plan=json.loads((OLD/'sources.json').read_bytes())['rows']
    previous=json.loads((OLD/'audit.json').read_bytes())['rows'];tr=next(a for a in previous if a['task']==t)
    run_info=next(v for v in tr['runs'] if v['run']==r)
    def old_object(role,file):
        src=next(a for a in plan if a['task']==t and a['run']==r and a['role']==role)
        rec=next(m for m in src['objects'] if m['file']==file)
        b=(C/r/t/role/'objects'/file).read_bytes();assert sha(b)==rec['sha256']
        return b,{'sha256':sha(b),'url':ROOT+urllib.parse.quote(rec['key'],safe='/')}
    patch,pbind=old_object('logs','patch.diff');pred,native=old_object('trajs',t+'.pred')
    assert json.loads(pred)['instance_id']==t and json.loads(pred)['model_patch'].encode()==val.encode()==patch
    report,rbind=old_object('logs','report.json');out,obind=old_object('logs','test_output.txt')
    report=json.loads(report)[t];assert report['patch_successfully_applied'] is True
    target=tr['benchmark_target']; status=run_info['evaluator_report_state'];truth=report['tests_status']['FAIL_TO_PASS'];assert target in truth['failure' if status=='fail' else 'success']
    matched=[]
    for i,line in enumerate(out.decode(errors='replace').splitlines(),1):
        if re.fullmatch(re.escape(target)+r'\s+(F|ok)\s*',line.strip()):
            assert (line.split()[-1]=='F')==(status=='fail');matched.append({'line':i,'verbatim':line.strip()})
    assert matched
    return {'task':t,'submission':r,'issue_title':tr['issue_title'],'base_commit':tr['base_commit'],'benchmark_test_patch_sha256':tr['test_patch_sha256'],'official_target':target,
       'native_terminal_range':receipt,'json_pointer':'/info/submission','encoded_json_value_absolute_start':receipt['start']+begin,'encoded_json_value_bytes':byte_length,'exact_unescaped_patch_sha256':sha(patch),'patch_bytes':len(patch),
       'native_prediction':native,'evaluated_patch':pbind,'report':rbind,'evaluation_stdout':obind,'official_evaluation':{'applied':True,'target_status':status,'source_lines':matched},
       'scope':'Original native trajectory terminal patch = same-instance published model_patch = evaluated patch by exact bytes. Report and named native evaluator output independently agree. Trajectory range is conditional on pinned ETag and verified 206 Content-Range.'}
def main():
   jobs=[(t,r) for t in ['sympy__sympy-11897','sympy__sympy-11870'] for r in RUNS]
   with ThreadPoolExecutor(max_workers=4) as ex:rows=list(ex.map(check_one,jobs))
   doc={'previous_delivery_lock_sha256':sha((OLD/'delivery.lock.json').read_bytes()),'works':rows,'trajectory_range_data_bytes':sum(r['native_terminal_range']['bytes'] for r in rows)}
   p=H/'exact_join.json';b=(json.dumps(doc,indent=2)+'\n').encode()
   if p.exists():assert p.read_bytes()==b
   else:p.write_bytes(b)
   print([(r['task'],r['submission'][:8],r['exact_unescaped_patch_sha256'][:10],r['official_evaluation']['source_lines']) for r in rows])
if __name__=='__main__':main()
