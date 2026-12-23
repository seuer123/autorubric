"""Offline verification of the sealed reference grid and attempt-level resource totals."""
from collections import Counter
from itertools import combinations
from blind_read import HERE,OUT,old,load,sha,write,verify

def main():
    for name in ('inputs','first_readings','reference'):
        verify(name)
    plan=load(OUT/'plan.json')['rows'];third=set(load(OUT/'third_schedule.json')['inputs'])
    grid={(r['task'],r['query'],r['endpoint']):r for r in load(OUT/'labels.json')['rows']}
    assert len(grid)==len(plan)*2
    sources=load(HERE/'role_index.json')['tasks'];allowed={(m['task_alias'],q['blind_query_alias']) for m in sources for q in m['reference']}
    assert allowed=={(r['alias_task'],r['alias_query']) for r in plan}
    stats=Counter();kinds=Counter()
    for row in plan:
        ab={r:old.reading(r,row)for r in old.ROLES[:2]}
        need_third=any(not old.match(ab['first'],ab['second'],ep) for ep in ('C','R'))
        assert need_third==(row['input'] in third)
        if need_third:ab['third']=old.reading('third',row)
        for ep in ('C','R'):
            paired=[(r,s)for r,s in combinations(ab,2)if old.match(ab[r],ab[s],ep)]
            states={ab[r][0][ep]for r,s in paired}
            consensus=next(iter(states),'unknown')
            ref=grid[row['alias_task'],row['alias_query'],ep]
            assert len(states)<=1 and ref['state']==consensus and ref['agreeing_pairs']==[list(x)for x in paired] and ref['resolution']==('consensus' if paired else 'unresolved')
            stats[ep,'consensus' if paired else 'unresolved']+=1
            stats[ep,'decidable']+=int(consensus!='unknown')
            kinds[ep,consensus]+=1
    original=load(OUT/'costs.json');total=Counter();attempts=0;failures=0;missing=0;noprice=0
    for r in old.ROLES:
        tries=[load(p) for p in (OUT/r/'attempts').glob('*.json')]
        fin=[load(p) for p in (OUT/r).glob('*.json')]
        assert all(t['attempt'] in (1,2) for t in tries) and all(t['tools']==[] for t in tries if t['status']=='ok')
        c=Counter()
        for t in tries:c.update(t['usage'])
        assert original[r]['usage']==dict(c) and original[r]['attempts']==len(tries) and original[r]['failed_attempts']==sum(t['status']=='failed' for t in tries)
        total.update(c);attempts+=len(tries);failures+=sum(t['status']=='failed'for t in tries)
        noprice+=sum(not t['usage']for t in tries);missing+=sum(t['status']=='missing' for t in fin)
    audit={'source_reference_lock_sha256':sha(OUT/'reference.lock.json'),'source_labels_sha256':sha(OUT/'labels.json'),'source_materials_lock_sha256':sha(HERE/'materials.lock.json'),'tasks':len(sources),'queries':len(plan),'endpoints':len(grid),'first_and_second_sessions':len(plan)*2,'third_sessions':len(third),'attempts':attempts,'failed_attempts':failures,'missing_sessions_after_retries':missing,'attempts_with_unreported_usage':noprice,'reported_usage':dict(total),'per_endpoint':{ep:{k:stats[ep,k]for k in ('decidable','consensus','unresolved')}for ep in ('C','R')},'states':{ep:dict((k,v)for (e,k),v in kinds.items()if e==ep)for ep in ('C','R')},'source':'Success, unknown and out-of-scope states are dispositions of isolated model reviewers, not independent human judgments.'}
    write(OUT/'audit.json',audit);print('verified',sha(OUT/'audit.json'))
if __name__=='__main__':main()
