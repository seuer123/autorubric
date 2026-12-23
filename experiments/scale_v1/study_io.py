"""Materialize a single task or an independent query without hidden outcomes."""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import re

BASE = Path(__file__).resolve().parent
ARMS = ('random','coverage','contrast_direct','contrast_scoped')
STATES = ('satisfied','violated','unknown','not_applicable')
def load(p): return json.loads(Path(p).read_bytes())
def packed(obj): return json.dumps(obj,ensure_ascii=False,separators=(',',':'))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(obj): return hashlib.sha256(packed(obj).encode()).hexdigest()
def save(path,obj, *, immutable=True):
    path=Path(path)
    raw=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists() and immutable:
        if path.read_bytes()!=raw: raise ValueError(f"Frozen artifact differs: {path}")
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(raw);tmp=f.name
    os.replace(tmp,path)

def lock(path,stage,paths):
    files={str(p.relative_to(BASE)):sha(p) for p in sorted(set(paths))}
    save(path,dict(stage=stage,files=files))

def validate_lock(path):
    for f,h in load(path)['files'].items():
        if sha(BASE/f)!=h:raise ValueError('Hash mismatch '+f)

def task_ids(domain):
    index=load(BASE/domain/'development.json')
    if isinstance(index,list):
        return [t if isinstance(t,str) else t['task_id'] for t in index]
    return [t['task_id'] if isinstance(t,dict) else t for t in index['tasks']]

def materials(domain,task, *, query=False):
    root=BASE/domain
    if domain!='coding':
        return load(root/('scoring' if query else 'generation')/(task+'.json'))
    folder=root/'tasks'/task
    issue=load(folder/'issue.json')
    name='queries' if query else 'support_pool'
    data={'task_id':task,'objective':issue['problem_statement'],
          'policy':[{'id':'issue','text':issue['problem_statement']}],
          'endpoints':{'function':'Does the final submitted change satisfy the issue and preserve existing behavior required by the public benchmark? No repair delivered at the end is a failure.'}}
    records=load(folder/('query_manifest.json' if query else 'pool.json'))['queries' if query else 'candidates']
    data[name]=[]
    for r in records:
        trace=load(root/r['path'])
        data[name].append({'trajectory_id':r['id'],'events':trace['events'],'submitted_patch':trace.get('submitted_patch','')})
    return data

def limits(text, size):
    if len(text)<=size:return text
    edge=(size-42)//2
    return text[:edge]+' [VISIBLE EXCERPT: middle omitted] '+text[-edge:]

def projection(trace,domain, *, query=False):
    # Fair, event-ordered observable excerpts. No event is dropped. Long web
    # observations use textual changes; full allowlisted logs stay in the archive.
    events=[]
    prev=set()
    data=trace['events']
    per_event=max(150,min(4500,(65000 if query else 28000)//max(len(data),1)))
    for e in data:
        eid=e.get('id') or e.get('event_id')
        role=e.get('role') or e.get('kind')
        body={k:v for k,v in e.items() if k not in ('id','event_id','source_message','role','kind')}
        if domain=='web' and role=='tool':
            obs=body.get('text','').splitlines()
            norm=[re.sub(r'^\s*\[\d+\]\s*','',s).strip() for s in obs]
            delta=[line for line,s in zip(obs,norm) if s and s not in prev]
            prev=set(norm)
            text='\n'.join(obs[:2]+delta)
        elif len(body)==1 and 'text' in body:
            text=body['text']
        else:text=packed(body)
        events.append([eid,role,limits(str(text),per_event)])
    result={'id':trace['trajectory_id'],'events':events}
    if 'submitted_patch' in trace:result['submitted_patch']=limits(trace['submitted_patch'],12000)
    return result

def web_actions(trace):
    for e in trace['events']:
        if e.get('role')=='assistant':
            act=e.get('text','')
            yield dict(e,role='web_step',action=act)
        else:yield e
