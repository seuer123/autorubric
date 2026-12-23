"""Pinned one-case Q reader. The JSON scanner skips non-whitelisted value spans."""
from pathlib import Path
from hashlib import sha256,sha1
from urllib.request import Request,urlopen
import ast,json,sys,base64
from urllib.error import URLError
D=Path(__file__).resolve().parent
H=lambda b:sha256(b).hexdigest()
assert H((D/'registration.lock.json').read_bytes())=='09a0398368213a9dd3c1377ec93b22e6693798b551e5692d2b11c9e1c6233854'
reg=json.loads((D/'registration.json').read_text())
assert H((D/'registration.json').read_bytes())==json.loads((D/'registration.lock.json').read_text())['files']['registration.json']
sys.path.insert(0,str(D.parents[2]/'scale_v2_dev/source_expansion'))
from project_json import Document
def fetched(path,blob):
    url=f'https://raw.githubusercontent.com/{reg["repo"]}/{reg["revision"]}/{path}'
    for address in [url, f'https://api.github.com/repos/{reg["repo"]}/git/blobs/{blob}',url]:
        try:
            with urlopen(Request(address,headers={'User-Agent':'inert-readonly-source-audit'}),timeout=8) as f:raw=f.read()
            if 'api.github.com/' in address:raw=base64.b64decode(json.loads(raw)['content'])
            break
        except (URLError,TimeoutError) as error:
            last_error=error
    else:raise last_error
    assert sha1(b'blob '+str(len(raw)).encode()+b'\x00'+raw).hexdigest()==blob
    return raw
def case():
    q=reg['roles']['Q1'];raw=fetched(q['path'],q['blob']);assert len(raw)==q['bytes']
    doc=Document(raw);top=doc.fields();row=doc.fields(top['row'][0])
    ids={k:doc.scalar(row[k]) for k in ('model','task','run')}
    assert ids['task']==42 and ids['run']==1 and ids['model'].replace('/','_')==q['model']
    return doc,top
def public_task():
    b=fetched('long_tasks.py',reg['source_for_public_prompt']['git_blob']);assert H(b)==reg['source_for_public_prompt']['sha256']
    tree=ast.parse(b);rhs=next(n.args[3] for n in ast.walk(tree) if isinstance(n,ast.Call) and n.lineno==reg['public_title']['line'] and isinstance(n.func,ast.Name) and n.func.id=='Task' and n.args[0].value==42)
    if isinstance(rhs,ast.Name):
        assert rhs.id=='ONBOARDING_PROMPT'
        assignment=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id==rhs.id for v in n.targets))
        rhs=assignment.value
    if isinstance(rhs,ast.BinOp):
        assert isinstance(rhs.op,ast.Add) and isinstance(rhs.left,ast.Constant) and isinstance(rhs.right,ast.Name) and rhs.right.id=='REPORT_FORMAT'
        # REPORT_FORMAT is separately recorded in the actual public user event.
        return rhs.left.value
    assert isinstance(rhs,ast.Constant) and isinstance(rhs.value,str)
    return rhs.value
def channels(doc,top):
    for i,span in enumerate(doc.array(top['messages'])):
        f=doc.fields(span[0]);role=doc.scalar(f['role'])
        if role not in ('user','assistant','tool'):continue
        out={'event':f'm{i:03d}','role':role}
        if 'content' in f:
            if doc.raw[f['content'][0]] in (123,91):raise ValueError('nonpublic structured content needs selective reader')
            out['content']=doc.scalar(f['content'])
        if 'tool_calls' in f and doc.raw[f['tool_calls'][0]]==91:
            calls=[]
            for span in doc.array(f['tool_calls']):
                c=doc.fields(span[0]);cf=doc.fields(c['function'][0]);calls.append({'id':doc.scalar(c['id']),'name':doc.scalar(cf['name']),'args':json.loads(doc.scalar(cf['arguments']))})
            out['calls']=calls
        if 'tool_call_id' in f:out['call_id']=doc.scalar(f['tool_call_id'])
        yield out
