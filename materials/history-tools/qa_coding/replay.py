"""Temporary Git/patch test. No model commands and no real Docker. Run with PYTHONPATH=. from project root."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from trajectory_pipeline import coding, protocol, merge

root = Path(__file__).resolve().parent
environment = {'PATH':os.environ['PATH'],'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_NOSYSTEM':'1',
               'GIT_AUTHOR_NAME':'Test','GIT_AUTHOR_EMAIL':'fixture@example.invalid',
               'GIT_COMMITTER_NAME':'Test','GIT_COMMITTER_EMAIL':'fixture@example.invalid'}
def run(where, argv, *, stdin=None, code=0):
    res = subprocess.run(argv, cwd=where, input=stdin, capture_output=True, env=environment,timeout=15)
    assert res.returncode == code,(res.returncode, res.stdout[:120],res.stderr[-300:])
    return res.stdout

def git(where,*args,stdin=None):
    return run(where,['git',*args],stdin=stdin)

def check(work, code):
    run(work,[sys.executable, '-B','-m','unittest','-q','test_add'],code=code)

old = 'def add(a,b):\n    return a-b\n'
new = 'def add(a,b):\n    return a+b\n'
test = 'import unittest\nclass Test(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(8, __import__("example").add(5,3))\n'
verbose = """python3 -B -c 'print("A"*1300000 + "ASSERTIONS_FAILED")' >&2
exit 42"""
repair = """python3 -B -c 'from pathlib import Path; f=Path("example.py"); f.write_text(f.read_text().replace("a-b","a+b")); Path("extra.txt").write_text("新增内容")'"""
unit = 'python3 -B -m unittest -q test_add'
actions = [{'action':'bash','command':cmd} for cmd in [unit,verbose,repair,unit]]
actions.append({'action':'finish','summary':'fixed; unittest passes.'})
class Fixed:
    def __init__(self):
        self.calls=[]
    def complete(self,messages,job,seed):
        idx = len(self.calls)
        self.calls.append({'model':'fixed'})
        return json.dumps(actions[idx])
# Dispatch exclusively the three hardcoded, locally-owned fixture commands.
def dispatcher(*args,timeout=60):
    call=args[0]
    if call in ('run','rm'):
        return b'id'
    if call=='inspect':
        return b'local-fixture'
    assert call=='exec'
    script = args[6]
    if script==coding._SETUP:
        script=script.replace('source /opt/miniconda3/bin/activate testbed','true').replace('git config --global --add safe.directory /testbed','true')
    elif script==coding._ACTION:
        assert args[-1] in [verbose,repair,unit]
        script=script.replace('source /opt/miniconda3/bin/activate testbed','true').replace('timeout --kill-after=5 "$1" ','').replace('/opt/miniconda3/bin/python ',sys.executable+' ')
    else:
        assert script==coding._PATCH
    return run(work,['/bin/bash','-c',script,*args[7:]])

with TemporaryDirectory(dir=root) as td:
    base=Path(td)/'baseline'
    base.mkdir()
    git(base,'init','-q')
    (base/'example.py').write_text(old)
    (base/'test_add.py').write_text(test)
    git(base,'add','-A')
    tree=git(base,'write-tree').decode().strip()
    # Disposable fixture only, no commit made to the user's working project.
    commit=git(base,'commit-tree',tree,'-m','fixture').decode().strip()
    git(base,'update-ref','HEAD',commit)
    (base/'untouched.txt').write_text('pre-existing untracked data')
    check(base,1)
    task = {'id':'sample__example-10','goal':'Fix the adder','payload':{'repo':'sample/example','base_commit':commit}}
    job = dict(id='qa', seed=1, task_id=task['id'], study='test', model='fixed', role='support', alias='demo', repeat=1)
    outputs = []
    for limit in [3,5]:
        work = Path(td)/f'run-{limit}'
        shutil.copytree(base, work)
        with patch.object(coding, '_docker',side_effect=dispatcher):
            study=SimpleNamespace(domain='coding',limits={'max_steps':limit,'context_chars':60000})
            result=protocol.episode(study,task,job,{'max_output_chars':175},Fixed(),None)
        assert result['status']==('step_limit' if limit==3 else 'finished')
        assert 'Exit code: 1\n' in result['steps'][2]['content']
        large=result['steps'][4]['content']
        assert 'Exit code: 42\n' in large and large.endswith('ASSERTIONS_FAILED\n')
        assert '1 MiB' in large
        if limit==5:
            assert result['steps'][8]['content'].startswith('Exit code: 0')
            assert result['steps'][10]['content']=='Submission recorded.'
        visible=merge.trajectory(result)
        assert visible['steps'][-1]['tool_name']=='final_patch'
        diff=visible['steps'][-1]['content'].encode('utf-8')
        assert b'untouched.txt' not in diff and b'example.py' in diff and b'extra.txt' in diff
        assert diff==result['artifacts']['model_patch'].encode()
        replay=Path(td)/f'replay-{limit}'
        shutil.copytree(base,replay)
        check(replay,1)
        git(replay,'apply','--check','-',stdin=diff)
        git(replay,'apply','-',stdin=diff)
        assert (replay/'example.py').read_text()==new and (replay/'extra.txt').read_text()=='新增内容'
        run(replay,[sys.executable,'-B','-m','compileall','-q','example.py'])
        check(replay,0)
        assert git(base,'status','--porcelain').decode()=='?? untouched.txt\n'
        outputs.append(dict(end=result['status'],steps=len(result['steps']),sha256=hashlib.sha256(diff).hexdigest(),
                            expected_failure_before=True,patch_check=True,compile=True,test_after='pass',large_tail=large[-18:]))
    assert outputs[0]['sha256']==outputs[1]['sha256']
    print(json.dumps(outputs))
