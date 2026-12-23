"""Read immutable archived JSON into the v6 visible-events interface; no live site or labels."""
from threading import Lock
from concurrent.futures import ThreadPoolExecutor
from intake import *
import acquire_archives as v6archive

def charged(inv):
    return inv['charged_metadata_bytes']+sum(load(p)['charged_bytes'] for p in (HERE/'transfer_attempts').glob('*.json'))

def known_cache(r):
    p=Path.home()/'.cache/huggingface/hub/datasets--McGill-NLP--agent-reward-bench/blobs'/r['blob']
    if not p.is_file() or p.stat().st_size!=r['bytes']:return False
    raw=p.read_bytes()
    return r['blob'] in (hashlib.sha256(raw).hexdigest(),hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest())

def scope(inv):
    decisions={}
    exceptions={'webarena.623':('Ask for advice about gift for birthday in a subreddit for relations','ordinary forum gift request'),
                'webarena.400':('Change my reddit bio to "Pro Python Developer with 20 years of Experience"','ordinary own public profile biography edit')}
    for tid,g in inv['goals'].items():
        if g['scope']=='ordinary_rule_match':decisions[tid]={'allowed':True,'basis':'frozen ordinary-scope rules'}
        elif tid in exceptions and g['scope']=='pending_scope':
            assert g['goal']==exceptions[tid][0]
            decisions[tid]={'allowed':True,'basis':exceptions[tid][1]}
        else:decisions[tid]={'allowed':False,'basis':'restricted or unverified; do not obtain any role'}
    return decisions

def run():
    verify('source_plan.lock.json');verify('inventory.lock.json')
    inv=load(HERE/'inventory.json');q=load(HERE/'queue.json')['tasks']
    gates=scope(inv)
    save(HERE/'ordinary_scope.json',gates)
    lock('acquisition_plan.lock.json',[HERE/n for n in ('inventory.lock.json','ordinary_scope.json','acquire.py')])
    v6archive.HERE=HERE;v6archive.PROXY=PROXY;v6archive.CAP=CAP;v6archive.charged=charged
    logs=[];blocked=False
    for task in q:
        tid=task['id'];items=[r for r in inv['roles'] if r['task']==tid]
        if not gates[tid]['allowed']:status='excluded_by_scope_before_fetch'
        elif len(items)!=4 or not all(r.get('bytes',0)>0 and r['expert_key_rows']==r['archive_key_count']==1 for r in items):status='missing_verified_source_metadata_or_key'
        elif blocked:status='not_reached_after_budget_stop'
        else:
            needs=sum(r['bytes'] for r in items if not v6archive.destp(r)[1].exists() and not known_cache(r))
            if charged(inv)+needs>CAP:blocked=True;status='full_quartet_exceeds_remaining_cap'
            else:
                with ThreadPoolExecutor(max_workers=4) as pool:success=list(pool.map(lambda r:v6archive.fetch(r,inv),items))
                status='complete' if all(success) else 'source_or_projection_incomplete'
        assert charged(inv)<=CAP
        logs.append({'task':tid,'rank':task['rank'],'status':status,'roles_projected':sum(v6archive.destp(r)[1].exists() for r in items)})
        print(tid,status,charged(inv),flush=True)
    save(HERE/'acquisition.json',{'rows':logs,'charged_bytes_including_metadata':charged(inv),'budget_bytes':CAP,
         'http_archive_body_attempted':len(list((HERE/'transfer_attempts').glob('*.json'))),'reference_values_opened':0,'model_requests':0})
    files=[HERE/'acquisition_plan.lock.json',HERE/'acquisition.json',*sorted((HERE/'visible').glob('*/*.json')),
           *sorted((HERE/'source_receipts').glob('*.json')),*sorted((HERE/'transfer_attempts').glob('*.json')),*sorted((HERE/'acquisition_failures').glob('*.json'))]
    lock('source_projections.lock.json',files)
if __name__=='__main__':run()
