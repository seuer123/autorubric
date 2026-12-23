"""Role and inventory metadata only; does not read any archived trajectory, outcome or new case."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
paths={'roles':'scale_v19_dev/travel_prospective/roster.json','choices':'scale_v19_dev/travel_prospective/selection.json','rules':'scale_v19_dev/travel_prospective/protocol.json','capacity':'scale_v19_dev/reserve_capacity/capacity.json','check':'scale_v24_dev/formal_feasibility/results.json','plan':'scale_v29_dev/formal_design/protocol.json'}
def run():
    info={k:p.read_bytes() for k,n in paths.items() if (p:=EXP/n).is_file()}; hashes={paths[k]:sha256(b).hexdigest() for k,b in info.items()}
    obj={k:json.loads(b) for k,b in info.items()};roster=obj['roles']['tasks'];decisions=obj['choices']['tasks'];arms=obj['rules']['arms'];assert len(roster)==len(decisions)==8
    tasks=[];all_raw=set();all_visible=set()
    for r in roster:
        task=r['task'];se=decisions[task];s=r['roles']['support'];q=r['roles']['query'];roles=s+q
        assert len(s)==8 and len(q)==2 and {v['trial'] for v in s}=={1,2,3,4} and {v['trial'] for v in q}=={5}
        assert all(Counter(v['model'] for v in g)=={'gpt-5.4':n,'gpt-5.4-nano':n} for g,n in [(s,4),(q,1)])
        assert len({(v['submission'],v['member']) for v in roles})==len({(v['submission'],v['trial']) for v in roles})==len({v['raw_sha256'] for v in roles})==len({v['visible_sha256'] for v in roles})==10
        all_raw.update(v['raw_sha256'] for v in roles);all_visible.update(v['visible_sha256'] for v in roles)
        ids={v['id']:v for v in s}; outcomes={}
        for a in arms:
            pair=se[a];assert len(pair)==len(set(pair))==2 and {ids[k]['model'] for k in pair}=={v['model'] for v in q}
            outcomes[a]={'source_ids':pair,'different_models':True,'different_submissions':len({ids[k]['submission'] for k in pair})==2,'different_support_trial_numbers':len({ids[k]['trial'] for k in pair})==2}
        assert se['eligible_pairs']==16
        tasks.append({'task':task,'selected':outcomes,'pair_pool':se['eligible_pairs'],'disjoint_support_query_archive_members':True,'disjoint_support_query_trial_numbers':True,'common_overlap_model_count':2})
    inv=obj['capacity']['state_travel'];v24=obj['check']['capacity']['STATE_Travel'];strict=[r for r in inv['remaining_ids_and_role_flags'] if r['common_anchors_all_10']==1]
    assert len(strict)==20 and {r['id'] for r in strict}==set(v24['strict_same_v19_ids_remaining'])
    assert all(r['role_ok']['registered_8s2q_trial_disjoint_models_overlap'] for r in strict)
    hist=v24['strict_title_prefix_histogram'];new=v24['strict_prefixes_absent_from_registered'];assert len(new)==3 and sum(hist[k] for k in new)==4
    return {'scope':'Only previously sealed role/selection/aggregation metadata and the v29 formal design. No task-body access, new registration, model call or reference outcomes used. The projected 20 count is a potential source-specific cohort, not an enrolled evaluation.','source_file_sha256':hashes,'v19':{'tasks':8,'support':64,'query':16,'unique_task_submission_member':80,'unique_native_sha256':len(all_raw),'unique_visible_sha256':len(all_visible),'all_source_models':['gpt-5.4','gpt-5.4-nano'],'pairs_per_task':16,'distinct_models_in_selected_per_arm':{a:sum(x['selected'][a]['different_models'] for x in tasks) for a in arms},'same_support_trial_number_across_two_models_per_arm':{a:sum(not x['selected'][a]['different_support_trial_numbers'] for x in tasks) for a in arms},'rows':tasks,'independence_evidence':'Submission 48 and 51 denote distinct published source models within every selected pair. Both models appear in each evaluation. Per task, runs/trials 1–4 are support only; model-specific run 5 members are the two distinct Query executions. Published archive identifiers, raw and visible hashes establish separate recorded executions. Distinct random seeds, independently randomized environment state, source provider independence, or unrelated agent implementations are not established. The v19 task-selection seed is an ordering seed and supplies no execution RNG evidence.'},'future_source':{'status':'20 verified eligible IDs for a separately preregistered same-source, trial-held-out evaluation when a third source model is not required.','role_capacity':{'tasks':20,'candidate_support':160,'independent_recorded_query_episodes':40,'eligible_two_model_pairs_per_task_by_layout':16,'third_model_disjoint_from_pool':0},'metadata_counts':{'all_structurally_inspected':46,'old_dev_exposed':13,'unassigned':33,'exact_one_initial_read_anchor':20,'two_anchors':10,'zero_anchors':3,'prefixes':hist,'prefixes_absent_from_seen':new,'ids_in_novel_prefixes':4,'verified_independent_families':None},'admission_gaps':['The single shared pre-write read binds one observed object and response across all 10 runs; entire initial states have not thereby been shown identical.','Seven title prefixes are proxies. Four IDs span three prefixes absent from the prior 13. These are neither four certified independent tasks nor a certified family-held-out cohort. Freeze duplicate scenario/object and family checks, endpoints, reference process and attrition before any confirmatory use; independent labels and error-category denominators are unavailable here.','This is new case capacity from the already used STATE source, not an independent new corpus, a third-model test or evidence that the success threshold is powered. The v29 formal task and family weighting rules still apply.']},'result_values_read':False}
if __name__=='__main__':
    r=run();p=HERE/'readiness.json';raw=(json.dumps(r,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==raw
    else:p.write_bytes(raw)
    print(sha256(raw).hexdigest(),r['v19']['distinct_models_in_selected_per_arm'],r['v19']['unique_visible_sha256'],r['v19']['same_support_trial_number_across_two_models_per_arm'])
