"""Aggregate per-method generation and scoring attempts, keeping common and reference work distinct."""
from collections import Counter
from analysis18 import D,ARMS,load,save,sha
def main():
    data=load(D/'study/costs.json')
    by={}
    for name in (*ARMS,'physical_union'):
        cnt=Counter();usage=Counter()
        for phase in ('gen','score'):
            r=data[phase][name];cnt.update(r['counts']);usage.update(r['observed_usage_sum'])
        by[name]={'attempts':dict(cnt),'provider_tokens':dict(usage),'uncached_input_tokens':usage['input_tokens']-usage['cached_input_tokens']}
    ref={}
    for reader in ('primary','repeat'):
        root=D/'reference'/reader
        assert (root/'labels.json').exists()
        stats=Counter();usage=Counter()
        for p in (root/'attempts').glob('*.json'):
            a=load(p);stats['attempts']+=1;stats['failed']+=a['status']!='ok';stats['missing_usage']+=not bool(a.get('usage'));usage.update(a.get('usage',{}))
        ref[reader]={'attempts':dict(stats),'provider_tokens':dict(usage)}
    mats=load(D/'audit.json');selected=load(D/'study/selection.json')
    save(D/'end_to_end_costs.json',{'source_cached_archive_bytes':mats['cache_bytes'],'source_new_downloads':mats['new_downloads'],'candidate_pool_serialized_bytes':sum(r['pool_bytes'] for r in selected.values()),
        'common_pool_extraction_and_selection_cpu_ns':sum(load(p)['pool_selection_extraction_cpu_ns'] for p in (D/'study/timing').glob('*.json')),
        'model_generations_and_evaluations':by,'blinded_reference_costs_separate':ref,'study_costs_lock':sha(D/'study/predictions.lock.json'),
        'interpretation':'Physical union counts content-identical jobs once. Each method alone is charged for its calls, all available token receipts and common source/selection. Equal attempt, time, rubric and input limits; observed model tokens can differ. No bill or strict equality of inference spend inferred.'})
if __name__=='__main__':main()
