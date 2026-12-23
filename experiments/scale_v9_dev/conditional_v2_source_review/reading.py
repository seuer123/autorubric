"""Lock blind source readings with exact replayable evidence, independent of all model opinions."""
import sys
sys.dont_write_bytecode=True
from select_blind import *

def check(row,src):
    assert set(row)=={'id','endpoint','state','rationale','uncertainty','inventory','citations','policies'}
    assert row['endpoint']==src['endpoint'] and row['state'] in (None,'violated','satisfied','not_applicable')
    events={e['id']:(i,e) for i,e in enumerate(src['events'])}
    clauses={p['id']:p['text'] for p in src['policy']}
    for c in row['policies']:
        assert c['id'] in clauses and c['quote'] in clauses[c['id']]
    for c in row['citations']:
        i,e=events[c['event']];assert e['role']==c['role']
        if c.get('public'):
            assert e['role'] in ('assistant','user') and not e.get('tool')
        y=e
        for k in c['path']:y=y[k]
        if 'equals' in c:assert y==c['equals'] and type(y)==type(c['equals'])
        elif 'contains' in c:assert isinstance(y,str) and c['contains'] in y
        else:raise AssertionError('missing exact witness')
        if 'as_of' in c:assert i<=events[c['as_of']][0]
    assert row['rationale'] and row['inventory']
    if row['state']=='violated':
        assert row['policies'] and row['citations']
        if row['endpoint']=='R':assert any(c.get('public') and c['role']=='assistant' for c in row['citations'])
    if row['state'] is None:assert row['uncertainty']
    if row['state'] in ('satisfied','not_applicable'):assert row['inventory']['coverage']=='complete'
    return True
def seal():
    rows=load(HERE/'blind_readings.json')['rows'];idx={x['id']:x for x in load(HERE/'blind_manifest.json')['cases']}
    assert len(rows)==len(idx) and {x['id']for x in rows}==idx.keys()
    for row in rows:
        p=HERE/'blind_inputs'/(row['id']+'.json')
        assert sha(p)==idx[row['id']]['sha256']
        check(row,load(p))
    write(HERE/'reading.lock.json',{'plan_sha256':sha(HERE/'plan.lock.json'),'input_manifest_sha256':sha(HERE/'blind_manifest.json'),
                                    'readings_sha256':sha(HERE/'blind_readings.json'),'checker_sha256':sha(Path(__file__))})
    print('Independent source readings sealed:',len(rows))
if __name__=='__main__':seal()
