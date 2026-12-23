"""Verify design, projected source lane, source atoms and all 24 proposed pairs."""
import argparse
import hashlib
import json
from pathlib import Path
from selector import TASKS,SLOTS,collect,compact,select

HERE=Path(__file__).resolve().parent
def sha(v):return hashlib.sha256(v).hexdigest()
def verify(path):
    if path.name!='support_mixed.json':
        raise ValueError('only common Support projections')
    design=json.loads((HERE/'selector_design.lock.json').read_bytes())
    for name,h in design['files'].items():assert sha((HERE/name).read_bytes())==h
    source=json.loads(path.read_bytes())
    result=json.loads((HERE/'selector_results.json').read_bytes())
    assert result['common_capped_support_sha256']==sha(path.read_bytes())
    assert set(source)==set(TASKS)
    for task in TASKS:
        assert set(source[task])==set(SLOTS)
        for s,v in source[task].items():
            assert len(compact(v))<=60000
            ids={e['pos']:e for e in v['events']}
            for unit in collect(v)['evidence_units']:
                for chain in [unit,unit.get('prior_write')]:
                    if not chain:continue
                    call=ids[chain['call']['pos']]
                    receipt=ids[chain['receipt']['pos']]
                    assert call['id']==chain['call']['id'] and receipt['id']==chain['receipt']['id']
                    assert any(c['id']==receipt['link'] and c['name']==receipt['tool'] for c in call['calls'])
        selected=select(source[task]); assert selected==result['tasks'][task]
        assert len(selected['all_pairs'])==6
    print('Verified all 16 byte caps, paired receipts, source IDs and 24 pair comparisons.')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--support',required=True,type=Path)
    verify(p.parse_args().support)
