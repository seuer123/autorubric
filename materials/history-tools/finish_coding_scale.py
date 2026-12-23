"""Internal queue watcher; does not retry or change any model job."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
scale=Path('/Users/wangxiangyuan/Desktop/autorubric/experiments/scale_v1')
work=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work')
run=scale/'runs/coding'
sys.path.insert(0,str(scale))
from study_io import validate_lock
sys.path.insert(0,str(scale/'coding'))
import fetch_official_results as refs
def status(msg):
    print(dt.datetime.now().isoformat(timespec='seconds'),msg,flush=True)
def alive(pid):
    try:
        os.kill(pid,0)
        return True
    except ProcessLookupError:
        return False
def read(p):
    return json.loads(p.read_text())
def main():
    generation=run/'generation.lock.json'
    while not generation.exists():
        if not alive(40191):
            if not generation.exists():
                raise RuntimeError('Original coding generation ended without its lock.')
        time.sleep(10)
    validate_lock(generation)
    idx=read(run/'gen_index.json')
    assert len(idx)==10 and all(set(x)==set(refs.ARMS) for x in idx.values())
    status('verified generation lock; starting scoring, workers=3')
    predictions=run/'predictions.lock.json'
    if not predictions.exists():
        env=dict(os.environ,SCALE_JOB_WORK=str(work/'scale-cli'))
        with (work/'coding-scale-scoring.log').open('a') as log:
            proc=subprocess.run([sys.executable,'-B',str(scale/'run_study.py'),'coding','score','--workers','3'],
                                cwd=scale,stdout=log,stderr=subprocess.STDOUT,env=env)
        if proc.returncode:
            raise RuntimeError('Coding scoring ended with rc '+str(proc.returncode)+'; inspect log and retained attempts.')
    validate_lock(predictions)
    pred_sha=hashlib.sha256(predictions.read_bytes()).hexdigest()
    slots,rows=refs.load_plan(scale,pred_sha)
    assert len(rows)==80 and len(slots)==20
    status('verified full 80 frozen predictions; retrieving official references')
    result=refs.run(scale,pred_sha)
    missing=[r for r in result['records'] if r['status']!='available']
    if missing:
        status('unavailable '+str([(m['task'],m['query'],m.get('reason')) for m in missing]))
    reference={(r['task'],r['query']):r for r in result['records']}
    output=[dict(domain='coding',task=r['task'],query=r['query'],arm=r['arm'],endpoint='function',state=r['state'],
                 reference=reference[r['task'],r['query']]['state'],evidence=r['evidence'],reason=r['reason']) for r in rows]
    payload={'prediction_lock_sha256':pred_sha,'reference_file':'unsealed/'+pred_sha+'/results.json' if not missing else None,
             'reference':'SWE-bench published exact-byte-matched functional test verdicts; missing kept as null','rows':output}
    refs.atomic_create(scale/'coding/analytical_rows.json',(json.dumps(payload,indent=2,ensure_ascii=False)+'\n').encode())
    status('rows '+str(len(output))+' reference coverage '+str(20-len(missing))+'/20')
    status(str(result['arms']))
    if missing:
        raise RuntimeError('At least one reference unavailable; examine recoverability without changing fixed grid.')
if __name__=='__main__':
    main()
