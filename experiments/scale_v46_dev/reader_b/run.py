"""Read only registered reader-B sources after receiving the registration digest."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from prepare import HERE, ROOT, PROJECTION_SHA, collect, digest, save

def roster(expected):
    loc=ROOT/'registration.lock.json'
    assert len(expected)==64 and digest(loc.read_bytes())==expected
    raw=(ROOT/'registration.json').read_bytes()
    assert digest(raw)==json.loads(loc.read_bytes())['files']['registration.json']
    enrolled=json.loads(raw)
    rows=[]
    for task in enrolled['tasks']:
        assigned=[s for s,reader in task['query_assignment'].items() if reader=='reader_b']
        assert len(assigned)==1 and set(task['query_assignment'].values())=={'reader_a','reader_b'}
        slot=assigned[0]
        src=task['queries'][slot]
        assert src['source_role']==slot
        rows.append((task['task'],slot,task['prompt'],src))
    assert len(rows)==len({t for t,s,p,q in rows})==10
    assert Counter(s for t,s,p,q in rows)=={'Q1':5,'Q2':5}
    return rows

def material(expected):
    inputs=roster(expected)
    rows=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[(e,pool.submit(collect,e)) for e in inputs]
        for (task,slot,prompt,query),job in jobs:
            try:
                row=job.result()
            except Exception as exc:
                row={'task':task,'slot':slot,'source_role':slot,'status':'unavailable',
                     'prompt_git_blob':prompt['blob'],'source_git_blob':query['blob'],
                     'technical_error_class':type(exc).__name__,'reason':str(exc)[:140]}
            rows.append(row)
    save(HERE/'manifest.json',{'rows':rows, 'registration_sha256':expected, 'common_projection_sha256':PROJECTION_SHA})
    files=[HERE/name for name in ['manifest.json','run.py','prepare.py','reader_protocol.json']]
    for row in rows:
        if row['status']=='ready':
            files.extend([ROOT/row['packet'],ROOT/row['proof']])
    save(HERE/'material.lock.json',{'files':{str(p.relative_to(HERE)):digest(p.read_bytes()) for p in files},
                                     'registration_sha256':expected,'ready':sum(r['status']=='ready' for r in rows),'planned':len(rows)})
    for row in rows:
        print(row['task'], row['slot'], row['status'], row.get('compact_bytes'), row.get('technical_error_class',''))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('registration_sha256')
    args=p.parse_args()
    material(args.registration_sha256)
