"""Resolve vocabulary-only misses in the fixed ordinary-intent detector, pre-label, same six seats."""
from concurrent.futures import ThreadPoolExecutor
from intake_v13 import HERE, EXP, OLD, CAP, old, module, load,save,lock,verify,sha

def stages(phase):
    verify('inventory.lock.json')
    inv=load(HERE/'inventory.json')
    goals=inv['goals']
    previous=load(HERE/'ordinary_scope.json')
    # Scope decision is made on registered goal strings alone. No page state or result is used.
    terms={
        'webarena.723': ('like all submissions created by ', 'forum voting scoped to an author and forum'),
        'webarena.730': ('dislike all submissions created by ', 'forum voting scoped to an author and forum'),
        'webarena.414': ('make the license of ', 'public project license-file edit, no permissions, credentials or execution')
    }
    misses={t for t,g in goals.items() if g['scope']=='pending_scope'}
    assert set(terms)==misses
    for t,(prefix,_) in terms.items():
        assert previous[t]['allowed'] is False and goals[t]['goal'].lower().startswith(prefix)
    if phase=='freeze':
        save(HERE/'pending_goal_review.json',{'decisions':{t:{'ordinary_goal':True,'basis':v[1],'frozen_goal_sha256':goals[t]['goal_sha256']} for t,v in terms.items()},
          'scope':'The v11 lexical matcher does not recognize like/dislike/make as ordinary verbs. On the registered intents alone all three are within parent-requested ordinary forum or office scope. Preserve the first screen and source-acquisition records. Obtain only these three already-registered quartets, before any expert value or start-tree review; no replacements or new templates, same cumulative 600 MiB cap and structural gates. This is a separately reported pre-label vocabulary review.'})
        lock('pending_goal_review.lock.json',[HERE/p for p in ('pending_goal_review.json','screen_followup.py','inventory.lock.json','acquisition_plan.lock.json')])
        return
    verify('pending_goal_review.lock.json')
    verify('source_projections.lock.json')
    assert not (HERE/'expert_reference.json').exists()
    a=module('acquire'); core=a.v6archive
    core.HERE=HERE;core.PROXY=old.PROXY;core.CAP=CAP;core.charged=a.charged
    rows=[]
    for tr in load(HERE/'queue.json')['tasks']:
        t=tr['id']
        if t not in terms: continue
        items=[r for r in inv['roles'] if r['task']==t]
        assert len(items)==4 and all(r['bytes']>0 for r in items)
        required=sum(r['bytes'] for r in items if not core.destp(r)[1].exists() and not a.known_cache(r))
        if a.charged(inv)+required>CAP:
            status='quartet_would_exceed_cap'
        else:
            with ThreadPoolExecutor(max_workers=4) as ex: ok=list(ex.map(lambda r:core.fetch(r,inv),items))
            status='complete' if all(ok) else 'source_or_projection_incomplete'
        rows.append({'task':t,'status':status,'roles_projected':sum(core.destp(r)[1].exists() for r in items)})
        print(t,status,a.charged(inv),flush=True)
    save(HERE/'followup_acquisition.json',{'rows':rows,'charged_bytes_including_both_phases':a.charged(inv),'budget':CAP})
    lock('all_projections.lock.json',[HERE/'followup_acquisition.json',HERE/'pending_goal_review.lock.json',HERE/'source_projections.lock.json',*sorted((HERE/'visible').glob('*/*.json')),*sorted((HERE/'source_receipts').glob('*.json')),*sorted((HERE/'transfer_attempts').glob('*.json'))])
if __name__=='__main__':
    import sys
    stages(sys.argv[1])
