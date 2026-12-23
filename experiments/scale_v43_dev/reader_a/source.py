"""Only two Git blobs per task in this reader's sealed allowlist. Source text stays in RAM."""
import gzip
import hashlib
import json
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from io import BytesIO
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEX40 = re.compile('[0-9a-f]{40}')
sha = lambda b: hashlib.sha256(b).hexdigest()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Fixed public source may not redirect')

def read_pinned(loc, role, task):
    repo=loc['repository']; path=loc['path']; rev=loc['revision']; blob=loc['blob']; n=loc['size']
    assert HEX40.fullmatch(rev) and HEX40.fullmatch(blob) and type(n) is int and n>0
    if role=='prompt':
        assert repo=='TheAgentCompany/TheAgentCompany' and path==f'workspaces/tasks/{task}/task.md'
    else:
        assert role=='Q1' and repo=='TheAgentCompany/experiments'
        assert re.fullmatch(r'evaluation/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+/trajectories/traj_'+re.escape(task)+r'(?:-image)?\.json\.gz',path)
    url=f'https://raw.githubusercontent.com/{repo}/{rev}/{urllib.parse.quote(path,safe="/")}'
    with urllib.request.build_opener(NoRedirect).open(url,timeout=24) as resp:
        assert resp.geturl()==url
        block=resp.read(n+1)
    assert len(block)==n
    native=hashlib.sha1(f'blob {n}\0'.encode()+block).hexdigest()
    assert native==blob
    if role=='Q1':
        with gzip.GzipFile(fileobj=BytesIO(block)) as stream:
            unz=stream.read(160*1024*1024+1)
        assert len(unz)<=160*1024*1024
        body=json.loads(unz)
        assert isinstance(body,list)
    else:
        unz=block; body=block.decode('utf-8')
    return body,dict(blob=native,compressed_or_original_bytes=n,source_sha256=sha(block),decoded_bytes=len(unz),decoded_sha256=sha(unz))

def load(task):
    lock=json.loads((HERE/'reader_gate.lock.json').read_bytes())
    assert sha((HERE/'allowlist.json').read_bytes())==lock['allowlist_sha256']
    assert sha((HERE/'protocol.json').read_bytes())==lock['reader_protocol_sha256']
    assert sha((HERE/'source.py').read_bytes())==lock['reader_implementation_sha256']
    a=json.loads((HERE/'allowlist.json').read_bytes())
    assert sha((HERE.parent/a['registration_filename']).read_bytes())==a['registration_sha256']==lock['registration_sha256']
    assert task in a['objects'] and set(a['objects'][task])=={'prompt','Q1'}
    p,pbind=read_pinned(a['objects'][task]['prompt'],'prompt',task)
    q,qbind=read_pinned(a['objects'][task]['Q1'],'Q1',task)
    ids=[v['id'] for v in q]; assert len(set(ids))==len(ids)
    return p,q,dict(prompt=pbind,Q1=qbind)

def simplify(s):
    return '\n'.join(x.rstrip() for x in s.strip().splitlines())

def source_inventory(prompt,events,binding):
    users=[e for e in events if e.get('source')=='user']
    needle=simplify(prompt); evidence=[]
    for e in events:
        if 'observation' not in e and e.get('source')!='user':continue
        body=e.get('content',e.get('args',{}).get('content',''))
        if not isinstance(body,str):continue
        no_numbers=re.sub(r'(?m)^[ \t]*\d+\t','',body)
        if needle in simplify(no_numbers):evidence.append(e['id'])
    times=[datetime.fromisoformat(x['timestamp']) for x in events if x.get('timestamp')]
    by_id={x['id']:x for x in events}
    pairs=[]
    unlinked=[]
    for e in events:
        if 'observation' not in e:continue
        cause=e.get('cause')
        if cause in by_id and 'action' in by_id[cause] and cause<e['id']: pairs.append([cause,e['id']])
        else:unlinked.append(e['id'])
    return dict(source=binding,event_ids=[x['id'] for x in events],first_request_id=users[0]['id'] if users else None,
                matched_public_prompt_event_ids=evidence, linked_action_receipts=pairs,unlinked_observations=unlinked,
                source_time_ordered=times==sorted(times),first_native_clock=times[0].isoformat() if times else None,
                last_native_clock=times[-1].isoformat() if times else None,
                action_types=dict(Counter(e['action'] for e in events if 'action'in e)))
