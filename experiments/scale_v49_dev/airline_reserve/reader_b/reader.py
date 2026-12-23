"""Read only this shard's Q1 public events. The native record/path is checked against the sealed assignment."""
from pathlib import Path
from hashlib import sha256
import json,sys
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;EXP=BASE.parents[1];REG='444ae9ab3d85b6bb01d9995c5380bf7bd65ddfaa00eecf9ee5f6cfeff3fe40ba'
lock=(BASE/'registration.lock.json').read_bytes();assert sha256(lock).hexdigest()==REG
rb=(BASE/'assignments/reader_b.json').read_bytes();assert sha256(rb).hexdigest()==json.loads(lock)['files']['assignments/reader_b.json'];META=json.loads(rb);ROWS=META['rows'];assert {r['task'] for r in ROWS}=={'12_systematic','49_systematic','21_systematic'}
sys.path.insert(0,str(EXP/'scale_v21_dev/airline_prospective'));from query_source import archive,canonical_digest,read_messages,visible

def get(r):
    assert r in ROWS and r['role']=='Q1'
    q=r['query'];raw,doc,root,policy=archive(q['file']);assert len(raw)==q['archive_bytes'] and sha256(raw).hexdigest()==q['archive_sha256'];record=next(s for i,s in enumerate(doc.array(root['simulations'])) if i==q['position']);obj=doc.fields(record[0]);assert doc.scalar(obj['task_id'])==r['task'] and doc.scalar(obj['id'])==q['record_id'] and doc.scalar(obj['trial'])==q['trial'];events,errors=visible(read_messages(doc,raw,obj['messages']));assert not errors and canonical_digest(events)==q['visible_sha256'] and canonical_digest(policy)==r['policy_sha256']==q['policy_sha256'];return policy,[(f'e{i:03}',*e) for i,e in enumerate(events,1)]
