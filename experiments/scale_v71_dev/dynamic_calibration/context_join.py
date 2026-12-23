"""Compare only linked same-tool, same-argument replay fingerprints across roles."""

from collections import Counter, defaultdict

import intake
from finish import HERE, DESIGN, digest, seal


def keys(rows, first=False):
    values=defaultdict(set)
    for observation in rows:
        if observation['receipt_source_truncated'] or (first and not observation['first_call_single']):
            continue
        signature=tuple(observation[k] for k in ('tool_name','arguments_mode','arguments_sha256'))
        receipt=tuple(observation[k] for k in ('receipt_mode','receipt_sha256'))
        values[signature].add(receipt)
    return values


def compare(q,s,first=False):
    left,right=keys(q,first),keys(s,first)
    states=Counter()
    for key in left.keys()&right.keys():
        x,y=left[key],right[key]
        state='equal_sets' if x==y else 'shared_and_different' if x&y else 'disjoint'
        states[state]+=1
    return dict(states)


def run():
    h=digest(DESIGN)
    q=intake.verify('query',h)['rows']; s=intake.verify('support',h)['rows']
    rows=[]; complete=0
    for row in q:
        supports=[r for r in s if r['task']==row['task']]
        assert len(supports)==3
        roles={r['slot']:r['status'] for r in [*supports,row]}
        comparisons={}; first={}
        if row['status']=='ready':
            for track in supports:
                if track['status']=='ready':
                    comparators=row['context_fingerprints'],track['context_fingerprints']
                    comparisons[track['slot']]=compare(*comparators)
                    first[track['slot']]=compare(*comparators,first=True)
        complete+=all(status=='ready' for status in roles.values())
        rows.append({'task':row['task'],'role_statuses':roles,'same_call_response_by_support':comparisons,
                     'first_single_call_response_by_support':first})
    summary={'registered_tasks':len(rows),'complete_registered_role_pools':complete,
             'tasks_with_any_same_call':sum(any(r['same_call_response_by_support'].values()) for r in rows),
             'tasks_with_any_same_first_single_call':sum(any(r['first_single_call_response_by_support'].values()) for r in rows),
             'tasks_with_observed_response_differences':sum(any(c.get('disjoint') or c.get('shared_and_different') for c in row['same_call_response_by_support'].values()) for row in rows)}
    for name in ('same_call_response_by_support','first_single_call_response_by_support'):
        totals=Counter()
        for row in rows:
            for c in row[name].values(): totals.update(c)
        summary[name]=dict(totals)
    source={lane:digest(HERE/lane/'material.lock.json') for lane in ('query','support')}
    seal(HERE/'context_evidence.json',{'scope':'Only native adjacent ID-linked pairs with complete fingerprinted responses. '
         'Exact same-call agreement covers those observations only. Unlike responses do not by themselves establish a different starting world.',
         'design_sha256':h,'lane_material_locks':source,'summary':summary,'rows':rows})
    print(summary,flush=True)


if __name__=='__main__':
    run()
