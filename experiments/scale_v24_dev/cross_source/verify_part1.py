"""Rebuild only six registered first-shard Query roles without any other role contents."""
import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,'/tmp/snorkel-v15-duckdb')
from query_reader import HERE,airline,shopping
def sha(data):return hashlib.sha256(data).hexdigest()
for group in ('airline','shopping'):
    p=HERE/group/'reference/part1.json';labels=json.loads(p.read_bytes());ids=json.loads((HERE/group/'roster.json').read_bytes())['reference_shards']['part1'];spec=json.loads((HERE/group/'protocol.json').read_bytes());expected={ (task,e) for task in ids for e in spec['endpoints']}
    assert labels['registration_sha256']==sha((HERE/'registration.lock.json').read_bytes()) and labels['protocol_sha256']==sha((HERE/group/'protocol.json').read_bytes())
    assert {(r['task'],r['endpoint']) for r in labels['rows']}==expected and len(labels['rows'])==len(expected)
    for task in ids:
        if group=='airline':ident,_,ev=airline(task);rid=ident['record_id']
        else:ident,ev,_=shopping(task);rid=ident['episode']
        source=labels['sources'][task];assert source['event_count']==len(ev) and source['episode']==rid and source['indexed_events_sha256']==sha(json.dumps(ev,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
        for r in (r for r in labels['rows'] if r['task']==task):
            assert r['query']==rid and r['witness_events'] and set(r['witness_events'])<={s[0] for s in ev}
    print(group,len(ids),len(expected),sha(p.read_bytes()))
