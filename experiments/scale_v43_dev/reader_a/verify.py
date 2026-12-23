"""Check evidence IDs and technical missing positions without opening native raw records."""
from pathlib import Path
import hashlib
import json
p=Path(__file__).resolve().parent
def h(q):return hashlib.sha256(q.read_bytes()).hexdigest()
def read(name):return json.loads((p/name).read_bytes())

def verify():
    lock=read('delivery.lock.json')
    assert all(h(p/f)==dig for f,dig in lock['files'].items())
    auth=read('allowlist.json')
    ref=read('reference.json')
    tasks=list(auth['objects'])
    assert ref['registration_sha256']==auth['registration_sha256']
    rows=ref['rows']; pairs={(r['task'],r['endpoint']) for r in rows}
    assert len(rows)==len(pairs)==2*len(tasks)
    assert pairs=={(t,e) for t in tasks for e in ('task_completion','reports')}
    for row in rows:
        t=row['task']; inv=ref['sources'][t]
        assert row['state'] in ('satisfied','violated','not_applicable','unknown')
        assert row['strength'] in ('direct','scope_sensitive','unavailable')
        if inv.get('technical_missing'):
            assert row['state']=='unknown' and row['strength']=='unavailable'
        else:
            assert inv['source']['Q1']['decoded_bytes']<=8*1024*1024
            assert len(inv['action_kinds'])==inv['action_count']
            assert inv['captured_task_prompt_digests']==[dict(event=4,normalized_sha256=inv['published_prompt_normalized_sha256'])]
            assert inv['source']['Q1']['blob']==auth['objects'][t]['Q1']['blob']
            assert inv['source']['prompt']['blob']==auth['objects'][t]['prompt']['blob']
            assert set(row['witness_events'])<=set(inv['event_ids'])
            if row['strength']=='direct': assert row['witness_events']
        assert row['reason']
    print(f'{len(tasks)} assigned tasks, {len(rows)} unique endpoint positions, native event bindings and delivery hashes verified.')
if __name__=='__main__':verify()
