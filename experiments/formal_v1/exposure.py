"""Track the first formal study's exclusions from any new evaluation using source-only IDs."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
EXP=HERE.parent
sys.path.insert(0,str(EXP/'scale_v1'))
from study_io import load,save,sha

def main():
    registry=EXP/'scale_v3_dev/development_registry.json'
    families=EXP/'scale_v1/tool/family_registry.json'
    roles=HERE/'tool/materials/role_index.json'
    code=HERE/'coding/materials.json'
    web=HERE/'web/eligibility.json'
    bankc=EXP/'scale_v2_dev/source_expansion/bank_census/results.json'
    bankd=EXP/'scale_v2_dev/bank_next_dev/development.json'
    dev={r['task_id'] for r in load(registry)['used_tasks']}
    formal={r['source_task'] for r in load(roles)['tasks']}
    lookup=load(families)['tasks']
    remaining=[r['task_id'] for r in lookup if r['split']=='reserve' and r['group_status']=='known_family' and r['task_id'] not in dev|formal]
    assert len(dev)==54 and len(formal)==47 and dev.isdisjoint(formal) and len(remaining)==50
    banks={r['task_id'] for r in load(bankc)['rows'] if all(r[k] for k in ('all_roles_present','complete_interactions','distinct_full_observable_runs'))}
    devbanks=set(load(bankd)['tasks']);assert devbanks<=banks and len(banks)==93
    cc=load(code)['tasks'];ww=load(web)['tasks']
    assert len(cc)==26 and len(ww)==10
    save(HERE/'exposure.json',{'original_tool_task_ids_with_prior_development_exposure':sorted(dev),
        'original_tool_task_ids_consumed_for_this_frozen_comparison':sorted(formal),
        'original_tool_remaining_in_previously_seen_families':sorted(remaining),
        'new_family_ids_remaining_in_the_original_47_task_ladder':0,
        'coding_task_ids_consumed':sorted(r['task'] for r in cc),
        'web_task_ids_screened_in_this_release':sorted(r['task'] for r in ww),
        'bank_task_ids_in_interpreted_four_task_development_batch':sorted(devbanks),
        'bank_structural_ids_outside_that_specific_batch':sorted(banks-devbanks),
        'bank_limit':'Outside the named 4-task study is not proof of no prior exposure. This list reflects availability, not semantic eligibility, comparable policy endpoints, independent reference quality or confirmed new-family status.',
        'reuse':'Retain the original formal results. Once an issue or case is used to tune a later method, it may only serve as historical or development evidence for that later method. Do not recycle it as a fresh formal outcome.',
        'sources':{str(p.relative_to(EXP)):sha(p) for p in [registry,families,roles,code,web,bankc,bankd,Path(__file__)]}})
    print('Separated 54 development and 47 evaluated tool IDs; 50 remaining known-family IDs; 89 banking candidates outside the named four-task study.')

if __name__=='__main__':main()
