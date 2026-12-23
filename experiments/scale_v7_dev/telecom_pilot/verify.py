"""Offline verifier for the telecom pilot. Use --references after independent readings finish."""
import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path
from audit_materials import verify as verify_materials
from reserve import main as check_reserve
from freeze import HERE,read,sha,dump
import reference_read as readers
import sys
sys.path.insert(0,str(HERE/'trace_checks'))
from observations import main as check_predicates

def verification(final=False):
    verify_materials();check_reserve()
    c=read(HERE/'trace_checks/trace_checks.lock.json')
    for path,expected in c['files'].items():assert sha(HERE/path)==expected
    check_predicates()
    readers.verify('inputs')
    plan=read(readers.OUT/'plan.json')
    for t in plan['rows']:
        packet=read(readers.OUT/'inputs'/t['input']); src=read(HERE/'reference'/t['input'])
        assert packet['endpoints']==src['endpoints'] and packet['policy']==src['policy'] and packet['events']==src['query']['events']
        assert packet['review_ids']['R']==[e['id']for e in packet['events']if e['role']=='assistant' and e.get('text')]
        assert len(packet['review_ids']['R'])==len(set(packet['review_ids']['R']))
    if not final:return
    readers.verify('first_readings');readers.verify('reference')
    third=set(read(readers.OUT/'third_schedule.json')['inputs'])
    labels=read(readers.OUT/'labels.json')['rows']; lookup={(r['task'],r['query'],r['endpoint']):r for r in labels}
    required_third=set()
    for r in plan['rows']:
        arrived={a:readers.old.reading(a,r)for a in readers.old.ROLES if a!='third' or r['input']in third}
        for e in ('C','R'):
            if not readers.old.match(arrived['first'],arrived['second'],e):required_third.add(r['input'])
            pairs=[(a,b)for a,b in combinations(arrived,2)if readers.old.match(arrived[a],arrived[b],e)]
            states={arrived[a][0][e]for a,b in pairs}
            expected=next(iter(states),'unknown')
            finalrow=lookup[r['alias_task'],r['alias_query'],e]
            assert len(states)<=1 and finalrow['state']==expected and finalrow['agreeing_pairs']==[list(pair)for pair in pairs]
    assert third==required_third and len(lookup)==len(labels)==48
    traces=read(HERE/'trace_checks/cells.json')['rows']
    compare=Counter()
    for r in traces:
        a=lookup[r['task'],r['query'],r['endpoint']]
        if r['state']=='unknown':compare[(r['endpoint'],'direct_unknown')]+=1
        elif a['state']=='unknown':compare[(r['endpoint'],'reader_unknown')]+=1
        else:compare[(r['endpoint'],'agree' if a['state']==r['state'] else 'disagree')]+=1
    summary={'metadata':'Offline-only source reference reproduction. Distinct reference layers kept separate. No candidate predictions.',
             'complete_queries':len(plan['rows']),'endpoint_rows':len(lookup),'third_positions':len(third),
             'by_endpoint':{ep:dict(Counter(r['state']for r in labels if r['endpoint']==ep))for ep in ('C','R')},
             'resolution_by_endpoint':{ep:dict(Counter(r['resolution']for r in labels if r['endpoint']==ep))for ep in ('C','R')},
             'direct_reader_concordance':{ep:{k:n for (ee,k),n in compare.items()if ee==ep}for ep in ('C','R')},
             'reference_lock_sha256':sha(readers.OUT/'reference.lock.json'),'source_checks_lock_sha256':sha(HERE/'trace_checks/trace_checks.lock.json')}
    dump(HERE/'reference_audit.json',summary)
    print(summary)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--references',action='store_true');flags=a.parse_args();verification(flags.references)
