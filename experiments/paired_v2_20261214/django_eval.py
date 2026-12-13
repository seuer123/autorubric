"""Run Django target regression tests on pinned sources under a local macOS sandbox."""
from prepare import *
import os,sys,subprocess,shutil,tempfile,tarfile,signal,time,resource
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from io import BytesIO
GIT=P/'build/django.git'
ENV=P/'dj'
OUT=P/'functional'
REF=OLD.parent/'reference_contrast_20261214/private/coding/official_reference.jsonl'
RX=re.compile(r'^([\w]+) \(([\w.]+)\)$')
HARNESS=r'''
import os,sys,runpy,unittest,json
root=os.path.dirname(os.getcwd())
sys.path[:0]=[os.getcwd(),root]
def record(kind):
    original=getattr(unittest.TextTestResult,kind)
    def report(self,test,*args,**kw):
        method=getattr(test,'_testMethodName','')
        cls=type(test)
        names=[str(test),test.id(),method+' ('+cls.__module__+'.'+cls.__qualname__+')']
        if test.shortDescription():names.append(test.shortDescription().strip().splitlines()[0])
        print('@@RESULT'+json.dumps([kind,names]),flush=True)
        return original(self,test,*args,**kw)
    setattr(unittest.TextTestResult,kind,report)
for name in ['addSuccess','addFailure','addError','addSkip','addUnexpectedSuccess','addExpectedFailure']:
    record(name)
_sub=unittest.TextTestResult.addSubTest
def sub(self,test,subtest,err):
    if err is not None:
        cls=type(test)
        names=[test.id(),test._testMethodName+' ('+cls.__module__+'.'+cls.__qualname__+')']
        if test.shortDescription():names.append(test.shortDescription().strip().splitlines()[0])
        print('@@RESULT'+json.dumps(['addFailure',names]),flush=True)
    return _sub(self,test,subtest,err)
unittest.TextTestResult.addSubTest=sub
sys.argv[0]='runtests.py'
runpy.run_path('runtests.py',run_name='__main__')
'''
def apply(root,patch,reverse=False,scope=None):
    cmd=['git','apply','--whitespace=nowarn']
    if reverse:cmd+=['--reverse']
    if scope:cmd+=['--include='+scope]
    result=subprocess.run(cmd,cwd=root,input=patch.encode(),env={'PATH':os.environ['PATH'],'GIT_CEILING_DIRECTORIES':str(root.parent)},capture_output=True)
    return result.returncode==0
def setup(folder,ref):
    raw=subprocess.check_output(['git','--git-dir='+str(GIT),'archive',ref['base_commit'],'django','tests','setup.py'])
    f=folder/'tree';f.mkdir()
    subprocess.run(['/usr/bin/tar','-xf','-','-C',str(f)],input=raw,check=True)
    # All three variants run from a Git archive with no repository metadata.
    ver=f/'django/utils/version.py'
    text=ver.read_text()
    assert text.count('def get_git_changeset():')==1
    ver.write_text(text.replace('def get_git_changeset():','def get_git_changeset():\n    return None'))
    if not apply(f,ref['test_patch']):raise ValueError('test_patch')
    return f
def modules(ref):
    f=ref['FAIL_TO_PASS'];p=ref['PASS_TO_PASS']
    names=[];unknown=[]
    for k in f:
        m=RX.fullmatch(k)
        if m:names.append(m[2]+'.'+m[1])
        else:unknown.append(k)
    if unknown:
        mods=[x[:-3].replace('/','.') for x in re.findall(r'^diff --git .* b/tests/(\S+\.py)$',ref['test_patch'],re.M)
              if 'test' in x.split('/')[-1]]
        names=[n for n in names if not any(n.startswith(m+'.') for m in mods)]+mods
    # Bounded deterministic regression sample, in addition to every listed target.
    pp=[(sha(k),k,RX.fullmatch(k)) for k in p if RX.fullmatch(k)]
    for _,k,m in sorted(pp)[:20]:
        name=m[2]+'.'+m[1]
        if not any(name.startswith(x+'.') for x in names):names.append(name)
    return list(dict.fromkeys(names))
def run(tree,targets,log):
    tmp=tree.parent/'tmp'
    if tmp.exists():shutil.rmtree(tmp)
    tmp.mkdir()
    binary=ENV/'bin/python'
    prefix=subprocess.check_output([binary,'-IB','-c','import sys; print(sys.base_prefix)'],text=True).strip()
    profile=f'''(version 1)(deny default)
    (allow sysctl-read)(allow mach-lookup (global-name "com.apple.system.logger"))
    (allow file-read-metadata)(allow file-map-executable)
    (allow file-read* (subpath "/System") (subpath "/usr") (subpath "/Library/Apple")
        (subpath "/private/etc") (subpath "/private/var/db/timezone") (subpath "/dev") (subpath "/private/var/db/oah")
        (subpath "{prefix}/lib") (literal "{binary.resolve()}") (subpath "{ENV}")
        (subpath "{tree}") (subpath "{tmp}"))
    (allow file-write* (subpath "{tmp}") (literal "/dev/null"))'''
    guard="""import ctypes,os,sys
lib=ctypes.CDLL('/usr/lib/libsandbox.1.dylib')
err=ctypes.c_char_p()
if lib.sandbox_init(sys.argv.pop(1).encode(),0,ctypes.byref(err)):
    raise RuntimeError(err.value)
try:
    open(sys.argv.pop(1),'rb').close()
except PermissionError:
    pass
else:
    raise RuntimeError('sandbox probe failed')
"""
    cmd=[str(binary),'-IB','-c',guard+HARNESS,profile,str(ROOT/'plan.csv'),'--settings=test_sqlite','--parallel','1','--verbosity','1',*targets]
    with log.open('wb') as lf:
        proc=subprocess.Popen(cmd,cwd=tree/'tests',env=dict(HOME=str(tmp),TMPDIR=str(tmp),LANG='en_US.UTF-8',PATH='/usr/bin:/bin'),
                              stdout=lf,stderr=subprocess.STDOUT,start_new_session=True)
        try:rc=proc.wait(timeout=85)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL);proc.wait();rc=-1
    data=log.read_text(errors='replace')
    hits=defaultdict(set)
    for line in data.splitlines():
        if '@@RESULT' not in line:continue
        try:kind,keys=json.loads(line.split('@@RESULT',1)[1])
        except Exception:continue
        for k in keys:hits[k].add(kind)
    return hits,rc
def evaluate(item):
    job,ref=item
    key=job['task'];folder=OUT/key;folder.mkdir(exist_ok=True,parents=True)
    dest=folder/'result.json'
    if dest.exists() and read(dest).get('version')==sha(Path(__file__).read_text()):return read(dest)
    patch=read(R/(job['query']+'.json'))['artifacts']['model_patch']
    f=list(ref['FAIL_TO_PASS']); pp=ref['PASS_TO_PASS']
    result=dict(task=key,query=job['query'],base=ref['base_commit'],nonempty=int(bool(patch.strip())),masked=int('[MASK_' in patch),targets=len(f),base_fails=0,gold_hits=0,model_hits=0,controls=0,regressions=0,status='unknown',reason='')
    result['reason']='masked_patch' if result['masked'] else ''
    if not result['masked']:
        try:
            with tempfile.TemporaryDirectory(dir=P/'build') as root:
                tree=setup(Path(root),ref)
                args=modules(ref)
                if not args:raise ValueError('target_names')
                base,bc=run(tree,args,folder/'base.log')
                if not apply(tree,ref['patch']):raise ValueError('apply_gold')
                gold,gc=run(tree,args,folder/'gold.log')
                failed=lambda v:bool(v & {'addFailure','addError'})
                ok=lambda v:v=={'addSuccess'}
                result['base_fails']=sum(failed(base[x]) for x in f)
                result['gold_hits']=sum(ok(gold[x]) for x in f)
                if (not f or not result['base_fails'] or result['gold_hits']!=len(f) or
                    not all(failed(base[x]) or ok(base[x]) for x in f)):
                    raise ValueError('control_mismatch')
                if not apply(tree,ref['patch'],True):raise ValueError('reverse_gold')
                if not patch.strip():
                    model=base
                elif not apply(tree,patch,scope='django/**'):
                    raise ValueError('apply_candidate')
                else:
                    model,mc=run(tree,args,folder/'candidate.log')
                result['model_hits']=sum(ok(model[x]) for x in f)
                checks=[x for x in pp if ok(base[x]) and ok(gold[x])]
                result['controls']=len(checks)
                result['regressions']=sum(failed(model[x]) for x in checks)
                if any(failed(model[x]) for x in f):
                    result.update(status='fail',reason='target_failure' if patch.strip() else 'no_change')
                elif result['model_hits']!=len(f):raise ValueError('candidate_missing')
                elif result['regressions']:result.update(status='fail',reason='regression')
                elif any(not ok(model[x]) for x in checks):raise ValueError('missing_control')
                else:result.update(status='pass',reason='tested')
        except ValueError as exc:result['reason']=str(exc)[:70]
    result['version']=sha(Path(__file__).read_text())
    save(dest,result)
    print(key,result['reason'],result['base_fails'],result['gold_hits'],result['model_hits'],flush=True)
    return result
if __name__=='__main__':
    refs={r['instance_id']:r for r in map(json.loads,REF.open())}
    jobs=[(r,refs[r['task']]) for r in table(ROOT/'plan.csv') if r['domain']=='coding']
    if len(sys.argv)>1:jobs=jobs[:int(sys.argv[1])]
    with ThreadPoolExecutor(2) as pool:rows=list(pool.map(evaluate,jobs))
    if len(rows)==84:write(ROOT/'django.csv',rows)
    print(Counter(r['reason'] for r in rows))
