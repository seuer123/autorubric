"""Offline verification; never accesses any trajectory body. Optional --seal on first delivery."""
from pathlib import Path
import json,sys
from collections import Counter,defaultdict
from inventory import HERE,H,P,save

def load(n):return json.loads((HERE/n).read_bytes())
def check():
    assert H((HERE/'protocol.json').read_bytes())==load('registration.lock.json')['files']['protocol.json']
    z=load('pilot.lock.json');release=load('inventory.json');assert H((HERE/'pilot.lock.json').read_bytes())==release['pilot_lock_sha256']
    assert H((HERE/'source_index.json').read_bytes())==z['source_index_sha256']
    data=load('source_index.json')['archives']; taskmaps={}
    for role,source in data.items():
        spec=P['roles'][role]
        assert spec['repository']==source['repo'] and spec['revision']==source['revision']
        assert source['sha256']==source['manifest_model_file_sha256'] and source['path']=='global_step_100/trajectories.jsonl'
        offs=0
        for row in source['archive_rows']:
            assert row['offset']==offs and row['length']>0 and len(row['line_sha256'])==64
            offs+=row['length']
        assert offs==source['bytes'] and sum(r['steps_structural'] for r in source['archive_rows'])==sum(r['occurrences'] for r in source['step_schema'])
        assert len(source['step_schema'])==1 and set(source['step_schema'][0]['keys'])=={'action_text','is_action_valid','done','reward','step'}
        taskmaps[role]={r['id']:r for r in source['archive_rows']}
        assert len(taskmaps[role])==source['top_schema'][0]['rows']==500 and set(taskmaps[role])==set(range(500))
    assert len({s['eval_provenance']['eval_harness_tree'] for s in data.values()})==1
    groups=defaultdict(list)
    for i in range(500):
        assert len({m[i]['goal_json_sha256'] for m in taskmaps.values()})==1
        groups[taskmaps['S1'][i]['goal_json_sha256']].append(i)
    singleton=sum(len(ids)==1 for ids in groups.values()); doubled=sorted(ids for ids in groups.values() if len(ids)>1)
    assert len(groups)==495 and all(len(x)==2 for x in doubled) and len(doubled)==5
    task=z['env_index'];g=z['goal_json_sha256'];assert task==53 and groups[g]==[task]
    supports=['S1','S2','S3'];div=Counter(len({taskmaps[r][i]['steps_structural'] for r in supports}) for i in range(500))
    assert all(len({taskmaps[r][i]['line_sha256'] for r in supports})==3 for i in range(500))
    end={}
    for role in data:
        f='pilot/'+('query' if role=='Q1' else 'support')+'/'+role+'.json';p=load(f)
        assert p['source_row_sha256']==z['roles'][role]['line_sha256']==taskmaps[role][task]['line_sha256']
        assert len(p['steps'])==taskmaps[role][task]['steps_structural'] and p['episode_id']==task and p['public_goal_sha256']==g
        assert [s['step'] for s in p['steps']]==list(range(len(p['steps'])))
        assert all(s['extraction'] in ('action_tag','literal_action_tag') for s in p['steps'])
        assert all(set(s['agent_channel_tag_counts'])=={'think','action'} for s in p['steps'])
        end[role]={'steps':len(p['steps']),'last_action':p['steps'][-1]['terminal_action_kind'],
                   'last_valid':p['steps'][-1]['harness_is_action_valid'],'last_done':p['steps'][-1]['harness_done'],
                   'steps_with_done':sum(s['harness_done'] for s in p['steps']),'submitted_buy':sum(s['terminal_action_kind']=='buy_now' for s in p['steps'])}
    out={'task_slots':500,'distinct_goal_digests':len(groups),'singleton_goal_slots':singleton,'duplicated_goal_id_pairs':doubled,
         'role_count':4,'support_policy_variants':3,'support_foundation_families':len({P['roles'][r]['base_family'] for r in supports}),
         'slots_with_three_named_support_policies':500,'slots_with_three_distinct_support_base_models':0,
         'different_named_family_heldout_query_slots':500,'distinct_support_step_lengths_histogram':dict(div),
         'term_screened_unique_safe_candidate_slots_before_manual_check':load('intersection.json')['registered_pilot_candidate_count'],
         'all_file_step_count':sum(s['step_schema'][0]['occurrences'] for s in data.values()),
         'explicit_environment_page_or_order_response_fields':0,'dev_ids':[task],
         'remaining_metadata_only_ids':[i for i in range(500) if i!=task],'remaining_distinct_goal_hashes':len(groups)-1,
         'dev_remaining_id_overlap':0,'dev_remaining_goal_hash_overlap':0,
         'formal_holdout_newly_registered':False,'publisher_train_eval_disjointness':'unverified for these checkpoints; archive integer env_index alone is not an upstream split-to-goal or train manifest',
         'independent_query_goal_compliance_verifiable_in_inspected_pilot':[0,1],
         'heldout_purchase_occurrence_verifiable_in_inspected_pilot':[0,1],
         'inspected_heldout_record_end_flag_verifiable':[1,1],'terminal_evidence':end,
         'qualification':'Other 499 Query action texts stayed unopened. Files carry explicit status flags but no independently typed observation, page, purchased SKU, options or price at any step. A model-written action_text is not an environment receipt. No claim of 500 proven orders or 500 independent environments.'}
    if '--seal' in sys.argv:save('evidence_summary.json',out)
    else:assert json.loads(json.dumps(out))==load('evidence_summary.json')
    return out
if __name__=='__main__':
    o=check()
    if '--seal' in sys.argv:
        choices=['protocol.json','registration.lock.json','pilot.lock.json','source_index.json','intersection.json','inventory.json',
                 'inventory.py','pilot.py','verify.py','README.md','evidence_summary.json','publisher_metadata.json']
        choices+=[str(x.relative_to(HERE)) for x in sorted((HERE/'pilot').rglob('*.json'))]
        save('delivery.lock.json',{'files':{n:H((HERE/n).read_bytes()) for n in choices},'prior_project_json_sha256':H((HERE.parents[1]/'scale_v2_dev/source_expansion/project_json.py').read_bytes())})
    lock=load('delivery.lock.json')
    assert all(H((HERE/name).read_bytes())==v for name,v in lock['files'].items())
    assert H((HERE.parents[1]/'scale_v2_dev/source_expansion/project_json.py').read_bytes())==lock['prior_project_json_sha256']
    print('500 aligned slots, 495 distinct text hashes, 3 policies from one Support base, 1 isolated Query pilot, 0/1 independent item/price receipts.')
    print('summary SHA',H((HERE/'evidence_summary.json').read_bytes()),'delivery SHA',H((HERE/'delivery.lock.json').read_bytes()))
