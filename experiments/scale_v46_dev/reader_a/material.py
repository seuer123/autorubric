"""Acquire the role-gated archives in RAM and persist only the frozen common scoring projection."""
from pathlib import Path
import gzip
import hashlib
import io
import json
import re
import sys
from urllib.parse import quote
from urllib.request import build_opener,Request,HTTPRedirectHandler
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
V44=ROOT.parent/'scale_v44_dev'
PROJECTION_SHA='4570e5f5c1946601f2a5cd6eafed511561ef388eeb5b961732dca8428b232b6f'
PROTOCOL_SHA='7589bc93f8b8480a4b83e817067960eb56419f8c89b1d420ac32fe8ac3a9f506'
def digest(b):return hashlib.sha256(b).hexdigest()
def store(p,b):
    if p.exists():assert p.read_bytes()==b
    else:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    return digest(b)
def dump(obj):return (json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
def read(p):return json.loads(p.read_bytes())
sys.path.insert(0,str(V44)); import archive_view as common
assert digest((V44/'archive_view.py').read_bytes())==PROJECTION_SHA and digest((HERE/'protocol.json').read_bytes())==PROTOCOL_SHA

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
def source(task,kind,loc):
    gate=read(HERE/'reader_gate.lock.json')
    assert digest((ROOT/'registration.lock.json').read_bytes())==gate['registration_sha256']
    assert digest((HERE/'allowlist.json').read_bytes())==gate['allowlist_sha256']
    assert digest((HERE/'material.py').read_bytes())==gate['material_sha256']
    exact=read(HERE/'allowlist.json')[task][kind]
    assert loc==exact
    repo=loc['repository'];rev=loc['revision'];path=loc['path'];size=loc['size'];blob=loc['blob']
    assert re.fullmatch(r'[a-z0-9][a-z0-9-]*',task) and re.fullmatch('[0-9a-f]{40}',rev) and re.fullmatch('[0-9a-f]{40}',blob)
    if kind=='prompt':
        assert repo=='TheAgentCompany/TheAgentCompany' and path==f'workspaces/tasks/{task}/task.md'
    else:
        assert kind=='query' and repo=='TheAgentCompany/experiments'
        assert re.fullmatch(r'evaluation/[^/]+/[^/]+/trajectories/traj_'+re.escape(task)+r'(?:-image)?\.json\.gz',path)
        assert '..' not in path.split('/')
    assert 0<size<=4_000_000
    uri=f'https://raw.githubusercontent.com/{repo}/{rev}/{quote(path,safe="/")}'
    with build_opener(NoRedirect()).open(Request(uri,headers={'User-Agent':'fixed-research-public-trace-view'}),timeout=25) as res:
        assert res.geturl()==uri
        compressed=res.read(size+1)
    assert size==len(compressed) and hashlib.sha1(f'blob {size}\0'.encode()+compressed).hexdigest()==blob
    if kind=='prompt':data=compressed;val=data.decode()
    else:
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:data=stream.read(8*1024*1024+1)
        assert len(data)<=8*1024*1024
        val=json.loads(data);assert isinstance(val,list)
    return val,dict(source_sha256=digest(compressed),source_bytes=size,git_blob=blob,decoded_sha256=digest(data),decoded_bytes=len(data))
def acquire(item):
    task,locs=item;slot=locs['slot']
    p,pb=source(task,'prompt',locs['prompt']);q,qb=source(task,'query',locs['query'])
    packet=common.project(task,slot,p,q);out=common.compact(packet)
    assert len(out)<=56_000
    native,anchors=common.native_rows(q,p)
    projected=packet['view']['events']
    assert [r[0] for r in projected]==[r[0] for r in native]
    path=HERE/'packets'/f'{task}-{slot}.json'
    matches={r[2].get('for'):r[0] for r in native if r[1]=='tool' and r[2].get('for')}
    binds=dict(task=task,slot=slot,packet=str(path.relative_to(ROOT)),packet_sha256=store(path,out),compact_bytes=len(out),event_count=len(q),clipped_payloads=packet['protocol']['clipped_payloads'],objective_sha256=packet['normalized_prompt_sha256'],objective_receipts=anchors,
               source_git_blob=qb['git_blob'],source_sha256=qb['source_sha256'],source_role=locs["query"].get("source_role",slot),query=slot,prompt_git_blob=pb['git_blob'],prompt_source=pb,trace_source=qb,
               native_tool_receipt_pairs=matches,action_kinds=[e['action'] for e in q if 'action' in e],clipped_ids=[r[0] for r in projected if r[2].get('partial') or r[2].get('omitted_bytes')],finish_ids=[r[0] for r in native if r[1]=='assistant' and r[2]['kind']=='finish'])
    # Native rows contain explicitly whitelisted public fields only. Do not retain the raw event dictionaries.
    return task,(p,native,binds)

def bind(expected):
    src=(ROOT/'registration.lock.json').read_bytes()
    assert re.fullmatch(r'[0-9a-f]{64}',expected) and digest(src)==expected
    reg=(ROOT/'registration.json').read_bytes()
    assert digest(reg)==json.loads(src)['files']['registration.json']
    obj={}
    for t in json.loads(reg)['tasks']:
        slots=[s for s,r in t['query_assignment'].items() if r=='reader_a'];assert len(slots)==1
        s=slots[0];assert s in ('Q1','Q2')
        obj[t['task']]=dict(slot=s,query=t['queries'][s],prompt=t['prompt'])
    assert len(obj)==10 and [a['slot'] for a in obj.values()].count('Q1')==5
    h=store(HERE/'allowlist.json',dump(obj))
    return store(HERE/'reader_gate.lock.json',dump(dict(registration_sha256=expected,registration_object_sha256=digest(reg),
               allowlist_sha256=h,projection_sha256=PROJECTION_SHA,protocol_sha256=PROTOCOL_SHA,material_sha256=digest(Path(__file__).read_bytes()))))
def acquire_all():
    from concurrent.futures import ThreadPoolExecutor
    obj=read(HERE/'allowlist.json')
    def task(item):
        for attempt in range(2):
            try:return acquire(item)
            except (OSError,TimeoutError) as x:
                if attempt==0:continue
                return item[0],(None,[],dict(task=item[0],query=item[1]['slot'],slot=item[1]['slot'],technical_missing=type(x).__name__))
            except (ValueError,AssertionError,KeyError) as x:
                return item[0],(None,[],dict(task=item[0],query=item[1]['slot'],slot=item[1]['slot'],technical_missing=type(x).__name__+': '+str(x)[:130]))
    with ThreadPoolExecutor(5) as ex: results=dict(ex.map(task,obj.items()))
    rows=[r[2] for r in results.values()]
    mh=store(HERE/'manifest.json',dump(dict(reader='reader_a',rows=rows)))
    files=['reader_a/'+name for name in ('material.py','protocol.json','allowlist.json','reader_gate.lock.json','manifest.json')]
    files.extend(r['packet'] for r in rows if 'packet' in r)
    store(HERE/'material.lock.json',dump(dict(shard='reader_a',stage='independent source materials only',registration_sha256=read(HERE/'reader_gate.lock.json')['registration_sha256'],files={f:digest((ROOT/f).read_bytes()) for f in files})))
    return results
