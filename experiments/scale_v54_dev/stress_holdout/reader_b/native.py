"""Read only enrolled Qs, after validating a separate B authorization pin."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from datetime import date
import base64,importlib.util,json,re,sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
EXP=BASE.parents[1]
def h(data):return sha256(data).hexdigest()
def load(path):return json.loads(path.read_bytes())
def canon(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
P=module('prior_safe_projection',EXP/'scale_v52_dev/crm_intake/reader_b/native.py')
Document=P.Document

def pinned():
    pin=load(HERE/'allowed.json');lock=BASE/'registration.lock.json';a=BASE/'assignments/reader_b.json'
    assert h(lock.read_bytes())==pin['registration_sha256'] and h(a.read_bytes())==pin['assignment_sha256']==load(lock)['files']['assignments/reader_b.json']
    rows=load(a);assert sorted(x['task'] for x in rows['rows'])==pin['tasks']
    return rows

@lru_cache(maxsize=9)
def role(task):
    a=pinned();r=next(x for x in a['rows'] if x['task']==task);assert r['slot']=='Q1';q=r['source']
    raw=P.fixed_get({**q,'repo':a['repo'],'revision':a['revision']});doc=Document(raw);top=doc.fields()
    row=doc.fields(top['row'][0]);assert (doc.scalar(row['task']),doc.scalar(row['model']).replace('/','_'),doc.scalar(row['run']))==(task,q['model'],q['run'])
    es=P.visible(doc,top['messages']);f=doc.scalar(top['final_reply'])
    # Match only the exact originally documented two-line date header.
    first=next(doc.array(top['messages']));head=doc.fields(first[0]);assert doc.scalar(head['role'])=='system'
    l,b=head['content'];prefix_signature=raw[l:l+192]
    m=re.match(rb'"[^"\\]{1,120}\\nToday is ([0-9]{4}-[0-9]{2}-[0-9]{2}) \(([A-Za-z]+)\)\.\\n',prefix_signature)
    assert m is not None and h(m.group().split(b'\\nToday is ')[0])==load(HERE/'allowed.json')['date_prefix_signature_sha256']
    dt=date.fromisoformat(m[1].decode());assert m[2].decode()==dt.strftime('%A')
    binding={'source_git_blob':q['blob'],'source_bytes':len(raw),'source_sha256':h(raw),'source_revision':a['revision'],'date':str(dt),'clock_header_fragment_sha256':h(m[0]),'recorded_snapshot_available':all(k in top for k in ['before','after']),'public_visible_sha256':h(canon(es))}
    return binding,es,f,doc,top

def encode(name,obj):
    p=HERE/name;b=(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if p.exists() or '--verify' in sys.argv:assert p.read_bytes()==b,name
    else:p.write_bytes(b)
    return h(b)
def materials(task):
    b,es,final,_,_=role(task);calls=[(e['id'],j,c) for e in es for j,c in enumerate(e.get('calls',[]),1)];hits={e['receipt_for']:e['id'] for e in es if 'receipt_for' in e}
    assert len({c['call_id'] for _,_,c in calls})==len(calls) and set(hits)<=set(c['call_id'] for _,_,c in calls)
    return dict(task=task,role='Q1',**b,public_user_sha256=[h(e['text'].encode()) for e in es if e['role']=='user'],public_user_events=[e['id'] for e in es if e['role']=='user'],public_event_sha256={e['id']:h(canon(e)) for e in es},call_receipts=[{'call':i,'n':j,'operation':c['name'],'receipt':hits.get(c['call_id'])} for i,j,c in calls],final_reply_sha256=h(final.encode()) if isinstance(final,str) else None,last_assistant_equals_final=es[-1].get('text')==final)
if __name__=='__main__':
    pin=load(HERE/'allowed.json')
    with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(materials,pin['tasks']))
    mh=encode('materials.json',{'registration_sha256':pin['registration_sha256'],'rows':rows})
    print(encode('materials.lock.json',{'registration_sha256':pin['registration_sha256'],'files':{n:h((HERE/n).read_bytes()) for n in ['materials.json','allowed.json','native.py']},'prior_projector_sha256':h((EXP/'scale_v52_dev/crm_intake/reader_b/native.py').read_bytes())}))
