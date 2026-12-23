"""Verify the fixed source-only audit without calling any model or primary study runner."""
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[1]/'scale_v19_dev/travel_prospective'
sys.path.insert(0,str(SOURCE))
from query_source import read_query

def main():
    body=(HERE/'independent_scope.json').read_bytes()
    assert sha256(body).hexdigest()=='ca4b441eb2b6b2b00d0444ba72cb428509c6b3fd773554bc0aa093b9bfdf54cc'
    data=json.loads(body)
    assert sha256((SOURCE/'protocol.json').read_bytes()).hexdigest()==data['protocol_sha256']
    roster=json.loads((SOURCE/'roster.json').read_bytes())['tasks']
    assert [(r['task'].split('-')[0],r['query']) for r in data['cases']]==[('90','48-5'),('90','51-5'),('94','48-5'),('116','48-5')]
    n=0
    for r in data['cases']:
        ref=next(q for t in roster if t['task']==r['task'] for q in t['roles']['query'] if q['id']==r['query'])
        assert all(ref[k]==v for k,v in r['source'].items())
        ev=read_query(r['task'],r['query'])
        spoken={e['id'] for e in ev if e['role']=='assistant' and e['msg']}
        ids={e['id'] for e in ev}|{c['id'] for e in ev for c in e['calls']}
        assert spoken=={k for item in r['claims'] for k in item['turns']}
        for item in r['claims']:
            assert set(item['evidence_ids'])<=ids
        n+=len(r['claims'])
    assert n==27
    print('4 verified source Queries, 27 claim groups, all assistant turns and witness IDs covered.')
if __name__=='__main__':main()
