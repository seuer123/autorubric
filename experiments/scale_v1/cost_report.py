"""Decompose physical and per-arm model work without calling a model."""
from collections import Counter
import json
from study_io import ARMS,BASE,load,save,validate_lock,materials

FIELDS=('input_tokens','cached_input_tokens','output_tokens','reasoning_output_tokens')
def usage(record):
    return Counter({k:record.get('usage',{}).get(k,0) for k in FIELDS})

def acquisition(domain):
    root=BASE/domain
    if domain=='tool':
        records=load(root/'source_manifest.json')
        return {'archived_source_bytes':sum(r['bytes'] for r in records),'source_file_count':len(records),
                'scope':'Four verified full release logs, including non-selected task records. Shared local cache.'}
    if domain=='web':
        audit=load(root/'sample_manifest.json')
        return {'source_bytes_acquired':audit['all_downloaded_bytes'],'admitted_source_bytes':audit['admitted_source_bytes'],
                'source_file_count':audit['acquired_records_including_excluded'],'scope':'Includes examined and excluded development tasks.'}
    records=[t for r in load(root/'acquisition_audit.json') for t in r['trajectories'] if t['status']=='usable']
    return {'verified_usable_source_bytes':sum(r['index_bytes'] for r in records),'source_file_count':len(records),
            'scope':'Complete accepted native trajectory downloads; excludes repository index, test metadata and patch verification traffic.'}

def measured(domain):
    b=BASE/'runs'/domain
    validate_lock(b/'generation.lock.json')
    validate_lock(b/'predictions.lock.json')
    per={a:Counter() for a in ARMS}
    physical=Counter()
    pair_sizes={}
    for phase in ('gen','score'):
        idx=load(b/(phase+'_index.json'))
        for task,arms in idx.items():
            if phase=='gen':
                pairs=load(b/'selection'/(task+'.json'))
                pair_sizes[task]={'input_pool_bytes':pairs['pool_bytes'],
                        'pool_execution_count':len(pairs['features']),'feasible_pairs':len(pairs['pairs']),
                        'pool_event_count':sum(len(t['events']) for t in materials(domain,task)['support_pool']),
                        'distinct_selected_pairs':len({tuple(pairs[m]) for m in ('random','coverage','contrast')})}
            for a,h in arms.items():
                c=per[a]
                c[phase+'_requests']+=1
                inp=load(b/(phase+'_inputs')/(h+'.json'))
                c[phase+'_serialized_material_bytes']+=len(json.dumps(
                        inp,ensure_ascii=False,separators=(',',':')).encode())
                out=load(b/(phase+'_outputs')/(h+'.json'))
                c.update(usage(out))
                for attempt in (b/'attempts'/phase/h).glob('*.json'):
                    rec=load(attempt)
                    if rec['status']!='ok':
                        c['failed_attempts']+=1
                        if not rec.get('usage'):
                            c['failed_attempts_without_usage']+=1
                        for name,value in usage(rec).items():
                            c['retry_'+name]+=value
                if phase=='gen':
                    c['full_pool_input_bytes_scanned_per_arm']+=pair_sizes[task]['input_pool_bytes']
                    c['generated_rules']+=len(out['output']['criteria'])
                    c['rules_beyond_requested_word_cap']+=sum(len(r['rule'].split())>120 for r in out['output']['criteria'])
        for f in (b/'attempts'/phase).glob('*/*.json'):
            rec=load(f)
            physical.update(usage(rec))
            physical[phase+'_attempts']+=1
            if rec['status']!='ok':
                physical['failed_attempts']+=1
                if not rec.get('usage'):physical['failed_attempts_without_usage']+=1
    return {'per_arm_virtual_cost_including_reused_successes':per,'shared_acquisition':acquisition(domain),
            'physical_attempt_usage':physical,'task_selection':pair_sizes,
            'interpretation':'CLI-reported session usage; cached input is a subset of input. Per-arm token fields are successful jobs; add retry_* for failed attempts with usage. Counterfactual arms include shared jobs separately; physical usage counts each attempt once. Acquisition records measure source size on the dimensions stated, not all network costs. Source filters, pool reads, and CPU selection are shared; wall time and monetary charges were not metered. Missing usage never means zero.'}

if __name__=='__main__':
    import sys
    for domain in sys.argv[1:]:
        save(BASE/'runs'/domain/'usage.json',measured(domain))
