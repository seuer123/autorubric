"""Static link of one native final submission, prediction and named test; no episode content is executed."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json,re,sys,gzip
from pathlib import Path
from range_io import ranged,raw_obj,rows
from survey import H,OLD,P,sha,REV
from listing_probe import S3

TASK='sympy__sympy-11897'
RUN='20250619_KGCompass_claude-3.5-sonnet-20241022'
TARGET='test_latex_Piecewise'


def artifact(obj,raw):
    return {'url':S3+obj['key'],'bytes':len(raw),'sha256':sha(raw),'etag':obj['etag']}


def main():
    roster=json.loads((H/'survey.json').read_bytes())
    assert len(roster['rows'])==84 and all(r['status']=='ok' for r in roster['rows'])
    registered=next(r for r in roster['rows'] if r['run']==RUN)
    assert TASK in registered['resolved_among_three']
    base=next(t for t in json.loads((OLD/'audit.json').read_bytes())['rows'] if t['task']==TASK)
    assert base['benchmark_target']==TARGET
    native=rows[1]['objects'][0];assert native['key'].endswith('.traj') and native['size']<131072
    others={r['key'].split('/')[-1]:r for r in rows[2]['objects'] if r['key'].split('/')[-1] in {'patch.diff','report.json','test_output.txt'}}
    pred_info=json.loads((H/'prediction_location.json').read_bytes())
    po=pred_info['object'];lo=pred_info['start'];hi=pred_info['stop']
    assert po==rows[0]['objects'][0] and hi-lo+1<=1_048_576
    cas=H/'source_bytes'
    def retained(name,obj,start,stop):
        path=cas/(name+'.gz')
        if not path.exists():
            if '--fetch' not in sys.argv:raise FileNotFoundError(f'Run verify.py --fetch to restore exact input {name}.')
            data=ranged(obj,start,stop)
            cas.mkdir(exist_ok=True)
            path.write_bytes(gzip.compress(data,mtime=0))
        return gzip.decompress(path.read_bytes())
    with ThreadPoolExecutor(max_workers=5) as ex:
        trj=ex.submit(retained,'terminal_trajectory',native,max(0,native['size']-131072),native['size']-1)
        pre=ex.submit(retained,'one_prediction_record',po,lo,hi)
        files={k:ex.submit(retained,k,v,0,v['size']-1) for k,v in others.items()}
        raw={k:q.result() for k,q in files.items()};tra=trj.result();pred_raw=pre.result()
    assert sha(pred_raw)==pred_info['record_sha256']
    pred=json.loads(pred_raw);assert pred['instance_id']==TASK
    seq=tra.splitlines(keepends=True)
    header,=[i for i,s in enumerate(seq) if s.strip()==b'>>>>>  Final Patch   <<<<<']
    trailer,=[i for i,s in enumerate(seq) if s.strip()==b'Final patch from 20 candidates and 0.0 temperature']
    assert trailer==len(seq)-1 and seq[header+1]==seq[trailer-1]==b'\n'
    patch=b''.join(seq[header+2:trailer-1])
    assert patch==pred['model_patch'].encode('utf-8')==raw['patch.diff']
    assert tra.count(patch)==1 and patch.startswith(b'\ndiff --git a/sympy/printing/latex.py b/sympy/printing/latex.py\n')
    report=json.loads(raw['report.json'])[TASK]
    assert report['resolved'] and report['patch_successfully_applied'] and TARGET in report['tests_status']['FAIL_TO_PASS']['success'] and TARGET not in report['tests_status']['FAIL_TO_PASS']['failure']
    matched=[(i,s.strip()) for i,s in enumerate(raw['test_output.txt'].decode().splitlines(),1) if re.fullmatch(TARGET+r'\s+(?:F|ok)',s.strip())]
    assert len(matched)==1 and matched[0][1].split()[-1]=='ok'
    prev=H.parents[1]/'scale_v19_dev/code_source'
    earlier=json.loads((prev/'exact_join.json').read_bytes())
    fails=[{'run':r['submission'],'patch_sha256':r['exact_unescaped_patch_sha256'],'stdout':r['official_evaluation']['source_lines']} for r in earlier['works'] if r['task']==TASK and r['official_target']==TARGET and r['official_evaluation']['target_status']=='fail']
    assert len(fails)==2 and len({f['patch_sha256'] for f in fails}|{sha(patch)})==3
    scan=json.loads((H/'target_scan.json').read_bytes())
    res={'task':TASK,'issue_title':base['issue_title'],'lite_release':P['dataset'],'base_commit':base['base_commit'],
         'benchmark_target':TARGET,'benchmark_test_patch_sha256':base['test_patch_sha256'],'target_files':base['target_files'],
         'experiments_commit':REV,'release_status_source':registered,'run':RUN,'source_projection':'native final text vs JSON model_patch vs evaluator patch.diff',
         'native':{**artifact(native,tra),'range':[max(0,native['size']-131072),native['size']-1],'range_limit':131072,
            'final_heading_line':header+1,'final_footer_line':trailer+1,'header':seq[header].decode().strip(),'footer':seq[trailer].decode().strip(),
            'previous_unselected_generated_patch_blocks':len([l for l in seq[:header] if l.strip()==b'[Generated Patch]']),
            'native_patch_offset':tra.index(patch),'native_patch_bytes':len(patch),'native_patch_sha256':sha(patch),'exact_occurrences_in_trajectory':1},
         'prediction':{**artifact(po,pred_raw),'range':[lo,hi],'object_bytes':po['size'],'hash_scope':'one complete JSONL record, excludes newline delimiter','instance_id':pred['instance_id'],'model_patch_sha256':sha(pred['model_patch'].encode())},
         'evaluated_patch':artifact(others['patch.diff'],raw['patch.diff']),
         'report':{**artifact(others['report.json'],raw['report.json']),'patch_applied':True,'resolved':True,'named_fail_to_pass_success':TARGET},
         'test_stdout':{**artifact(others['test_output.txt'],raw['test_output.txt']),'named_test_line':matched[0][0],'verbatim':matched[0][1]},
         'same_task_prior_failures':fails,'prior_exact_join_sha256':sha((prev/'exact_join.json').read_bytes()),
         'survey_scope':{'lite_runs':len(roster['rows']),'math_cases':len(P['cases']),'direct_one_case_report_url_probe_counts':dict(Counter(r['status'] for r in scan)),
             'strict_success_controls_added':1,'other_report_level_successes_not_in_new_strict_count':[(r['run'],r['task']) for r in scan if r['status']=='target_pass' and (r['run'],r['task'])!=(RUN,TASK)]}}
    b=(json.dumps(res,indent=2,ensure_ascii=False)+'\n').encode()
    p=H/'proof.json'
    if '--write' in sys.argv and not p.exists():p.write_bytes(b)
    assert p.read_bytes()==b
    print(sha(b),sha(patch),matched,flush=True)
if __name__=='__main__':main()
