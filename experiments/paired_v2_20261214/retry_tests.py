"""Retry unresolved harness controls in a second fixed Python, without looking at predictions."""
import ast
import django_eval as dj
from django_eval import P,ROOT,REF,read,table,write,sha,save,re,Path,json,time,Counter
original_setup=dj.setup
tree=None

def setup(folder,ref):
    global tree
    tree=original_setup(folder,ref)
    return tree

def resolve(ref):
    def name(k):
        m=dj.RX.fullmatch(k)
        if not m:return None
        return m[2] if m[2].endswith('.'+m[1]) else m[2]+'.'+m[1]
    names=[]
    descriptions={}
    for path in re.findall(r'^diff --git .* b/tests/(\S+\.py)$',ref['test_patch'],re.M):
        file=tree/'tests'/path
        if not file.is_file():continue
        try:module=ast.parse(file.read_bytes())
        except SyntaxError:continue
        for cls in module.body:
            if not isinstance(cls,ast.ClassDef):continue
            for fn in cls.body:
                if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
                doc=ast.get_docstring(fn)
                if doc and fn.name.startswith('test'):
                    descriptions.setdefault(doc.strip().splitlines()[0],[]).append(
                        path[:-3].replace('/','.')+'.'+cls.name+'.'+fn.name)
    for k in ref['FAIL_TO_PASS']:
        if name(k):names.append(name(k))
        else:names.extend(descriptions.get(k,[]))
    names.extend(name(k) for k in sorted([k for k in ref['PASS_TO_PASS'] if name(k)],key=sha)[:20])
    return list(dict.fromkeys(names))

def main(wait):
    dj.OUT=P/'retry'
    dj.ENV=P/'dj39'
    dj.setup=setup
    dj.modules=resolve
    refs={r['instance_id']:r for r in map(json.loads,REF.open())}
    jobs=[r for r in table(ROOT/'plan.csv') if r['domain']=='coding']
    final=[]
    for j in jobs:
        p=P/'functional'/j['task']/'result.json'
        while wait and not p.is_file():time.sleep(5)
        if not p.is_file():continue
        orig=read(p)
        r=orig.copy()
        if orig['status']=='unknown' and not orig['masked']:
            attempt=dj.evaluate((j,refs[j['task']]))
            if attempt['status']!='unknown':r=attempt.copy()
            r['retry_reason']=attempt['reason']
        else:r['retry_reason']=''
        r['used_retry']=int(r['status']!=orig['status'])
        r['initial_reason']=orig['reason']
        save(P/'verified'/j['task']/'result.json',r)
        final.append(r)
    print(Counter(r['reason'] for r in final))
    if len(final)==84:write(ROOT/'django_final.csv',final)
if __name__=='__main__':
    import sys
    main('--wait' in sys.argv)
