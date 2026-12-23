"""Consolidate used native task IDs while retaining the original immutable planning registry."""
from pathlib import Path
import sys
from collections import defaultdict
B=Path(__file__).resolve().parent
E=B.parent
sys.path.insert(0,str(E/'scale_v1'))
from study_io import load,save,sha

def main():
    old=E/'scale_v1/tool/family_registry.json'
    registry={r['task_id']:r for r in load(old)['tasks']}
    rows=defaultdict(list)
    for t,r in registry.items():
        if r['split']=='prior':rows[t].append('prior_development')
    v1=E/'scale_v1/tool/development.json'
    for t in load(v1):rows[t].append('first_30_three_domain_tool')
    first=E/'scale_v2_dev/materials/split.json';six=B/'fresh/split.json';more=B/'next_cohort/split.lock.json'
    for f,key,tag in [(first,'selection','six_channel'),(six,'tasks','six_eight_candidates'),(more,'selection','eighteen_eight_candidates')]:
        for r in load(f)[key]:rows[r['task_id']].append(tag)
    p=B/'pools/source_roles.lock.json'
    for t in load(p)['tasks']:assert t in rows;rows[t].append('expanded_existing_pool')
    formal={t for t,v in registry.items() if v['group_status']=='family_holdout_candidate' and v['split']=='reserve'}
    fs={registry[t]['family_id'] for t in formal};ds={registry[t]['family_id'] for t in rows}
    assert not (fs&ds or set(rows)&formal)
    save(B/'development_registry.json',{'namespace':'tau-bench original airline/retail only; separate bank, coding and web namespaces retain their own splits. Dataset exposure, not annotation or method performance.',
        'used_tasks':[{**registry[t],'uses':rows[t]} for t in sorted(rows)],
        'used_task_count':len(rows),'eligible_unopened_native_formal_ids':len(formal),'native_formal_families':len(fs),'overlap_with_native_formal_families':sorted(ds&fs),
        'remaining_known_family_reserve':sorted(t for t,r in registry.items() if r['split']=='reserve' and r['group_status']=='known_family' and t not in rows),
        'inputs':{str(f.relative_to(E)):sha(f) for f in [old,v1,first,six,more,p]}})
    print(len(rows),len(formal),len(fs))
if __name__=='__main__':main()
