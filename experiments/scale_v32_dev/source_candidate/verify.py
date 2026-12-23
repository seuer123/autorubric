"""Verify the four registered archive identities, measured observations, and frozen release offline."""
import argparse
import json
from pathlib import Path
from register import HERE,EXP,D,write,register
from reference_keys import main as validate_keys


def read(name):
    return json.loads((HERE / (name+'.json')).read_bytes())


def derive():
    reg=read('registration.lock')
    assert D((HERE/'registration.lock.json').read_bytes())=='b822ae67803669e07e900cf3e37a6020433ef0c7e751ae9c3ac3104b4caeada1'
    native=read('native'); boundaries=read('boundaries')['roles']; ax=read('ax_properties')
    reference=read('reference_index'); blobs=read('blobs'); goal=read('public_task'); heads=read('headers')
    assert set(reg['roles'])==set(native['roles'])==set(blobs)==set(boundaries)==set(reference['keys'])==set(ax)=={'S1','S2','S3','Q1'}
    assert native['distinct']=={'model':4,'seed_sha256':1,'goal_sha256':1,'observable_sequence_sha256':4,'actions_sha256':4}
    assert native['start_distinct']=={'page_path_sha256':1,'normalized_tree_sha256':4,'title_sha256':1}
    first_controls=set()
    for role,data in native['roles'].items():
        assert blobs[role]['X-Repo-Commit']==reg['revision']
        assert blobs[role]['X-Linked-ETag'].strip('"')==data['raw_sha256']
        assert int(blobs[role]['X-Linked-Size'])==data['bytes']==heads[role]['bytes']
        assert data['model']==reg['roles'][role]['model'] and data['goal_sha256']==goal['goal_sha256']
        assert data['step_count']==data['native_nonempty_step_observations']==31 and data['actions']==30
        assert data['terminal_action_absent'] and data['outcome_fields_read']==0
        assert data['seed_sha256']==D(b'661')
        assert reference['keys'][role]['matched_annotation_rows']==1
        first=boundaries[role]['first']
        assert first['ax_has_catalog_label'] and all(first['visible_goal_column_labels_present'].values())
        first_controls.add(first['ax_schema_sha256'])
        for edge in ('first','last'):
            point=ax[role][edge]
            assert point['native_ax_object_nonempty'] and not point['sort_field_count'] and not point['sort_named_property_count']
            assert not boundaries[role][edge]['native_dom_present']
        assert all(not t['sort_parameters'] and not t['explicit_sort_state_text'] for t in data['sort_state_witnesses'])
    assert len(first_controls)==1 and reference['values_read']==0
    assert sum(reg['candidate_counts_by_level_split'].values())==118 and reference['all_workarena_bindable_keys']==472
    return {'task':reg['task'],'type':'predeclared_development_source_witness','appearance_in_official_split':'test',
            'metadata_task_class_ids':118,'metadata_class_ids_with_four_distinct_archives':118,'metadata_published_test_dev':[103,15],
            'body_checked_tasks':1,'remaining_bodies_unopened':117,'remaining_published_test_dev':[102,15],
            'distinct_models':4,'support_roles':3,'held_out_query_roles':1,'distinct_action_sequences':4,'distinct_observation_sequences':4,
            'same_user_goal_seed_and_comparable_initial_ui':True,'identical_complete_historical_fixture_proven':False,
            'snapshots_per_role':31,'actions_per_role':30,'four_role_raw_bytes_verified':sum(d['bytes'] for d in native['roles'].values()),
            'four_roles_with_unique_external_human_reference_key':4,'human_values_unsealed':0,
            'single_task_with_structural_three_support_one_query_and_independent_external_reference_keys':1,
            'tasks_certified_to_have_determinate_expert_outcomes':0,'tasks_with_positive_direct_native_three_column_sort_receipt_verified':0,
            'new_formal_cases_admitted':0,'three_support_plus_two_query_capacity_in_four_role_release':0,
            'model_scoring_requests':0,'environment_actions':0,
            'audit_scope':'Native URLs, accessible text, initial/terminal accessibility properties. Screenshot contents and historical backend implementation not established. No grade inferred.'}


def artifacts():
    return {p.name:D(p.read_bytes()) for p in sorted(HERE.iterdir()) if p.is_file() and p.name!='delivery.lock.json'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--seal',action='store_true'); args=parser.parse_args()
    register();validate_keys()
    out=derive()
    deps={str(path):D((EXP / path).read_bytes()) for path in ('scale_v27_dev/appworld_scope/explorer.py','scale_v2_dev/admission/web/structural_check.py')}
    if args.seal:
        write('status.json',out)
        write('delivery.lock.json',{'sha256':artifacts(),'relative_to_experiments_dependencies':deps})
    assert read('status')==out and read('delivery.lock')=={'sha256':artifacts(),'relative_to_experiments_dependencies':deps}
    print('offline verification passed',D((HERE/'delivery.lock.json').read_bytes()))
