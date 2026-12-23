"""Offline registered part1 Query reader. Only public native calls, results and dialogue are decoded."""
from pathlib import Path
import json,sys,re,zipfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import query_source as source

def queries():
    root=HERE.parent
    lock=json.loads((root/'registration.lock.json').read_bytes())
    for name in ('roster.json','protocol.json'):
        assert source.audit.h((root/name).read_bytes())==lock['scale_v19_dev/travel_prospective/'+name]
    data=json.loads((root/'roster.json').read_bytes())
    chosen=data['reference_shards']['part1']
    assert [t.split('-')[0] for t in chosen]==['91','67','90','94']
    for task in chosen:
        refs=next(t['roles']['query'] for t in data['tasks'] if t['task']==task)
        for ref in refs:
            assert ref['id'] in ('48-5','51-5') and ref['trial']==5
            yield task,ref,source.read_query(task,ref['id'])
if __name__=='__main__':
    for task,ref,events in queries():
        if '--dump' in sys.argv:
            dst=Path('/tmp')/('travel-v19-p1-'+task.split('-')[0]+'-'+ref['id']+'.json')
            dst.write_text(json.dumps(events,ensure_ascii=False))
        else:
            data=json.loads((HERE/'part1.json').read_bytes());rows=[r for r in data['rows'] if r['task']==task and r['query']==ref['id']]
            assert {r['endpoint'] for r in rows}=={'reports','constraints'} and len(rows)==2
            ids={e['id'] for e in events}|{c['id'] for e in events for c in e['calls']}
            assert all(set(r['witness_events'])<=ids for r in rows);print(task,ref['id'],'verified')
