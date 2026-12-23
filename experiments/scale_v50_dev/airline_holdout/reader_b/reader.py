"""Read only registered B Q1 outward events; never parse the hidden task or outcomes."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
EXP = BASE.parents[1]
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text())

def registered():
    pin=read(HERE/'allowed.json')
    lock=BASE/'registration.lock.json'
    assert digest(lock)==pin['registration_sha256']
    asn=BASE/'assignments/reader_b.json'
    assert digest(asn)==read(lock)['files']['assignments/reader_b.json']
    rows=read(asn)['rows']
    assert len(rows)==9 and {r['task'] for r in rows}==set(pin['allowed_tasks'])
    assert all(r['role']=='Q1' for r in rows)
    return rows

sys.path.insert(0,str(EXP/'scale_v21_dev/airline_prospective'))
from query_source import archive,canonical_digest,read_messages,visible

def get(task):
    r=next(r for r in registered() if r['task']==task)
    q=r['query']
    raw,doc,root,policy=archive(q['file'])
    assert len(raw)==q['archive_bytes'] and sha256(raw).hexdigest()==q['archive_sha256']
    src=next(span for i,span in enumerate(doc.array(root['simulations'])) if i==q['position'])
    obj=doc.fields(src[0])
    assert doc.scalar(obj['id'])==q['record_id'] and doc.scalar(obj['task_id'])==task and doc.scalar(obj['trial'])==q['trial']
    events,err=visible(read_messages(doc,raw,obj['messages']))
    assert not err and len(events)==q['events'] and canonical_digest(events)==q['visible_sha256']
    assert canonical_digest(policy)==r['policy_sha256']==q['policy_sha256']
    return r,policy,[(f'e{i:03}',*e) for i,e in enumerate(events,1)]
