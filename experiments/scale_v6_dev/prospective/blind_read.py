"""Sealed independent model-reference protocol. No method inputs, predictions or source answers."""
import argparse
from collections import Counter
from itertools import combinations
import sys
from freeze_queue import HERE,EXP,REPO,load,sha,write

LIB=EXP/'formal_v1/tool/reference'
sys.path.insert(0,str(LIB))
import read_formal as old
from intake import packet
OUT=HERE/'reference_study'
old.OUT=OUT
def seal(name,paths):
    write(OUT/(name+'.lock.json'),{'files':{str(p.relative_to(REPO)):sha(p) for p in sorted(set(paths))}})
def verify(name):
    for s,h in load(OUT/(name+'.lock.json'))['files'].items():assert sha(REPO/s)==h
def prepare():
    mf=load(HERE/'materials.lock.json')
    for s,h in mf['files'].items():assert sha(HERE/s)==h
    rows=[]
    for task in load(HERE/'role_index.json')['tasks']:
        for q in task['reference']:
            p=HERE/q['path']; src=load(p)
            assert sha(p)==q['sha256']
            model_input=packet(src['policy'],src['query']['events'],src['endpoints'])
            target=OUT/'inputs'/(q['blind_query_alias']+'.json')
            write(target,model_input)
            rows.append({'alias_task':task['task_alias'],'alias_query':q['blind_query_alias'],'input':target.name,'sha256':sha(target),'source_reference_packet_sha256':sha(p)})
    write(OUT/'plan.json',{'rows':rows,'notes':old.NOTES,'same_model_lineage':True,'model':'gpt-6.2-astra','max_attempts':2,'seconds_per_attempt':360,'source_lock':sha(HERE/'materials.lock.json')})
    seal('inputs',[HERE/'reference_protocol.lock.json',HERE/'materials.lock.json',OUT/'plan.json',*sorted((OUT/'inputs').glob('*.json'))])
def collect(rows,workers):
    verify('first_readings')
    req=[r for r in rows if any(not old.match(old.reading('first',r),old.reading('second',r),e) for e in ('C','R'))]
    write(OUT/'third_schedule.json',{'inputs':[r['input']for r in req],'rule':'Independent third session if either endpoint lacks the preregistered pairwise source agreement, including failed reads.'})
    old.run_jobs([('third',r)for r in req],workers)
    third={r['input']for r in req};result=[]
    for row in rows:
        arrived={role:old.reading(role,row)for role in old.ROLES if role!='third' or row['input'] in third}
        inv=load(OUT/'inputs'/row['input'])['review_ids']
        for ep in ('C','R'):
            pairs=[(r,s)for r,s in combinations(arrived,2)if old.match(arrived[r],arrived[s],ep)]
            values={arrived[r][0][ep]for r,s in pairs}
            assert len(values)<=1
            result.append({'task':row['alias_task'],'query':row['alias_query'],'endpoint':ep,'state':next(iter(values),'unknown'),'resolution':'consensus' if pairs else 'unresolved','reader_states':{r:v[0][ep] if v else None for r,v in arrived.items()},'agreeing_pairs':pairs,'direct_empty_inventory_state':'not_applicable' if not inv[ep] else None,'material':row['sha256']})
    assert len(result)==len(rows)*2 and len({(r['task'],r['query'],r['endpoint'])for r in result})==len(result)
    write(OUT/'labels.json',{'rows':result,'scope':'Model-read consensus only; unresolved and consensus-unknown retained. Grounding checks require exact earlier event and policy quotes. Not independent human annotation.'})
    costs={}
    for role in old.ROLES:
        tries=[load(p)for p in (OUT/role/'attempts').glob('*.json')];u=Counter()
        for t in tries:u.update(t['usage'])
        costs[role]={'positions':len(list((OUT/role).glob('*.json'))),'attempts':len(tries),'failed_attempts':sum(t['status']!='ok' for t in tries),'missing_usage':sum(not t['usage']for t in tries),'usage':dict(u),'valid_responses':sum(load(p)['status']=='ok'for p in (OUT/role).glob('*.json'))}
    write(OUT/'costs.json',costs)
    write(OUT/'coverage.json',{'query_positions':len(rows),'endpoint_positions':len(result),'third_sessions':len(req),'unresolved_by_endpoint':{ep:sum(r['endpoint']==ep and r['resolution']=='unresolved' for r in result)for ep in ('C','R')},'consensus_by_endpoint':{ep:sum(r['endpoint']==ep and r['resolution']=='consensus' for r in result)for ep in ('C','R')}})
    seal('reference',[OUT/'first_readings.lock.json',OUT/'third_schedule.json',OUT/'labels.json',OUT/'coverage.json',OUT/'costs.json',*(OUT/'third').rglob('*.json')]);verify('reference');print('sealed',sha(OUT/'reference.lock.json'),flush=True)
def freeze():
    paths=[HERE/'queue.lock.json',HERE/'blind_read.py',LIB/'read_formal.py',LIB/'development_rehearsal.py',LIB/'intake.py',EXP/'scale_v1/study_io.py']
    write(HERE/'reference_protocol.lock.json',{'scope':'All accepted developmental Queries retained. Two isolated source-read sessions of the same model lineage; independent third on any disagreement/invalid response. Two attempts each; 360 s each; uncertainty remains without evidence agreement. No gold outcomes, generated criteria, predictions, or history visible. Original formal v1/C and R inventories plus literal evidence checks unchanged.','files':{str(p.relative_to(REPO)):sha(p)for p in paths}})
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('phase',choices=['freeze','all','prepare','first','adjudicate']);a.add_argument('--workers',type=int,default=6);args=a.parse_args()
    if args.phase=='freeze':freeze();sys.exit()
    for s,h in load(HERE/'reference_protocol.lock.json')['files'].items():assert sha(REPO/s)==h
    if args.phase in ('prepare','all'):prepare()
    if args.phase!='prepare':
        verify('inputs');rows=load(OUT/'plan.json')['rows']
        if args.phase in ('first','all'):old.first_and_repeat(rows,args.workers)
        if args.phase in ('adjudicate','all'):collect(rows,args.workers)
