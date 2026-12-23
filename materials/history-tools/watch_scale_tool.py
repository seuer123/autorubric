"""Start one tool scoring job after the fully validated generation lock is published."""
from pathlib import Path
import subprocess
import os,time,sys
root=Path('/Users/wangxiangyuan/Desktop/autorubric')
work=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work')
run=root/'experiments/scale_v1/runs/tool'
while not (run/'generation.lock.json').is_file():
    time.sleep(4)
env=dict(os.environ,SCALE_JOB_WORK=str(work/'scale-cli'))
with (work/'tool-scale-scoring.log').open('x') as out:
    result=subprocess.run([sys.executable,'-B','experiments/scale_v1/tool/score_adapter.py','--workers','3'],cwd=root,env=env,stdout=out,stderr=subprocess.STDOUT)
    if result.returncode:
        raise SystemExit(result.returncode)
    result=subprocess.run([sys.executable,'-B','experiments/scale_v1/tool/join_scores.py'],cwd=root,env=env,stdout=out,stderr=subprocess.STDOUT)
    raise SystemExit(result.returncode)
