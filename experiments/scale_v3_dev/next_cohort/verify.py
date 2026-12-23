"""Validate the final lock, role allocation, source and redacted identities without scoring."""
import json
from collections import Counter
from freeze import HERE,sha,read

def fingerprint(events):
    value=[{k:v for k,v in e.items() if k!='id'} for e in events]
    return sha(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def main():
    lock=read(HERE/'materials.lock.json')
    assert all(sha((HERE/name).read_bytes())==h for name,h in lock['files'].items())
    split=read(HERE/'split.lock.json');old=read(HERE/'old_identity.json');rows=read(HERE/'source_rows.json')
    audit=read(HERE/'audit.json')['allocations'];assert len(audit)==len(split['selection'])==18
    old_scenarios=set().union(*map(set,old['tasks'].values()));scenarios=set();visible=set();native=set();roles=Counter()
    for a in audit:
        task=a['task'];assert task not in split['old_development_ids']
        if not a['pass_8_plus_2']:
            assert 'failure' in a and not (HERE/'generation'/f'{task}.json').exists();continue
        assert len(a['original_scenario_hashes'])==1 and a['original_scenario_hashes'][0] not in old_scenarios|scenarios
        scenarios.update(a['original_scenario_hashes'])
        gen=read(HERE/'generation'/f'{task}.json');score=read(HERE/'scoring'/f'{task}.json')
        assert gen['objective']==score['objective'] and gen['policy']==score['policy'] and len(gen['support_pool'])==8 and len(score['queries'])==2
        current=[x for x in rows if x['task_id']==task];assert len(current)==10
        for group,data in [('support',gen['support_pool']),('query',score['queries'])]:
            ids={r['trajectory_id'] for r in current if r['role']==group}
            assert ids=={r['trajectory_id'] for r in data} and len({r['model'] for r in current if r['role']==group})==2
            for trace in data:
                f=fingerprint(trace['events']);assert f not in visible;visible.add(f);roles[group]+=1
        assert not {x['trial'] for x in current if x['role']=='support'}&{x['trial'] for x in current if x['role']=='query'}
        for x in current:
            assert x['source_object_bytes_sha256'] not in native;native.add(x['source_object_bytes_sha256'])
    print(f'{len(scenarios)} eligible distinct scenarios / {len(audit)} frozen IDs, {dict(roles)}, source and redacted identity checks passed')
if __name__=='__main__':main()
