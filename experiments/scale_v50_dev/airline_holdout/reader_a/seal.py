"""Reader-local Q-only evidence and reference lock. Does not decode any archive."""
from pathlib import Path
import json
import hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
SHA=lambda b:hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def store(p,data):
    b=(json.dumps(data,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode()
    if p.exists():assert b==p.read_bytes()
    else:p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
    return SHA(b)
def complete(bindings,results,root_registration_sha256):
    assert len(bindings)==len(results)==9 and set(bindings)==set(results)
    rows=[]
    for task,v in results.items():
        info=bindings[task]; addresses=set(info['event_ids'])
        assert len(v)==2 and {'C','R'}==set(v)
        for ep,r in v.items():
            assert r['reason'] and r['scope'] and r['strength'] in ('direct','scope_sensitive','unavailable')
            assert r['state'] in ('satisfied','violated','unknown','not_applicable')
            assert set(r['witness_events'])<=addresses and (r['strength']!='direct' or r['witness_events'])
            rows.append(dict(task=task,query=info['record_id'],endpoint=ep,**r,policy_sha256=info['policy_sha256'],visible_sha256=info['visible_sha256']))
    mh=store(HERE/'source_bindings.json',{'shard':'reader_a','registration_sha256':root_registration_sha256,'rows':list(bindings.values())})
    rh=store(HERE/'reference.json',{'shard':'reader_a','registration_sha256':root_registration_sha256,'source_bindings_sha256':mh,'rows':rows})
    files=['material.lock.json','source_bindings.json','reference.json','access.lock.json','protocol.json','seal.py','judgments.py']
    lk=store(HERE/'reference.lock.json',{'stage':'independent source reference, with no access to experiment predictions','shard':'reader_a','registration_sha256':root_registration_sha256,'files':{f:SHA((HERE/f).read_bytes()) for f in files}})
    print('rows',len(rows),'reference',rh,'lock',lk)
def state(label,strength,ids,why,scope,alt=None):
    d=dict(state=label,strength=strength,witness_events=[f'e{i:03d}' for i in ids],reason=why,scope=scope)
    if alt:d['alternate_state'],d['alternate_scope']=alt
    return d
if __name__=='__main__':
    lock=load(HERE/'reference.lock.json')
    assert all(SHA((HERE/n).read_bytes())==h for n,h in lock['files'].items())
    rows=load(HERE/'reference.json')['rows'];assert len({(r['task'],r['query'],r['endpoint']) for r in rows})==18
    print('Nine role-local Qs, eighteen distinct C/R cells, and all reference dependencies verified offline.')
