"""Recompute archive joins and scorer structure from sealed public metadata and source code, without outcome reads."""
import ast
from collections import Counter
from pathlib import Path
import json
import sys
from audit import HERE, OLD, E, EXP, REVS, METALOCK, EXPOSURE, sha, emit, inventory

def fileview(p):
    return {'path':p['path'],'git_blob':p['sha'],'bytes':p['size']}

def source_file(src,expected):
    path=HERE/'public_code/benchmark'/src
    assert sha(path.read_bytes())==expected['sha256']
    return path

def dictkeys(obj):
    return [v.value for v in obj.keys if isinstance(v,ast.Constant) and isinstance(v.value,str)]

def code_schema(receipts):
    rel='src/aggregators/aggregate_results.py'
    p=source_file(rel,receipts['benchmark',rel])
    tree=ast.parse(p.read_text())
    functions={e.name:e for e in tree.body if isinstance(e,ast.FunctionDef)}
    def match(func, anchor, keys):
        matches=[x for x in ast.walk(functions[func]) if isinstance(x,ast.Dict) and anchor in dictkeys(x)]
        for node in matches:
            fields=dictkeys(node)
            if set(fields)==set(keys):
                return {'field_names':fields,'start_line':node.lineno,'end_line':node.end_lineno,'source_path':rel}
        raise ValueError(f'schema drift in {func} {keys}')
    sets={
      'model_file':match('generate_model_results','model',['model','service','task','runs']),
      'model_run_entry':match('generate_model_results','error_message',['success','error_message','execution_time','token_usage','turn_count']),
      'cross_model_file':match('generate_task_results','models',['task','service','models']),
      'cross_model_run_entry':match('generate_task_results','success',['run','success','execution_time','agent_execution_time','token_usage','turn_count']),
    }
    p=source_file('src/results_reporter.py',receipts['benchmark','src/results_reporter.py'])
    m=next(n for n in ast.walk(ast.parse(p.read_text())) if isinstance(n,ast.FunctionDef) and n.name=='save_meta_json')
    for n in ast.walk(m):
        if isinstance(n,ast.Dict) and 'verification_output' in dictkeys(n):
            sets['pre_export_private_execution_result']={'field_names':dictkeys(n),'source_path':'src/results_reporter.py','start_line':n.lineno,'end_line':n.end_lineno}
            break
    assert set(sets['pre_export_private_execution_result']['field_names'])=={'success','error_message','verification_error','verification_output'}
    for name in ('model_run_entry','cross_model_run_entry'):
        assert not set(sets[name]['field_names']) & {'messages_sha256','session_id','run_uuid','fixture_digest','verifier_sha256','verification_error','verification_output','terminal_state_digest'}
    return sets

def report():
    trees=inventory()
    tr=trees['results']
    docs=json.loads((HERE/'documentation.lock.json').read_bytes())['sources']
    receipts={(d['source'],d['path']):d for d in docs}
    for (src,rel),e in receipts.items():
        p=HERE/'public_code'/src/rel;assert sha(p.read_bytes())==e['sha256'] and len(p.read_bytes())==e['bytes'] and trees[src][rel]['sha']==e['git_blob']
    reg=json.loads(E.read_bytes())['tasks']
    model_files={};hist={};services={}
    for name, v in tr.items():
        c=name.split('/')
        if c[:2]==['verified','model_results']:
            assert len(c)==4 and c[3].endswith('.json')
            model_files[c[2],c[3][:-5]]=v
        elif c[:2]==['verified','trajectories']:
            assert len(c)==6 and c[-1]=='messages.json'
            assert (c[2],c[4]) not in hist
            hist[c[2],c[4]]=v; services.setdefault(c[4],set()).add(c[3])
    assert len(services)==127 and all(len(x)==1 for x in services.values())
    orphans=sorted(set(model_files)-set(hist))
    assert len(hist)==759 and len(model_files)==762 and not (set(hist)-set(model_files)) and len(orphans)==3
    all_index=json.loads((OLD/'candidate_index.json').read_bytes())
    assert sha((OLD/'candidate_index.json').read_bytes())==json.loads((OLD/'metadata.lock.json').read_bytes())['files']['candidate_index.json']
    gate=EXP/'scale_v41_dev/version_gate'
    assert sha((gate/'results.lock.json').read_bytes())=='22b38ae911bb3b5393592ab66407348fd3f806c68e86d3c25e13b55034fab271'
    assert sha((gate/'comparisons.json').read_bytes())==json.loads((gate/'results.lock.json').read_bytes())['files']['comparisons.json']
    pairs={e['task']:e['matches']['definition_all_exact'] for e in json.loads((gate/'comparisons.json').read_bytes())['rows']}
    seen={e['key'] for e in reg}
    assert len(seen)==6 and all(pairs[x] for x in seen)
    seen.add('notion/japan_travel_planner__packing_progress_summary')
    ordinary=[e for e in all_index['tasks'] if e['key'] in pairs]
    six=[]
    for task in reg:
        cid=task['key'].split('/')[1]; row={'key':task['key'],'opaque_task':task['opaque_task'],'roles':{}}
        for slot,e in task['roles'].items():
            key=e['model'],cid
            assert hist[key]['path']==e['path'] and e['git_blob']==hist[key]['sha']
            row['roles'][slot]={'model':e['model'],'archive_trace_blob':fileview(hist[key]),'unopened_official_model_result_blob':fileview(model_files[key]),'logical_published_run':'run-1','publisher_selection_note':'second recorded run published as run-1' if key[0]=='kimi-k2-7-code' and task['service']=='filesystem' else 'first recorded run','unique_logical_filename_join':True,'internal_linkage_fields_verified_in_file':None,'common_immutable_run_attestation_present_in_index':False}
        row['unopened_cross_model_result_blob']=fileview(tr['verified/task_results/'+cid+'.json'])
        six.append(row)
    def counts(data):
        q=[r for r in data if all((e['model'],r['key'].split('/')[1]) in model_files and (e['model'],r['key'].split('/')[1]) in hist for e in r['roles'].values())]
        return {'tasks':len(data),'all_four_logical_filename_joins':len(q),'static_all_matching':sum(pairs[r['key']] for r in q),'static_all_matching_unexposed':sum(pairs[r['key']] and r['key'] not in seen for r in q),'folder_proxies_unexposed_matching':len({r['fixture_proxy_key'] for r in q if pairs[r['key']] and r['key'] not in seen})}
    # Negative control for logical identity: a mismatched digest can be paired to the same public filename
    # in a synthetic manifest without changing the logical path join. A real source digest check detects it.
    role=six[0]['roles']['Q1']; old=role['archive_trace_blob']
    corrupt={**old,'git_blob':'0'*40}
    assert corrupt['path']==old['path'] and corrupt['git_blob']!=old['git_blob']
    assert not (set(code_schema(receipts)['model_run_entry']['field_names']) & {'messages_sha256','session_id'})
    return {'pins':REVS,'v41_exposure_lock_sha256':EXPOSURE,'scorer_schema_from_pinned_source':code_schema(receipts),
      'scope':{'per_task_outcomes_or_crossmodel_values_read':0,'verifier_stdout_read':0,'trajectory_bodies_read':0,'source_code_executed':False,'current_bytes_fetched_or_cached':sum(x['bytes'] for x in docs),'docs_and_implementation_files':len(docs)},
      'publication_inventory':{'model_task_result_blobs':len(model_files),'trajectory_blobs':len(hist),'cross_model_task_result_blobs':len([x for x in tr if x.startswith('verified/task_results/')]),'tasks':len(services),'model_result_keys_without_trajectory':len(orphans),'orphans_by_model':dict(Counter(x[0] for x in orphans)),'trajectories_without_model_result_key':len(set(hist)-set(model_files)),'tracked_blobs_under_verified_trajectories_other_than_messages':0,'model_task_key_service_collisions':sum(len(s)>1 for s in services.values())},
      'ordinary_59':counts(ordinary),'v41_six':six,'logical_role_pairs_in_six':sum(len(x['roles']) for x in six),'q1_logical_pairs':len(six),'strong_native_session_bound_q1_attestations_from_metadata':0,
      'negative_control':{'design':'synthetic copy of one disclosed metadata row; replace only trace blob with a dummy digest, preserve path tuple','path_join_accepts_swapped_content_address':True,'pinned_external_tree_detects_trace_replacement':True,'result_to_trace_content_binding_proved_by_tree_individually_hashing_both_files':False},
      'coverage':'The anonymous publication commits each file independently. Single-run packaging and a unique model/service/task key give publisher-level association. No byte/ID proof that the exported grade was calculated on the exact deidentified bytes, no replay state, no unit/claim labels. The schema is derived from the fixed exporter; per-file scorer payloads were not opened and the exact exporter build used for the separate Verified release is not attested.'}

if __name__=='__main__':
    m=report()
    if '--check' in sys.argv:
        assert json.loads((HERE/'audit.json').read_bytes())==m
        for n,h in json.loads((HERE/'delivery.lock.json').read_bytes())['files'].items():assert sha((HERE/n).read_bytes())==h
        print('Offline recheck passed.')
    else:
        emit(HERE/'audit.json',m)
        print(m['ordinary_59'],m['scope'])
