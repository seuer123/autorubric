"""Fetch exactly the registered public S inputs. Never evaluate code or archived actions."""
import ast
from hashlib import sha1,sha256
from io import StringIO
import json
import re
from pathlib import Path
import sys
import tokenize
from urllib.parse import quote
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[3]/'scale_v2_dev/source_expansion'))
from project_json import Document

PIN='33b41f03860c9eae6a7add798faa97cd7b8d49d9667502aa844fa52f596a9698'
h=lambda b:sha256(b).hexdigest()
def checked_plan():
    lock=(HERE/'scope.lock.json').read_bytes()
    assert h(lock)==PIN
    data=(HERE/'scope.json').read_bytes()
    assert h(data)==json.loads(lock)['files']['scope.json']
    plan=json.loads(data)
    assert h((HERE.parent/'registration.lock.json').read_bytes())==plan['parent_registration_sha256']
    for name,digest in json.loads((HERE.parent/'registration.lock.json').read_bytes())['files'].items():
        assert h((HERE.parent/name).read_bytes())==digest
    return plan

def download(plan,path,blob,limit,exact=False):
    url='https://raw.githubusercontent.com/'+plan['repo']+'/'+plan['revision']+'/'+quote(path,safe='/')
    with urlopen(Request(url,headers={'User-Agent':'passive-public-source-audit'}),timeout=20) as response:
        raw=response.read(limit+1)
    assert len(raw)<=limit and (not exact or len(raw)==limit)
    assert sha1(b'blob '+str(len(raw)).encode()+b'\x00'+raw).hexdigest()==blob
    return raw

def prompt(plan):
    binding=plan['public_prompt']
    raw=download(plan,'long_tasks.py',binding['git_blob'],200000)
    assert h(raw)==binding['sha256']
    # Start at registered Task(42,...). Stop at the comma after the public fourth argument.
    lines=raw.splitlines(keepends=True)
    tokens=tokenize.generate_tokens(StringIO(b''.join(lines[327:]).decode()).readline)
    fields=[];current=[];opened=False
    for tok in tokens:
        if not opened:
            if tok.string=='(':opened=True
        elif tok.string==',':
            fields.append(current); current=[]
            if len(fields)==4:break
        elif tok.type in (tokenize.STRING,tokenize.NUMBER):current.append(ast.literal_eval(tok.string))
        elif tok.type==tokenize.NAME:current.append(tok.string)
    assert fields[:3]==[[42],['long_job'],['Onboard a new customer']]
    assert fields[3]==['ONBOARDING_PROMPT']
    def literal(key):
        start=re.search(rb'^'+key.encode()+rb'\s*=\s*',raw,re.M)
        assert start
        strings=[]
        for tok in tokenize.generate_tokens(StringIO(raw[start.end():].decode()).readline):
            if tok.type==tokenize.NEWLINE:break
            if tok.type==tokenize.STRING:strings.append(ast.literal_eval(tok.string))
            elif tok.type==tokenize.NAME and key=='ONBOARDING_PROMPT' and tok.string=='REPORT_FORMAT':
                break  # Shared imported reporting suffix is outside the pinned public description object.
            elif tok.type==tokenize.NAME or tok.string not in ('(',')','+','\n','\r\n'):
                raise ValueError('Nonliteral public prompt')
        assert strings
        return ''.join(strings)
    return literal('ONBOARDING_PROMPT'),len(raw)

def decoded(doc,span):
    return json.loads(doc.raw[slice(*span)])

def native(plan,role):
    assert role in {'S1','S2','S3'}
    loc=plan['roles'][role]
    raw=download(plan,loc['path'],loc['blob'],loc['bytes'],True)
    doc=Document(raw); root=doc.fields(); row=doc.fields(root['row'][0])
    ids={k:doc.scalar(row[k]) for k in ('task','model','run') if k in row}
    public=[]
    for index,span in enumerate(doc.array(root['messages'])):
        fields=doc.fields(span[0]); actor=doc.scalar(fields['role'])
        if actor not in ('user','assistant','tool'):continue
        obj={'index':index,'role':actor}
        if 'content' in fields:
            sp=fields['content']
            if doc.raw[sp[0]]==91:
                pieces=[]
                for block in doc.array(sp):
                    parts=doc.fields(block[0])
                    kind=doc.scalar(parts['type']) if 'type' in parts else None
                    if kind in ('text','output_text','input_text','tool_use','tool_result'):
                        pieces.append({k:decoded(doc,parts[k]) for k in ('type','text','name','id','input','content','tool_use_id') if k in parts})
                obj['content']=pieces
            else:
                obj['content']=doc.scalar(sp)
        if 'tool_calls' in fields:
            calls=[]
            for span in doc.array(fields['tool_calls']):
                call=doc.fields(span[0]); func=doc.fields(call['function'][0])
                calls.append({'id':doc.scalar(call['id']),'function':{
                    k:doc.scalar(func[k]) for k in ('name','arguments')}})
            obj['tool_calls']=calls
        for k in ('tool_call_id','name'):
            if k in fields:obj[k]=doc.scalar(fields[k])
        public.append(obj)
    return public,ids,h(raw)
