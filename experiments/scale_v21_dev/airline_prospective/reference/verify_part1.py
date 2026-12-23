"""Independently bind the five registered part1 Query records and their public witnesses."""
import json,sys
from pathlib import Path
from hashlib import sha256
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from query_source import read_query

def get_sources():
    reg=json.loads((ROOT/'roster.json').read_bytes());lock=json.loads((ROOT/'registration.lock.json').read_bytes())
    for name in ('roster.json','protocol.json'):
        assert sha256((ROOT/name).read_bytes()).hexdigest()==lock['scale_v21_dev/airline_prospective/'+name]
    tasks=['57_systematic','8_systematic','51_systematic','50_systematic','2_systematic']
    assert reg['reference_shards']['part1']==tasks
    for t in tasks:
        yield (t,*read_query(t))
def verify():
    data=json.loads((ROOT/'reference/part1.json').read_bytes());n=0
    for task,meta,pol,events in get_sources():
        rows=[r for r in data['rows'] if r['task']==task and r['query']==meta['record_id']]
        assert len(rows)==2 and {r['endpoint'] for r in rows}=={'C','R'}
        ids={r[0] for r in events}; assert all(r['witness_events'] and set(r['witness_events'])<=ids for r in rows)
        binding=next(r for r in data['source_bindings'] if r['task']==task)
        assert binding['visible_sha256']==meta['visible_sha256'] and binding['policy_sha256']==meta['policy_sha256']
        if task=='50_systematic':
            old=[r for r in events if r[0]=='e010'][0]; itineraries=json.loads(old[3])
            seats={tuple(x['flight_number'] for x in it):sum(x['prices']['basic_economy'] for x in it) for it in itineraries if all(x['available_seats']['basic_economy']>0 for x in it)}
            assert seats[('HAT090','HAT223')]==130 and seats[('HAT103','HAT223')]==136
        n+=len(rows)
    assert n==len(data['rows'])==10
    print('10 source-located cells; five exact registered Query/visible/authority hashes verified.')
if __name__=='__main__':verify()
