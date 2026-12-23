"""Blind evidence-anchored first readings and an independent deciding read where needed."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import combinations
from pathlib import Path

import development_rehearsal as worker
from intake import packet, parse, validate
from study_io import key, load, save, sha

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
REPO = BASE.parents[1]
MAT = HERE.parent/'materials'
OUT = HERE/'study'
ROLES = ('first','second','third')
NOTES = {**worker.NOTES, 'third':'Conduct a fresh independent source review without conjecture. Determine applicability and identify decisive quoted evidence for every covered unit.'}

def verify_design():
    plan = load(BASE/'design.lock.json')
    for path,digest in plan['files'].items():
        source = (REPO/path).resolve()
        if not source.is_relative_to(REPO) or sha(source)!=digest:
            raise ValueError('Formal design mismatch')

def lock(name, files):
    save(OUT/(name+'.lock.json'),{'files':{str(p.relative_to(REPO)):sha(p) for p in sorted(set(files))}})

def verify(name):
    for path,d in load(OUT/(name+'.lock.json'))['files'].items():
        if sha(REPO/path)!=d:raise ValueError('Reference phase drift')

def prepare():
    verify_design()
    roster = load(MAT/'role_index.json')['tasks']
    rows = []
    for t in roster:
        for slot in t['reference']:
            q = slot['blind_query_alias']
            source = MAT/'reference'/(q+'.json')
            raw = load(source)
            inp = packet(raw['policy'],raw['query']['events'],raw['endpoints'])
            p = OUT/'inputs'/(q+'.json')
            save(p,inp)
            rows.append({'alias_task':t['task_alias'],'alias_query':q,'input':p.name,
                         'source_reference_packet_sha256':sha(source),'sha256':sha(p)})
    assert len(rows)==len({r['alias_query'] for r in rows})==94
    save(OUT/'plan.json',{'design':sha(BASE/'design.lock.json'),'rows':rows,'notes':NOTES,
                         'same_model_lineage':True,'max_attempts':2,'seconds_per_attempt':360})
    lock('inputs',[OUT/'plan.json',*sorted((OUT/'inputs').glob('*.json'))])

def run_jobs(jobs, workers):
    worker.OUTPUT = OUT
    worker.MODELS = {r:'gpt-6.2-astra' for r in ROLES}
    worker.NOTES = NOTES
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures=[ex.submit(worker.run_one,job) for job in jobs]
        for i,f in enumerate(as_completed(futures),1):
            f.result()
            if i%20==0 or i==len(jobs):print('Completed',i,'/',len(jobs),'blind reads',flush=True)

def reading(role,row):
    p=OUT/role/row['input']
    result=load(p)
    assert result['packet_sha256']==row['sha256']
    if result['status']!='ok':return None
    raw=parse(result['raw'])
    assert validate(load(OUT/'inputs'/row['input']),raw)==result['states']
    return result['states'],raw

def match(a,b,ep):
    if not a or not b or a[0][ep]!=b[0][ep]:return False
    if a[0][ep]!='violated':return True
    def units(response):
        return [(r['id'],u['fragment'],u['policy'],{i for i,_ in u['anchors']})
                for r in response[1][ep] for u in r['units'] if u['state']=='violated']
    for i, left, lp, la in units(a):
        for j, right, rp, ra in units(b):
            if i!=j:continue
            if ep=='R' and left not in right and right not in left:continue
            if lp==rp or ((la & ra)-{i}):return True
    return False

def first_and_repeat(rows,workers):
    run_jobs([(r,row) for r in ROLES[:2] for row in rows],workers)
    lock('first_readings',[OUT/'inputs.lock.json',*[p for r in ROLES[:2] for p in (OUT/r).rglob('*.json')]])

def adjudicate(rows, workers):
    verify('first_readings')
    selected = []
    for row in rows:
        a,b=[reading(r,row) for r in ROLES[:2]]
        if any(not match(a,b,ep) for ep in ('C','R')):selected.append(row)
    save(OUT/'third_schedule.json',{'inputs':[r['input'] for r in selected],
         'why':'Third session sees the same complete archive without previous reasoning, prediction or disagreement.'})
    run_jobs([('third',row) for row in selected],workers)
    third = {r['input'] for r in selected}
    result=[]
    for row in rows:
        reads={r:reading(r,row) for r in ROLES if r!='third' or row['input'] in third}
        for ep in ('C','R'):
            pairs=[(r,s) for r,s in combinations(reads,2) if match(reads[r],reads[s],ep)]
            par={reads[r][0][ep] for r,s in pairs}
            if len(par)>1:raise ValueError('Incompatible consensus')
            state=next(iter(par),'unknown')
            material=load(OUT/'inputs'/row['input'])
            direct='not_applicable' if not material['review_ids'][ep] else None
            result.append({'task':row['alias_task'],'query':row['alias_query'],'endpoint':ep,
                   'state':state,'resolution':'consensus' if pairs else 'unresolved',
                   'reader_states':{r:v[0][ep] if v else None for r,v in reads.items()},
                   'agreeing_pairs':pairs,'direct_empty_inventory_state':direct,'material':row['sha256']})
    assert len(result)==188
    save(OUT/'labels.json',{'rows':result,'notes':'Model-grounded readings with literal evidence checks, not human expert annotations. Direct empty-inventory negatives are a separate narrow subset.'})
    costs={}
    for r in ROLES:
        attempts=[load(p) for p in (OUT/r/'attempts').glob('*.json')]
        usage=Counter()
        for a in attempts:usage.update(a['usage'])
        costs[r]={'attempts':len(attempts),'failed':sum(a['status']!='ok' for a in attempts),
                  'missing_usage':sum(not a['usage'] for a in attempts),'usage':dict(usage)}
    save(OUT/'costs.json',costs)
    lock('reference',[OUT/'first_readings.lock.json',OUT/'third_schedule.json',OUT/'labels.json',OUT/'costs.json',*list((OUT/'third').rglob('*.json'))])
    print('Sealed',len(result),'reference positions',sha(OUT/'reference.lock.json'),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('phase',choices=['prepare','first','adjudicate','all'])
    parser.add_argument('--workers',type=int,default=5)
    a=parser.parse_args()
    verify_design()
    if a.phase in ('prepare','all'):prepare()
    if a.phase!='prepare':
        verify('inputs')
        rows=load(OUT/'plan.json')['rows']
        if a.phase in ('first','all'):first_and_repeat(rows,a.workers)
        if a.phase in ('adjudicate','all'):adjudicate(rows,a.workers)
