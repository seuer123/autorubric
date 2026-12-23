"""Decode only nine explicitly registered user-visible Query message spans; no grades or Supports."""
from seal import *
import sys
from hashlib import sha1
EXP=ROOT.parents[1]
OLD=EXP/'scale_v21_dev'/'airline_prospective'
sys.path.insert(0,str(OLD))
from query_source import archive,read_messages,visible,canonical_digest
def registration():
    rel=load(HERE/'release.json')
    assert rel['reader']=='reader_a' and len(set(rel['tasks']))==9 and len(rel['registration_sha256'])==64
    return rel
def bind():
    release=registration();REG=release['registration_sha256'];TASKS=set(release['tasks'])
    rr=(ROOT/'registration.lock.json').read_bytes();assert SHA(rr)==REG
    a=ROOT/'assignments'/'reader_a.json';h=SHA(a.read_bytes())
    assert h==json.loads(rr)['files']['assignments/reader_a.json']
    j=load(a);assert j['reader']=='reader_a' and set(t['task'] for t in j['rows'])==TASKS and all(x['role']=='Q1' for x in j['rows'])
    return store(HERE/'access.lock.json',dict(root_registration_sha256=REG,assignment_sha256=h,protocol_sha256=SHA((HERE/'protocol.json').read_bytes()),reader_sha256=SHA(Path(__file__).read_bytes()),legacy_reader_sha256=SHA((OLD/'query_source.py').read_bytes()),allowed={r['task']:r['query']['record_id'] for r in j['rows']}))
def run():
    bind();REG=registration()['registration_sha256'];X={};B={}
    for r in load(ROOT/'assignments'/'reader_a.json')['rows']:
        t=r['task'];m=r['query'];raw,d,root,policy=archive(m['file']);assert len(raw)==m['archive_bytes'] and SHA(raw)==m['archive_sha256'] and sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==m['archive_git_blob']
        span=next(s for n,s in enumerate(d.array(root['simulations'])) if n==m['position']);rec=d.fields(span[0])
        assert d.scalar(rec['task_id'])==t and d.scalar(rec['id'])==m['record_id'] and d.scalar(rec['trial'])==m['trial']
        ev,errors=visible(read_messages(d,raw,rec['messages']));assert not errors and len(ev)==m['events'] and canonical_digest(ev)==m['visible_sha256'] and canonical_digest(policy)==m['policy_sha256']==r['policy_sha256']
        ids=[f'e{i:03d}' for i in range(1,len(ev)+1)];X[t]=list(zip(ids,ev));B[t]=dict(task=t,slot='Q1',record_id=m['record_id'],archive_sha256=m['archive_sha256'],archive_git_blob=m['archive_git_blob'],visible_sha256=m['visible_sha256'],policy_sha256=m['policy_sha256'],event_ids=ids,position=m['position'],trial=m['trial'],query_only_projected=True)
    store(HERE/'material_bindings.json',{'reader':'reader_a','registration_sha256':REG,'rows':list(B.values())})
    mh=store(HERE/'material.lock.json',{'reader':'reader_a','registration_sha256':REG,'files':{f:SHA((HERE/f).read_bytes()) for f in ('material_bindings.json','reader.py','release.json','protocol.json','access.lock.json')}})
    print('Q-only material',mh)
    return X,B,policy
