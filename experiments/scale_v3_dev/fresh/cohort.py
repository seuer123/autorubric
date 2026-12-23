"""Materialize the fixed development cohort and trace back every retained execution."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V1=EXP/'scale_v1'
V2=EXP/'scale_v2_dev'
sys.path[:0]=[str(V2/'materials'),str(V1)]
import build_materials as source
from study_io import key, load, packed, save, sha
v1=source.v1


def freeze():
    registry=V1/'tool/family_registry.json'
    excluded={r['task_id'] for r in load(V2/'materials/split.json')['selection']}
    ordered=[]
    for service in ('airline','retail'):
        rows=[r for r in load(registry)['tasks'] if r['split']=='reserve' and r['group_status']=='known_family'
              and r['task_id'] not in excluded and r['task_id'].startswith('tau-'+service+'-')]
        rows.sort(key=lambda r:source.digest(('expanded-dev-v3|'+r['task_id']).encode()))
        seen=set();first=[];other=[]
        for r in rows:
            (other if r['family_id'] in seen else first).append(r)
            seen.add(r['family_id'])
        ordered.extend((first+other)[:3])
    assert len(ordered)==6
    save(HERE/'split.json',{'tasks':ordered,'v2_exclusions':sorted(excluded),'inputs':{str(p.relative_to(EXP)):sha(p) for p in [registry,HERE/'protocol.json',Path(__file__),V2/'materials/split.json',V2/'materials/build_materials.py',V1/'tool/build_sample.py',V1/'tool/source_manifest.json']}})


def prepare(cache):
    split=load(HERE/'split.json')
    assert all(sha(EXP/f)==h for f,h in split['inputs'].items())
    actual=[];allocations=[]; sizes={};all_fingerprints=set()
    old={r['visible_fingerprint'] for p in [V1/'tool/sample_manifest.json',V2/'materials/run_manifest.json'] for r in load(p)}
    manifests={Path(r['path']).name:r for r in load(V1/'tool/source_manifest.json')}
    with tempfile.TemporaryDirectory() as temp:
        original_base=v1.BASE;v1.BASE=Path(temp)
        try:
            for service in ('airline','retail'):
                nums={int(r['task_id'].split('-')[-1]) for r in split['tasks'] if r['task_id'].startswith('tau-'+service+'-')}
                groups=defaultdict(lambda:defaultdict(list))
                for model in v1.MODELS:
                    file=f'{model}-{service}.json'
                    raw=(cache/file).read_bytes()
                    assert source.digest(raw)==manifests[file]['sha256']
                    sizes[file]=len(raw)
                    for index,record,h in source.allowed_records(raw,nums):
                        ok,_=v1.completion_status(record)
                        if not ok:continue
                        ev=v1.without_origin_fields(record['traj'])
                        if not any(e.get('text') for e in ev if e['role']=='assistant'):continue
                        sig=v1.sha([{k:v for k,v in e.items() if k!='id'} for e in ev])
                        if sig not in old:
                            groups[record['task_id']][model].append(dict(trial=record['trial'],index=index,signature=sig,record=record,source_sha=h))
                for n in sorted(nums):
                    t=f'tau-{service}-{n}';g=groups[n]
                    original,unique=v1.split(service,n,g)
                    if not original:
                        allocations.append(dict(task=t,available=unique,eligible=False));continue
                    queries=[r for r in original if r[1]=='query']
                    trials={r['trial'] for _,_,r in queries}
                    used={r['signature'] for _,_,r in queries}
                    pool_by={m:sorted([r for r in g[m] if r['trial'] not in trials],key=lambda r:v1.rank(service,n,m,'support',r['trial'])) for m in v1.MODELS}
                    pool=[]
                    for i in range(max(map(len,pool_by.values()))):
                        for m,values in pool_by.items():
                            if i<len(values) and values[i]['signature'] not in used and len(pool)<8:
                                pool.append((m,'support',values[i]));used.add(values[i]['signature'])
                    assert not used & all_fingerprints
                    all_fingerprints.update(used)
                    if len(pool)<3:
                        allocations.append(dict(task=t,available=unique,eligible=False));continue
                    rows=v1.emit(t,service,pool+queries)
                    for row,(_,_,rec) in zip(rows,pool+queries):
                        row.pop('source_record_sha256')
                        row['source_object_bytes_sha256']=rec['source_sha']
                    gen=load(Path(temp)/'generation'/(t+'.json'));sc=load(Path(temp)/'scoring'/(t+'.json'))
                    cleaned=[key([{k:v for k,v in e.items() if k!='id'} for e in tr['events']]) for tr in gen['support_pool']+sc['queries']]
                    assert len(set(cleaned))==len(cleaned)
                    sc.update(objective=gen['objective'],objective_source=gen['objective_source'])
                    save(HERE/'generation'/(t+'.json'),gen);save(HERE/'scoring'/(t+'.json'),sc)
                    actual.extend(rows)
                    allocations.append(dict(task=t,available=unique,eligible=True,support=len(pool),queries=len(queries),support_by_model=dict(Counter(m for m,_,_ in pool)),query_trials=sorted(trials)))
        finally:v1.BASE=original_base
    save(HERE/'source_rows.json',actual)
    save(HERE/'cohort.json',{'allocation':allocations,'reads_bytes':sizes,'new_network_download_bytes':0,'source_sha256':{f:manifests[f]['sha256'] for f in sizes},'prior_full_transcript_overlap':len(all_fingerprints&old)})
    files=[HERE/'split.json',HERE/'source_rows.json',HERE/'cohort.json',*(HERE/'generation').glob('*.json'),*(HERE/'scoring').glob('*.json')]
    save(HERE/'materials.lock.json',{'files':{str(p.relative_to(HERE)):sha(p) for p in files}})
    print(allocations)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('cache',type=Path,nargs='?');opts=a.parse_args()
    freeze()
    if opts.cache:prepare(opts.cache)
