"""Offline custody and support-quality counts. No task outcomes or Query roles."""
import argparse
from collections import Counter
import json
from pathlib import Path
from project import HERE,BASE,ROLES,registered,immutable
from projection import fmt,sha

REG='cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4'

def report():
    tasks,mh=registered(REG);out=[];flat=[]; grades=Counter();fails=[]
    norms=json.loads((HERE/'prompt_digests.json').read_bytes());assert norms['registration_sha256']==REG
    norms=norms['rows'];prompt_bytes=sum(x['bytes'] for x in norms.values())
    lock=json.loads((BASE/'registration.lock.json').read_bytes())
    assert set(lock['files'])=={'manifest.json','design.lock.json','prompt_trees.json'}
    for name,h in lock['files'].items():assert sha((BASE/name).read_bytes())==h
    for t in tasks:
        f=HERE/'cases'/(t['task']+'.json');s=json.loads(f.read_bytes());assert s['task']==t['task'] and s['registration_sha256']==REG and s['manifest_sha256']==mh
        assert s['prompt_source']['blob']==t['prompt']['blob']==norms[t['task']]['exact_git_blob'];assert s['prompt_sha256']==norms[t['task']]['sha256'];fails.extend(s['failures']);rd=[]
        for r in s['roles']:
            role=r['role'];assert role in ROLES and all(r['source'][k]==t['roles'][role][k] for k in ('blob','size','path','revision','repository'))
            ids={e['id']:e for e in r['events']};obs=[e for e in r['events'] if e['type']=='observation'];assert len(ids)==len(r['events'])==r['visible_event_count']
            assert sum(e['bound_prior_compatible_action'] and e['content_bytes']>0 for e in obs)==r['paired_nonempty_observations']
            assert all(isinstance(e['cause'],int) and ids[e['cause']]['type']=='action' and e['cause']<e['id'] for e in obs if e['bound_prior_compatible_action'])
            for anchor in r['public_prompt_anchors']:
                assert ids[anchor['id']]['type']=='observation' and ids[anchor['id']]['cause']==anchor['cause']
                assert len(anchor['ordered_trimmed_line_spans'])==len(s['nonempty_public_line_sha256'])>0
            record={'role':role,'provider':t['roles'][role]['provider'],'compressed_bytes':r['source']['size'],'decompressed_bytes':r['source']['decompressed_bytes'],'observed_actions':r['tool_action_count'],'native_observations':r['observation_count'],'bound_nonempty_observations':r['paired_nonempty_observations'],'all_tools_locally_paired':r['each_observed_tool_has_one_nonempty_receipt'],'explicit_finish':r['explicit_terminal_finish'],'observed_end':r['last_native_event'],'public_prompt_readback_all_lines':bool(r['public_prompt_anchors']),'prompt_readback_exact_bytes':any(a['contains_exact_prompt_bytes_as_utf8'] for a in r['public_prompt_anchors']),'issue_ids':r['structural_issues'],'normalized_visible':r['ordered_normalized_visible_sha256'],'post_prompt_segments':r['post_prompt_segment_count']}
            tools=[e for e in r['events'] if e['type']=='action' and e['kind'] not in {'message','finish','reject','agent_state_changed','change_agent_state'}]
            matched=Counter(e['cause'] for e in obs if e['bound_prior_compatible_action'] and e['content_bytes']>0)
            record['all_observed_tool_actions_have_exactly_one_bound_nonempty_receipt']=bool(tools) and all(matched[e['id']]==1 for e in tools)
            record['orphan_error_observation_ids']=[e['id'] for e in obs if e['kind']=='error' and e['cause'] is None]
            record['unpaired_tool_action_ids']=[e['id'] for e in tools if matched[e['id']]!=1]
            record['full_strict_event_pairing']=record['all_tools_locally_paired']
            record.update(source_git_blob=r['source']['blob'],action_kinds=[v['kind'] for v in r['events'] if v['type']=='action'],normalized_prompt_sha256=norms[t['task']]['normalized_prompt_sha256'] if r['public_prompt_anchors'] else None,prompt_readback_failure=None if r['public_prompt_anchors'] else 'public_nonempty_lines_not_found_in_one_native_receipt')
            rd.append(record);flat.append(record)
        pairs=s.get('duplicate_comparisons',[]);assert len(pairs)==len(rd)*(len(rd)-1)//2
        grades.update(v['result'] for v in pairs); n=len(rd); all3=lambda key:n==3 and all(v[key] for v in rd)
        out.append({'task':t['task'],'family':t['family'],'prompt_git_blob':t['prompt']['blob'],'normalized_prompt_sha256':norms[t['task']]['normalized_prompt_sha256'],'acquisition_projection_failures':s['failures'],'role_count':n,'verified_roles':rd,'all_three_read_back':all3('public_prompt_readback_all_lines'),'all_three_locally_paired':all3('all_tools_locally_paired'),'all_three_action_side_paired':all3('all_observed_tool_actions_have_exactly_one_bound_nonempty_receipt'),'all_three_explicit_finish':all3('explicit_finish'),'all_three_have_post_prompt_segments':all3('post_prompt_segments'),'distinct_normalized_all_three':n==3 and len({v['normalized_visible'] for v in rd})==3,'three_pair_comparisons_all_observably_different_routes':len(pairs)==3 and all(p['result']=='observably_different_routes' for p in pairs),'terminal_mask':[v['role'] for v in rd if v['explicit_finish']],'local_failure_roles':[v['role'] for v in rd if not v['all_tools_locally_paired']],'same_first_user_message':s.get('first_user_message_byte_identical_all_roles',False),'same_entire_prompt_receipt':s.get('full_readback_receipts_byte_identical_across_all_roles',False),'pair_results':[v['result'] for v in pairs]})
    keys=['all_three_read_back','all_three_locally_paired','all_three_action_side_paired','all_three_explicit_finish','all_three_have_post_prompt_segments','distinct_normalized_all_three','three_pair_comparisons_all_observably_different_routes','same_first_user_message','same_entire_prompt_receipt']
    return {'stage':'development support-only audit','registration_sha256':REG,'manifest_sha256':mh,'registered_tasks':len(tasks),'acquired_roles':len(flat),'acquisition_projection_failures':fails,'total_observed_tool_actions':sum(v['observed_actions'] for v in flat),'total_observations':sum(v['native_observations'] for v in flat),'total_bound_nonempty_observations':sum(v['bound_nonempty_observations'] for v in flat),'role_counts':{k:sum(bool(v[k]) for v in flat) for k in ('all_tools_locally_paired','all_observed_tool_actions_have_exactly_one_bound_nonempty_receipt','explicit_finish','public_prompt_readback_all_lines','prompt_readback_exact_bytes','post_prompt_segments')},'task_counts':{k:sum(v[k] for v in out) for k in keys},'all_three_readback_paired_finished_distinct_routes_tasks':[v['task'] for v in out if all(v[k] for k in ('all_three_read_back','all_three_locally_paired','all_three_explicit_finish','three_pair_comparisons_all_observably_different_routes'))],'all_three_action_paired_readback_finished_different_routes_tasks':[v['task'] for v in out if all(v[k] for k in ('all_three_read_back','all_three_action_side_paired','all_three_explicit_finish','three_pair_comparisons_all_observably_different_routes'))],'pair_comparisons':dict(grades),'source_bytes_across_36_supports':sum(v['compressed_bytes'] for v in flat),'unique_public_prompt_bytes':prompt_bytes,'successful_source_response_payload_bytes_including_second_prompt_pass':sum(v['compressed_bytes'] for v in flat)+2*prompt_bytes,'source_response_counts':{'unique_support':len(flat),'unique_prompt':len(norms),'second_pass_prompt':len(norms),'model_calls':0},'rows':out,'new_query_bodies_read':0,'new_evaluation_bodies_read':0}

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--seal',action='store_true');a.add_argument('--report',action='store_true');x=a.parse_args();r=report();p=HERE/'summary.json'
    if x.seal or x.report:immutable(p,fmt(r))
    assert p.read_bytes()==fmt(r)
    if not x.report:
        files=['README.md','project.py','projection.py','prompt_digest.py','prompt_digests.json','verify.py','summary.json']+[str(f.relative_to(HERE)) for f in sorted((HERE/'cases').glob('*.json'))]
        lock={'registration_sha256':REG,'manifest_sha256':r['manifest_sha256'],'files':{f:sha((HERE/f).read_bytes()) for f in files},'registered_tasks':r['registered_tasks'],'acquired_roles':r['acquired_roles']}
        if x.seal:immutable(HERE/'delivery.lock.json',fmt(lock))
        assert json.loads((HERE/'delivery.lock.json').read_bytes())==lock
    print(json.dumps({k:v for k,v in r.items() if k not in {'rows','manifest_sha256','registration_sha256'}},ensure_ascii=False))
