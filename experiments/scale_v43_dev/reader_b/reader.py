"""Exact read-only TAC task/Query acquisition. No evaluator calls or role fallback."""
import gzip
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.request import build_opener,HTTPRedirectHandler,Request
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
ROLES=('prompt','Q1')
LIMIT_COMPRESSED=5_000_000
LIMIT_DECODED=36_000_000

def digest(b):return hashlib.sha256(b).hexdigest()
def emit(path,value):
    binary=(json.dumps(value,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode()
    if path.exists():
        assert path.read_bytes()==binary
    else:
        with path.open('xb') as out:out.write(binary)
def read_json(path):return json.loads(path.read_bytes())
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def one(role, item, task):
    assert role in ROLES
    repo='TheAgentCompany/'+('TheAgentCompany' if role=='prompt' else 'experiments')
    assert item['repository']==repo and re.fullmatch('[a-f0-9]{40}',item['revision']) and re.fullmatch('[a-f0-9]{40}',item['blob'])
    assert re.fullmatch('[a-z0-9_-]+',task)
    if role=='prompt': assert item['path']==f'workspaces/tasks/{task}/task.md'
    else:
        assert item['path']==f'evaluation/1.0.0/{item["submission"]}/trajectories/traj_{task}-image.json.gz' and item['provider'] in ('OpenAI','Anthropic','Google','Meta')
    assert 0<item['size']<=LIMIT_COMPRESSED
    url=f'https://raw.githubusercontent.com/{repo}/{item["revision"]}/'+quote(item['path'],safe='/')
    with build_opener(NoRedirect()).open(Request(url,headers={'User-Agent':'bounded-office-source-reader'}),timeout=22) as f:
        assert f.geturl()==url
        raw=f.read(item['size']+1)
    assert len(raw)==item['size'] and hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==item['blob']
    if role=='Q1':
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream: extracted=stream.read(LIMIT_DECODED+1)
        assert len(extracted)<=LIMIT_DECODED
        data=json.loads(extracted)
        assert isinstance(data,list)
    else:
        extracted=raw;data=raw.decode()
    proof={'path':item['path'],'git_blob':item['blob'],'revision':item['revision'],'source_bytes':len(raw),'source_sha256':digest(raw),'decoded_bytes':len(extracted),'decoded_sha256':digest(extracted)}
    return data,proof

def bind(events):
    ids=[e['id'] for e in events]
    assert all(type(i) is int for i in ids) and ids==sorted(set(ids))
    action={e['id']:e['action'] for e in events if 'action' in e}
    pairing=[]
    for e in events:
        if 'observation' not in e:continue
        c=e.get('cause')
        assert type(c) is int and c in action and c<e['id']
        pairing.append({'call':c,'receipt':e['id'],'operation':action[c],'native_receipt':e['observation']})
    return {'native_event_ids':ids,'missing_addresses_inside_capture':sorted(set(range(min(ids),max(ids)+1))-set(ids)),'call_to_receipt':pairing,
            'last_event_kind':events[-1].get('action',events[-1].get('observation')),'last_event_id':ids[-1]}

def release(expected):
    path=ROOT/'registration.lock.json'
    raw=path.read_bytes();assert re.fullmatch('[a-f0-9]{64}',expected) and digest(raw)==expected
    link=json.loads(raw);m=(ROOT/'manifest.json').read_bytes();assert digest(m)==link['files']['manifest.json'];j=json.loads(m);which=j['task_partition']['reader_b']
    by_id={r['task']:r for r in j['tasks']}
    assert len(which)==len(set(which)) and all(by_id[t]['reader']=='reader_b' for t in which)
    data={}
    for t in which:
        r=by_id[t]
        slots={'prompt':r['prompt'],'Q1':r['roles']['Q1']}
        data[t]={'allowed':{k:{n:v for n,v in x.items() if n in ('provider','submission','repository','revision','path','blob','size')} for k,x in slots.items()},'family':r['family']}
    return data
