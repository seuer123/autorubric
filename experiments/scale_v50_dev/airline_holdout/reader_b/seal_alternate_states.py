"""Derive typed scope alternatives from already sealed prose; no trajectory/score access."""
from pathlib import Path
from hashlib import sha256
import json
import sys

HERE = Path(__file__).resolve().parent
REF = '93b4e7158e63787d1fdb19c3e12f899852d6c00f0d4ba7fa2104098eee9ee438'
LOCK = '16d491a5ccad082b37adece1fb81e96368cd639498a1292beccc8fc5f1c68a72'

def digest(name):
    return sha256((HERE / name).read_bytes()).hexdigest()

def save_or_check(name, value):
    body = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
    file = HERE / name
    if file.exists() or '--verify' in sys.argv:
        assert file.read_bytes() == body, name
    else:
        file.write_bytes(body)

def run():
    assert digest('reference.json') == REF and digest('delivery.lock.json') == LOCK
    source = json.loads((HERE/'reference.json').read_text())
    defs = {
        '14_systematic': [('unknown','Treat the final reconfirmation as reporting a newly persisted status.'),
                          ('violated','Read e013 as denying the individual any simultaneous or subsequent cabin change.')],
        '39_systematic': [('satisfied','Restrict the negative availability statements to direct, one-stop, and specifically searched hub combinations.')],
        '40_systematic': [('satisfied','Restrict the negative availability statement to the one-stop product actually searched.')],
        '48_systematic': [('unknown','Read e029 as asserting that flights of both types did not exist in both directions.')]
    }
    rows = []
    for row in source['rows']:
        if 'alternate' not in row:
            continue
        assert row['endpoint'] == 'R'
        opts = defs[row['task']]
        assert all(s != row['state'] for s,_ in opts)
        rows.append({'task':row['task'], 'query':row['query'], 'endpoint':row['endpoint'], 'primary_state':row['state'],
                     'alternate_state':opts[0][0], 'alternatives':[{'state':s,'condition':w} for s,w in opts],
                     'sealed_alternate_text':row['alternate']})
    assert {r['task'] for r in rows} == set(defs) and len(rows)==4
    content = {'reference_sha256':REF, 'source_delivery_sha256':LOCK,
               'selection_rule':'Keep the sole stated alternative when unique. If the source offers two alternatives, prefer varying the evidentiary scope of a claimed completed effect over newly treating process language as a categorical restriction. List both alternatives separately. A null would denote no assignable state.',
               'rows':rows}
    save_or_check('alternate_states.json',content)
    save_or_check('alternate_states.lock.json',{'reference_sha256':REF,'original_delivery_sha256':LOCK,
                   'rows':4,'files':{name:digest(name) for name in ['alternate_states.json','seal_alternate_states.py']},
                   'verify':'python3 -B seal_alternate_states.py --verify'})
    print(digest('alternate_states.json'),digest('alternate_states.lock.json'))
if __name__=='__main__':
    run()
