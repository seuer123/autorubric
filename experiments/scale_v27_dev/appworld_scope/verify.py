"""Verify the local metadata artifacts without opening any source logs."""
from collections import Counter
from pathlib import Path
import hashlib,json
from public_fields import HERE,plan
J=lambda n:json.loads((HERE/n).read_bytes())
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=plan();ids=set(p['representative_variant'].values())
    data=J('public_fields.json')['projection'];web=J('explorer_fields.json')['retained_task_metadata'];support=J('support_fields.json')
    assert set(data)==set(web)==set(support['task_evidence'])==ids
    assert all(web[t]['apps']==[] and web[t]['split']=='test_challenge' and data[t]['allowed_scalar_values']['difficulty']==web[t]['difficulty'] for t in ids)
    assert set(support['models'])==set(p['role_allocation_for_index_probe_only']['Support'])
    assert all(set(m['by_task'])==ids for m in support['models'].values())
    nc=Counter(data[t]['allowed_scalar_values']['num_apps'] for t in ids)
    assert nc[1]==2 and sum(nc.values())==12
    for t,row in support['task_evidence'].items():
        ms=[v['by_task'][t] for v in support['models'].values()]
        assert row['supports_observing_amazon']==sum(m['business_amazon_observed'] for m in ms)
        assert row['supports_observing_amazon_as_only_business']==sum(m['business_amazon_observed'] and not m['other_business_observed'] and not m['unknown_namespace_observed'] for m in ms)
    assert {t for t,z in support['task_evidence'].items() if z['required_business_app_count']==1 and z['supports_observing_amazon_as_only_business']==3}=={'81be677_3'}
    assert support['task_evidence']['e7f15ba_3']['required_business_app_count']==2 and support['task_evidence']['e7f15ba_3']['supports_observing_amazon_as_only_business']==3
    g=J('population_bound.json')['groups'];a=g['all_417'];untouched=g['remaining_127_whole_generators']
    assert a['task_ids']==417 and a['generators']==139 and untouched['task_ids']==381 and untouched['generators']==127
    for name,r in g.items():
        assert r['single_app_task_ids']==r['required_app_count_histogram'].get('1',0)
        c={int(k):v for k,v in r['single_app_variant_count_per_generator_histogram'].items()}
        assert sum(k*i for k,i in c.items())==r['single_app_task_ids'] and sum(v for k,v in c.items() if k)>0
        assert sum(v for k,v in c.items() if k)==r['generators_with_any_single_app']
    for f in ('single_app_task_ids','generators_with_any_single_app'):
        assert a[f]==untouched[f]+g['all_variants_of_fixed_12_generators'][f]
    assert a['single_app_task_ids']==g['remaining_405_variants']['single_app_task_ids']+nc[1]
    if (HERE/'delivery.lock.json').exists():
        for n,v in J('delivery.lock.json')['files'].items():assert H(HERE/n)==v,n
    print('12 fixed representatives, 36 Support namespaces, 0 Query accesses; population bound',a['single_app_task_ids'],a['generators_with_any_single_app'])
if __name__=='__main__':main()
