"""Offline structural and exposure verification. Only historical generation-index keys are read."""
from collections import Counter
from freeze_queue import HERE,EXP,REPO,EXPOSURE,FORMAL,load,sha,write

LOCK=HERE/'materials.lock.json'
indices = [
    'scale_v1/runs/tool/gen_index.json','scale_v2_dev/run/gen_index.json',
    'scale_v3_dev/fresh/study/gen_index.json','scale_v3_dev/next_cohort/study/gen_index.json',
    'scale_v4/tool/inherited/gen_index.json','scale_v4/tool/gen_index.json',
    'scale_v5_dev/selection/gen_index.json','formal_v1/tool/study/gen_index.json'
]
def main():
    lock=load(LOCK)
    for f,h in lock['files'].items():assert sha(HERE/f)==h
    for f,h in lock['sources'].items():assert sha(REPO/f)==h
    e=load(EXPOSURE)
    history=set(e['original_tool_task_ids_with_prior_development_exposure'])|set(e['original_tool_task_ids_consumed_for_this_frozen_comparison'])
    plan=load(HERE/'queue.lock.json'); chosen={r['source_task'] for r in plan['development']};hold={r['source_task']for r in plan['held_out_metadata_only']}
    assert chosen.isdisjoint(hold|history) and len(chosen|hold)==50 and not hold&history
    aliases={r['task_alias']:r['source_task']for r in load(FORMAL)['tasks']}
    index_stats=[]
    for fname in indices:
        f=EXP/fname
        ids={aliases.get(t,t) for t in load(f)}
        assert (ids<=history) and not ids&(chosen|hold)
        index_stats.append(dict(path=fname,sha256=sha(f),historical_task_ids=len(ids),overlap=0))
    source=load(HERE/'source_roles.json')['rows']; rosters=load(HERE/'role_index.json')['tasks']; files=set()
    for t in rosters:
        group=[r for r in source if r['task_alias']==t['task_alias']];gen=t['generation'];assert gen['sha256']==sha(HERE/gen['path'])
        g=load(HERE/gen['path']);assert set(g)=={'task_id','objective','policy','endpoints','support_pool'} and len(g['support_pool'])==8
        sup=[r for r in group if r['role']=='support'];query=[r for r in group if r['role']=='query']
        assert len(sup)==8 and len(query)==2 and len({r['model']for r in query})==len({r['model']for r in sup})==2
        assert not {r['trial']for r in sup}&{r['trial']for r in query}
        assert g['objective']==next(e['text'] for e in g['support_pool'][0]['events'] if e['role']=='user' and e.get('text'))
        assert len({r['source_scenario_opaque_sha256']for r in group})==1 and len({r['projected_policy_sha256']for r in group})==1
        for qr in t['reference']:
            p=HERE/qr['path']; assert p not in files and qr['sha256']==sha(p); files.add(p)
            q=load(p); assert set(q)=={'policy','endpoints','query'} and q['policy']==g['policy'] and q['endpoints']==g['endpoints'] and q['query']['trajectory_id']=='current'
        for tr in g['support_pool']:
            assert tr['trajectory_id'].startswith('S') and tr['events']
    assert len(rosters)==12 and len(files)==24 and len(source)==120
    for field in ['visible_source_sha256','neutral_visible_sha256','source_record_sha256']:assert len({r[field]for r in source})==len(source)
    out={'material_lock_sha256':sha(LOCK),'checks':index_stats,'source_tasks':len(chosen),'reserve_metadata_only':len(hold),'accepted':len(rosters),'support':sum(r['role']=='support'for r in source),'queries':len(files),'prior_ids_verified':len(history),'distinct_family_allocation':{k:dict(Counter(r['domain']for r in plan[k])) for k in ('development','held_out_metadata_only')},'opened_reference_or_method_prediction_values':False}
    write(HERE/'role_audit.json',out);print('audit',sha(HERE/'role_audit.json'))
if __name__=='__main__':main()
