"""Rebuild role, full-action overlap and expert-source boundaries on only the seven accepted tasks."""
from collections import Counter
from obtain import *
sys.path.insert(0,str(EXP/'scale_v2_dev/admission/web'))
import structural_check as sc
def run():
    verify('predictions.lock.json');verify('analysis.lock.json')
    r=read(SOURCE/'eligibility.json');q=read(SOURCE/'queue.json')['tasks']
    by={z['task']:z for z in r['tasks'] if z['admitted']};ref=read(SOURCE/'expert_source.json')
    assert set(by)=={x['task_id'] for x in ref['admitted_q1_keys']} and len(by)==7 and len(q)==10 and len({z['template_id'] for z in q})==10
    dig=read(SOURCE/'source_projections.lock.json')['files'];found=[];strict=[];queried=Counter();size=0
    for t,z in by.items():
        blobs=[];dwhole=[];acts={};models=set()
        for role in ROLES:
            f=SOURCE/'visible'/t/(role+'.json');rc=read(SOURCE/'source_receipts'/(t+'_'+role+'.json'));v=read(f)
            assert sha(f)==dig[str(f.relative_to(EXP))]==rc['visible_sha256']
            assert role==rc['role'] and rc['task']==t and rc['revision']==ref['dataset_revision']
            models.add(rc['model']);size+=f.stat().st_size
            if role=='Q1':queried[rc['model']]+=1
            blobs.append(rc['raw_sha256']);dwhole.append(sha(f))
            acts[role]=tuple(sc.action(s['action']) for s in v['steps'] if s['action'] is not None)
        assert len(set(blobs))==len(set(dwhole))==len(models)==4
        overlap=acts['Q1'] in [acts[s] for s in ROLES[:3]]
        assert overlap==z['initial_and_run_identity']['query_action_overlap']
        if overlap:found.append(t)
        if z.get('initial_state_tier')=='exact_normalized_tree':strict.append(t)
    strata=read(HERE/'results.json')['strata'];assert sorted(found)==sorted(strata['including_only_support_query_action_overlap']) and sorted(strict)==sorted(strata['exact_normalized_start_trees'])
    poolcost=read(HERE/'costs.json')['source'];acq=read(SOURCE/'acquisition.json');assert poolcost['all_source_body_bytes']==acq['charged_bytes_including_metadata']==335253785
    src=[read(p) for p in (SOURCE/'transfer_attempts').glob('*.json')];assert len(src)==36 and sum(r['charged_bytes'] for r in src)==poolcost['cumulative_transferred_bytes']
    save(HERE/'independent_source_check.json',{'eligible':sorted(by),'exact_normalized_initial_state':sorted(strict),
        'same_normalized_Q_action_sequence_as_any_S':sorted(found),'query_source_model_counts':dict(queried),'source_release':ref['dataset_revision'],
        'visible_bytes_all_eligible_roles':size,'all_source_acquisition_bytes_including_metadata':poolcost['all_source_body_bytes'],
        'new_source_downloads_for_study':0,'new_site_interactions':0,'prediction_lock':sha(HERE/'predictions.lock.json'),
        'expert_values_first_used_after_prediction_lock':True,'evidence_limits':'Four role-distinct native archives and projected traces per task. Disjoint action strings and verified initial visible criteria do not establish identical underlying database snapshots or independent model training.'})
if __name__=='__main__':run()
