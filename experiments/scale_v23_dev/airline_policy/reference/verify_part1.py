"""Re-read exactly the four assigned episodes and verify their evidence bindings."""
import hashlib
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from query_reader import read_query
THIS=('19_systematic','9_systematic','33_systematic','53_systematic')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def audit(data):
    assert json.loads((HERE/'roster.json').read_bytes())['reference_shards']['part1']==list(THIS)
    assert data['registration_lock_sha256']==sha(HERE/'registration.lock.json')
    lock=json.loads((HERE/'registration.lock.json').read_bytes())
    for filename in ('roster.json','protocol.json'):
        assert sha(HERE/filename)==lock['scale_v23_dev/airline_policy/'+filename]
    grid={(r['task'],r['endpoint']) for r in data['rows']}
    assert len(data['rows'])==8 and grid=={(t,e) for t in THIS for e in ('C','R')}
    for t in THIS:
        m,pol,ev=read_query(t)
        assert data['sources'][t]=={k:m[k] for k in ('record_id','visible_sha256','policy_sha256')}
        ids={r[0] for r in ev}
        for r in (r for r in data['rows'] if r['task']==t):
            assert r['query']==m['record_id'] and r['witness_events'] and set(r['witness_events'])<=ids
            assert r['state'] in ('violated','satisfied','not_applicable','unknown') and r['strength'] in ('direct','scope_sensitive','unavailable') and r['reason']
    return sha(HERE/'reference/part1.json')
if __name__=='__main__':print('4 Query roles; 8 unique cells, all event IDs, episode and policy digests verified.',audit(json.loads((HERE/'reference/part1.json').read_bytes())))
