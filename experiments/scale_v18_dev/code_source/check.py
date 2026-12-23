"""Static archive verification; no imported or evaluated repository or episode code."""
from collections import Counter
import json,re
from pathlib import Path
import duckdb
from fetch import C,H,P,S,digest
EXP=H.parents[1];ANSI=re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
def get_records(t,run,k):
    return {p.name:p for p in (C/run/t/k/'objects').glob('*') if p.is_file()}
def statuses(s,target):
    result=[]
    for i,line in enumerate(ANSI.sub('',s).splitlines(),1):
        x=re.match(r'^\s*(?:\[\d+%\]\s*)?'+re.escape(target)+r'\s+(ok|F|E|FAIL(?:ED)?|PASS(?:ED)?)(?:\s|$)',line,re.I)
        y=re.match(r'^\s*[\w./-]+::'+re.escape(target)+r'\s+(PASSED|FAILED|ERROR)(?:\s|$)',line,re.I)
        if x or y:
            status=(x or y)[1].lower();result.append({'line':i,'state':('pass' if status in ('ok','pass','passed') else 'fail')})
    return result
def main():
    f=C/'lite.pq';db=duckdb.connect();allr=[]
    manifests=json.loads((H/'sources.json').read_bytes())['rows'];allowed={}
    for m in manifests:
        for o in m.get('objects',[]):
            if 'sha256' in o:allowed[(m['task'],m['run'],m['role'],o['file'])]=o
    old=set()
    for file in ['scale_v1/coding/candidate_index.json','scale_v1/coding/reserve_index.json','scale_v2_dev/formal_planning/coding_candidate_ladder.json']:
        old.update(re.findall(r'sympy__sympy-\d+',(EXP/file).read_text()))
    for t in P['cases']:
        assert t not in old
        base,targets,tp=db.execute('select base_commit,FAIL_TO_PASS,test_patch from read_parquet(?) where instance_id=? and repo=?',[str(f),t,'sympy/sympy']).fetchone()
        target,=json.loads(targets);assert re.fullmatch(r'test_\w+',target)
        target_files=re.findall(r'^\+\+\+ b/(.+)$',tp,re.M);title=json.loads((C/('title-'+t.rsplit('-',1)[1]+'.json')).read_bytes())
        rec={'task':t,'issue_title':title['title'],'sympy_pull_url':title['url'],'base_commit':base,'benchmark_target':target,'test_patch_sha256':digest(tp.encode()),
             'target_files':target_files,'runs':[]}
        for run in P['runs']:
            meta={}
            for role in ['trajs','logs']:
                for name,p in get_records(t,run,role).items():
                    if (t,run,role,name) not in allowed:continue
                    o=allowed[t,run,role,name];assert digest(p.read_bytes())==o['sha256'];meta[name]=p
            traj=meta.get(t+'.traj');pd=meta.get('patch.diff');pr=meta.get(t+'.pred');report=meta.get('report.json')
            std=meta.get('test_output.txt') or next((v for k,v in meta.items() if k.endswith('.eval.log')),None)
            gen_patch=None;trajectory_id=None;obs=[];mentions=Counter();nsteps=0
            if traj:
                td=json.loads(traj.read_bytes());gen_patch=td.get('info',{}).get('submission');nsteps=len(td['trajectory'])
                for i,step in enumerate(td['trajectory'],1):
                    action=step.get('action','') or '';output=step.get('observation','') or ''
                    if not isinstance(action,str) or not isinstance(output,str):continue
                    if target in action:mentions['action_with_name']+=1
                    if target in output:mentions['observation_with_name']+=1
                    is_exec=bool(re.search(r'(?:\bpytest\b|(?:^|[\s./])bin/test(?:[\s;]|$)|sympy\.test\s*\(|(?:^|[\s/])py\.test\b)',action))
                    hit=statuses(output,target)
                    if is_exec and hit:obs.append({'step':i,'status_lines':hit,'type':'native test execution with named stdout status','operational_assertion_equivalence_to_official_test_patch':'unverified'})
                    # Native command explicitly targets a single named pytest node and output reports exactly one result.
                    if is_exec and not hit and action.count('::')==1 and re.search(r'::'+re.escape(target)+r'(?:[\s\'";]|$)',action):
                        match=re.search(r'(?m)^\s*(?:=+\s*)?1 (passed|failed)(?: in|,|\s*=|$)',ANSI.sub('',output))
                        if match:obs.append({'step':i,'type':'single named pytest node with explicit summary','state':match[1],'operational_assertion_equivalence_to_official_test_patch':'unverified'})
            states=statuses(std.read_text(errors='replace'),target) if std else []
            rep_state=None;rep_applied=None
            if report:
                r=json.loads(report.read_bytes())[t];ft=r['tests_status']['FAIL_TO_PASS'];rep_state='pass' if target in ft['success'] else 'fail' if target in ft['failure'] else None
                rep_applied=r['patch_successfully_applied'];assert rep_state and states and {x['state'] for x in states}=={rep_state}
            pred=json.loads(pr.read_bytes()) if pr else None
            if pred:assert pred['instance_id']==t
            out={'run':run,'native_trajectory_steps':nsteps,'visible_trajectory_read':traj is not None,'native_name_mentions':dict(mentions),
                 'native_agent_test_witnesses':obs,'native_evaluator_test_lines':states,'evaluator_report_state':rep_state,'evaluator_applied':rep_applied,
                 'same_run_instance_archive_layout':bool(traj and std),'native_submitted_patch_sha256':digest(gen_patch.encode()) if gen_patch is not None else None,
                 'trajectory_to_prediction_patch_byte_equal':None if not pred or gen_patch is None else gen_patch==pred['model_patch'],
                 'trajectory_to_evaluated_patch_byte_equal':None if not pd or gen_patch is None else pd.read_bytes()==gen_patch.encode(),
                 'prediction_to_evaluated_patch_byte_equal':None if not pred or not pd else pd.read_bytes()==pred['model_patch'].encode(),
                 'source_paths':{k:{'public_url':S+allowed[t,run,('trajs' if k.endswith(('.traj','.pred','.patch')) else 'logs'),k]['key'],'sha256':digest(p.read_bytes())} for k,p in meta.items()}}
            rec['runs'].append(out)
        allr.append(rec)
    runs=[r for t in allr for r in t['runs']]
    out={'lite_parquet_sha256':digest(f.read_bytes()),'source_reference':P['dataset'],'rows':allr,'counts':{'tasks':len(allr),'run_slots':len(runs),'trajectories_retrieved':sum(r['visible_trajectory_read'] for r in runs),
       'evaluator_raw_target_witnesses':sum(bool(r['native_evaluator_test_lines']) for r in runs),'prediction_patch_and_raw_witness':sum(bool(r['prediction_to_evaluated_patch_byte_equal'] and r['native_evaluator_test_lines']) for r in runs),
       'trajectory_exact_patch_and_raw_witness':sum(bool(r['trajectory_to_evaluated_patch_byte_equal'] and r['native_evaluator_test_lines']) for r in runs),
       'agent_visible_exact_named_executions_by_detector':sum(bool(r['native_agent_test_witnesses']) for r in runs)},
       'limits':'Tools are archival evidence only. A benchmark test name may refer to code changed by the official test patch. Local examples or baseline tests are not independent official evaluator receipts. Older monolithic eval logs can establish a recorded named outcome when no separately bound evaluated-patch bytes exist. Name/status detector covers explicit listed patterns, not every possible custom command. No unexplored task denominators or success rate inferred.'}
    (H/'audit.json').write_text(json.dumps(out,indent=2)+'\n');print(out['counts'])
if __name__=='__main__':main()
