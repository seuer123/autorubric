from pathlib import Path
import json, os, re, shlex, shutil, subprocess, sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from trajectory_pipeline import coding, protocol, merge
from trajectory_pipeline.client import Chat, Budget

root=Path(__file__).resolve().parent
environ={'PATH':os.environ['PATH'],'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_NOSYSTEM':'1',
         'GIT_AUTHOR_NAME':'QA','GIT_AUTHOR_EMAIL':'fixture@example.invalid',
         'GIT_COMMITTER_NAME':'QA','GIT_COMMITTER_EMAIL':'fixture@example.invalid'}
def run(where, argv, *, stdin=None, ok=0):
    p=subprocess.run(argv,cwd=where,input=stdin,capture_output=True,env=environ,timeout=12)
    if p.returncode != ok: raise ValueError((p.returncode,p.stderr[:140]))
    return p.stdout
def git(where,*args,stdin=None):
    return run(where,['git',*args],stdin=stdin)
tests='''import unittest
from settings import DEFAULT_RETRIES
class Defaults(unittest.TestCase):
    def test_count(self):
        self.assertEqual(3, DEFAULT_RETRIES)
'''
def check(where,code):
    return run(where,[sys.executable,'-B','-m','unittest','-q'],ok=code)

# Only literal read-only commands, unit tests on the numeric fixture, and
# replacing one numeric value are supported. No model text reaches a shell.
def limited(cmd):
    try: args=shlex.split(cmd)
    except ValueError: args=[]
    if args in (['ls'],['ls','-l'],['ls','-la']):
        return run(work,['ls','-la']),0
    if args and args[0]=='cat' and args[1:] and all(n in ('settings.py','test_settings.py') for n in args[1:]):
        return b''.join((work/n).read_bytes() for n in args[1:]),0
    if args in (['git','diff'],['git','diff','settings.py']):
        return git(work,'diff'),0
    if args==['git','status','--short']:
        return git(work,'status','--short'),0
    if len(args)>=3 and args[:3] in (['python','-m','unittest'],['python3','-m','unittest']):
        p=subprocess.run([sys.executable,'-B','-m','unittest'],cwd=work,capture_output=True,env=environ,timeout=12)
        return p.stderr,p.returncode
    if len(args)==4 and args[:2]==['sed','-i'] and args[-1]=='settings.py':
        change=re.fullmatch(r's/([^/]+)/([^/]+)/g?',args[2])
        if change:
            f=work/'settings.py'
            result=f.read_text().replace(change[1],change[2])
            if re.fullmatch(r'DEFAULT_RETRIES = [0-9]{1,3}\n',result):
                f.write_text(result)
                return b'',0
    return b'Unsupported fixture command. Use one of ls, cat settings.py, cat test_settings.py, sed -i with a literal substitution on settings.py, python3 -m unittest, git diff.',127

def dispatch(*args,timeout=60):
    if args[0] in ('run','rm'):return b'fixture'
    if args[0]=='inspect':return b'temporary-git-fixture'
    assert args[0]=='exec'
    if args[6]==coding._SETUP:
        return git(work,'show','-s','--format=%H%n%P%n%s','HEAD')+git(work,'write-tree')
    if args[6]==coding._ACTION:
        output,code=limited(args[-1])
        print('controlled command: exit',code,'bytes',len(output),flush=True)
        return output+b'\n'+str(code).encode()
    assert args[6]==coding._PATCH and args[-1]==tree
    git(work,'add','-A')
    return git(work,'diff','--cached','--binary','--no-ext-diff','--no-textconv',tree,'--')

with TemporaryDirectory(dir=root) as temp:
    base=Path(temp)/'initial'
    base.mkdir()
    git(base,'init','-q')
    (base/'settings.py').write_text('DEFAULT_RETRIES = 0\n')
    (base/'test_settings.py').write_text(tests)
    git(base,'add','-A')
    tree=git(base,'write-tree').decode().strip()
    commit=git(base,'commit-tree',tree,'-m','fixture').decode().strip()
    git(base,'update-ref','HEAD',commit)
    check(base,1)
    work=Path(temp)/'trial'
    shutil.copytree(base,work)
    task={'id':'demo__settings-1','goal':'Our client does not retry temporary failures. Correct DEFAULT_RETRIES in settings.py to match the project test. The QA environment accepts one command per turn: ls, cat settings.py, cat test_settings.py, sed -i with a literal substitution on settings.py, python3 -m unittest or git diff.','payload':{'repo':'demo/settings','base_commit':commit}}
    model=protocol.read(root/'qwen-qa-plan.json')['models']['qwen_local']
    conn=protocol.read(root/'qwen-qa-machine.json')['connections']['local']
    chat=Chat('qwen_local',model,conn,Budget(root,0),1024)
    job=dict(id='qa-code',seed=21,task_id=task['id'],study='local-test',model=model['model'],role='support',alias='qwen_local',repeat=1)
    with patch.object(coding,'_docker',side_effect=dispatch):
        study=SimpleNamespace(domain='coding',limits={'max_steps':10,'context_chars':60000})
        item=protocol.episode(study,task,job,{},chat,None)
    protocol.write(root/'qwen-coding-demo.json',item)
    diff=merge.trajectory(item)['steps'][-1]['content'].encode()
    print(item['status'],item['invalid_actions'],len(item['calls']),len(diff))
    replay=Path(temp)/'replay'
    shutil.copytree(base,replay)
    git(replay,'apply','--check','-',stdin=diff)
    git(replay,'apply','-',stdin=diff)
    check(replay,0)
    print('independent git apply and unit test passed')
