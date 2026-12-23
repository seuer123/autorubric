"""Count unused candidate identities and roles from metadata only; no archive paths are opened."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
FILES={
 'state':'scale_v17_dev/source_candidate/audit.json',
 'prior':'scale_v17_dev/travel_study/protocol.json',
 'v19':'scale_v19_dev/travel_prospective/roster.json',
 'v19_lock':'scale_v19_dev/travel_prospective/registration.lock.json',
 'oro':'scale_v15_dev/oro/role_roster.json',
 'v18':'scale_v18_dev/oro_prospective/roster.json',
 'v18_lock':'scale_v18_dev/oro_prospective/registration.lock.json',
 'air':'scale_v14_dev/goalshift_admission/shortlist.json',
 'air_catalog':'scale_v14_dev/goalshift_admission/catalog.json',
 'air_proxy':'scale_v15_dev/goalshift/sample_floor.json',
}


def digest(raw):
    return sha256(raw).hexdigest()


def role_check(row,support,query):
    roles=row['roles']
    joined=[roles[x] for x in support+query]
    if set(support)&set(query):return False
    return (
        len({r['visible_sha256'] for r in joined})==len(joined)
        and len({r['protocol'] for r in joined})==1
        and len({r['simulator_prompt_hash'] for r in joined})==1
        and all(r['first_user_sha256'] and 'assistant' in r['roles'] and not r['unresolved'] and sum(r['calls'].values())>0 for r in joined)
        and all(roles[x]['terminal_marker'] for x in query))


def capacity(row):
    s=row['support'];q=row['query'];roles=row['roles']
    assert s==[f'{a}-{b}' for a in [48,51] for b in range(1,5)] and q==['48-5','51-5']
    src={k:roles[k]['model'] for k in s+q}
    assert len(set(src.values()))==2
    assert len({src[x] for x in s})==2 and not ({roles[x]['trial'] for x in s}&{roles[x]['trial'] for x in q})
    assert {src[x] for x in s}=={src[x] for x in q}
    joint=role_check(row,s,q)
    assert joint==row['qualified_8s2q_trial_heldout']
    fixed_s=[f'48-{j}' for j in range(1,5)]
    alt=['51-4','51-5']
    prior4=role_check(row,fixed_s,alt)
    assert prior4==row['qualified_4s2q_model_heldout']
    out={'registered_8s2q_trial_disjoint_models_overlap':joint,
         'legacy_4s2q_48_support_51_query_model_disjoint_trial4_shared':prior4}
    for sa,qa in [(48,51),(51,48)]:
        for a,sb,qb in [('3s2q',range(1,4),(4,5)),('4s1q',range(1,5),(5,))]:
            support=[f'{sa}-{j}' for j in sb];query=[f'{qa}-{j}' for j in qb]
            assert not ({src[x] for x in support}&{src[x] for x in query})
            assert not (set(sb)&set(qb))
            out[f'{a}_{sa}_support_{qa}_query_model_and_trial_disjoint']=role_check(row,support,query)
    return out


def summarize(rows):
    hist=Counter(r['common_anchors_all_10'] for r in rows)
    return {'task_ids':len(rows),'anchor_histogram':dict(sorted(hist.items())),
            'exactly_one_anchor':hist[1],'at_least_one_anchor':sum(v for k,v in hist.items() if k>=1),
            'eligible_role_counts':{key:sum(r['role_ok'][key] for r in rows) for key in rows[0]['role_ok']}}


def main():
    blobs={k:(EXP/v).read_bytes() for k,v in FILES.items()}
    d={k:json.loads(v) for k,v in blobs.items()}
    h={FILES[k]:digest(v) for k,v in blobs.items()}
    for k in ['state','v19']:assert h[FILES[k]]==d['v19_lock'][FILES[k]]
    assert h[FILES['v18']]==d['v18_lock']['files']['roster.json']
    assert d['v18']['prior_roster_sha256']==h[FILES['oro']]
    assert d['air']['catalog_sha256']==d['air_proxy']['catalog_sha256']==h[FILES['air_catalog']]
    assert d['air_proxy']['shortlist_sha256']==h[FILES['air']]
    prior=set(d['prior']['fixed_tasks'])
    assert {i.split('-')[0] for i in prior}==set(d['v19']['prior_content_tasks_excluded'])
    v19={r['task'] for r in d['v19']['tasks']}
    assert not(prior&v19)
    blocks={'pre_v19':[],'v19':[],'remaining':[]}
    for row in d['state']['tasks']:
        task=row['task'];group='pre_v19' if task in prior else 'v19' if task in v19 else 'remaining'
        # Values in audit.json are previously published digests of actual reads, not the corresponding trace text.
        roles=[row['roles'][x] for x in row['support']+row['query']]
        n=len(set.intersection(*(set(r['prior_read_sha256']) for r in roles)))
        assert n==row['common_prewriteread_all10']
        blocks[group].append({'id':task,'common_anchors_all_10':n,'role_ok':capacity(row)})
    whole=[v for rs in blocks.values() for v in rs]
    assert (len(whole),len(prior),len(v19),len(blocks['remaining']))==(46,5,8,33)
    assert set(r['id'] for r in blocks['pre_v19'])==prior and set(r['id'] for r in blocks['v19'])==v19
    assert d['v19']['eligible_metadata_count']==sum(r['common_anchors_all_10']==1 for r in blocks['remaining']+blocks['v19'])==28
    oro_res=set(d['v18']['untouched_reserve_ids']);oro_used={r['task'] for r in d['v18']['tasks']}
    assert not (oro_used&oro_res) and oro_used|oro_res==set(d['oro']['reserve_ids'])
    assert not (set(d['oro']['preassigned_development_tasks'])&set(d['oro']['reserve_ids']))
    air_res=set(d['air']['reserve_no_reference_review']);air_used={t['task'] for t in d['air']['tasks']}
    air_meta={t['task']:t for t in d['air_catalog']['eligible_structural_candidates']}
    assert not (air_res&air_used) and air_res|air_used==set(air_meta)
    assert all(air_meta[t]['domain']=='airline' for t in air_res)
    proxies={air_meta[t]['goal_sequence_sha256'] for t in air_res}
    pdev={air_meta[t]['goal_sequence_sha256'] for t in air_used}
    assert (len(proxies),len(proxies-pdev))==(d['air_proxy']['reserve_goal_sequence_proxy_groups'],d['air_proxy']['proxy_groups_with_no_open_development_task'])
    output={'inputs_sha256':h,'state_travel':{'all':summarize(whole),'by_exposure':{k:summarize(v) for k,v in blocks.items()},
        'pre_v19_ids':sorted(prior),'v19_ids':sorted(v19),'remaining_ids_and_role_flags':blocks['remaining'],
        'v19_before_selection_exactly_one_anchor':d['v19']['eligible_metadata_count'],'distinct_models':d['state']['counts']['models'],
        'two_support_models_and_disjoint_query_model_possible':False},
        'separate_inventories':{'oro_bench':{'previously_developed':len(d['oro']['preassigned_development_tasks']),
            'v18_development':len(oro_used),'remaining_ids':sorted(oro_res),'remaining_count':len(oro_res)},
        'agent_change_bench_airline':{'development':len(air_used),'remaining_ids':sorted(air_res),'remaining_count':len(air_res),
            'ordered_goal_sequence_proxies':len(proxies),'proxies_absent_in_development':len(proxies-pdev)}},
        'formal_independent_source_family_count':None,
        'scope':'Existing structural metadata only. These are separate source-specific counts. No registration of new outcomes, no allocation of traces and no pooled formal sample-size estimate.'}
    data=(json.dumps(output,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode()
    path=HERE/'capacity.json'
    if '--write' in sys.argv and not path.exists():path.write_bytes(data)
    assert path.read_bytes()==data
    print(digest(data),json.dumps(output['state_travel']['by_exposure']['remaining']))


if __name__=='__main__':main()
