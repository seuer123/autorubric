"""Role-addressed ORO extraction; reads only the 57 expressly registered environment histories."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import sys
from time import perf_counter
from prepare import *

AUTH = HERE.parent/'admission.lock.json'
ROOT_ROSTER = HERE.parent/'roster.json'
WROTE = {'add_to_cart','remove_from_cart','place_test_order','decline','decline_order'}
READ = {'search','filter','compare','inspect_stock','get_cart','view_cart','get_product_details'}

def admission_guard(digest):
    if not AUTH.is_file() or hfile(AUTH)!=digest:
        raise ValueError('The supplied root design digest does not match.')
    lock=load(AUTH)
    key=str(ROOT_ROSTER.relative_to(PROJECT))
    if hfile(ROOT_ROSTER)!=lock['files'][key]:raise ValueError('Unbound root roster.')
    mine=roster()
    assert mine==load(HERE/'roster.json')
    bound=load(ROOT_ROSTER)['tasks']; expected={r['task']:r for r in mine['tasks']}
    assert len(bound)==19 and set(expected)=={r['task'] for r in bound}
    for row in bound:
        r=expected[row['task']]
        assert r['held_out_query_identity_only']==identity(row['held_out_query'])
        assert list(r['roles'].values())==[identity(s) for s in row['support_pool']]
    return mine

def modules():
    sys.path.insert(0,str(V30))
    from query_materials import check_native,src
    return check_native,src

def native_rows(db, asset, row, role):
    if role not in SLOTS: raise ValueError('Unregistered role.')
    ident=row['roles'][role]; q=row['held_out_query_identity_only']
    assert ident['episode']!=q['episode'] and not set(ident['models_observed'])&set(q['models_observed'])
    # The lowest level access has task, episode, actor, version, run and channel filters.
    # Evaluation, inference, rewards and private control tracks never enter the projection.
    rows=db.execute("""SELECT list_transform(steps,s->struct_pack(
       step_id:=s.step_id,source:=s.source,message:=s.message,
       calls:=list_transform(s.tool_calls,c->struct_pack(id:=c.tool_call_id,name:=c.function_name,arguments:=c.arguments_json)),
       receipts:=list_transform(s.observation_results,o->struct_pack(id:=o.source_call_id,body:=o.content))))
       FROM read_parquet(?) WHERE task_id=? AND episode_result_id=? AND agent_id=?
       AND agent_version_id=? AND eval_run_id=? AND track='environment'""",
       [str(asset),row['task'],ident['episode'],ident['agent'],ident['agent_version'],ident['run_id']]).fetchall()
    if len(rows)!=1 or not rows[0][0]:raise ValueError('missing_or_ambiguous_environment_history')
    return rows[0][0]

def prewrite_fingerprints(events):
    calls={};first_write=None; reads=[]
    for eid,actor,body in events:
        if not isinstance(body,dict):continue
        op=body.get('tool')
        if actor=='assistant' and op:
            calls[eid]=body.get('arguments')
            if op in WROTE and first_write is None:first_write=eid
        elif actor=='tool' and op in READ and first_write is None:
            assert body['for'] in calls
            reads.append({'call':body['for'],'receipt':eid,'tool':op,
                          'argument_result_sha256':hashobj([op,calls[body['for']],body['result']])})
    return {'first_observed_cart_or_order_write':first_write,'prewrite_read_receipts':reads,
            'runtime_full_initial_snapshot_certified':False}

def features_record(features):
    return {'coverage':sorted(features.coverage),'factors':sorted(features.factors),
            'item_states':[{'item':list(sku),'observations':obs} for sku,obs in sorted(features.item_states.items())]}

def prepare_role(row, role, raw, check, src, policy, psha, filehash):
    assert all(s['source'] in ('user','agent') for s in raw if s['message']),'unexpected_public_actor'
    assert all(o['id'] and o['body'] for s in raw for o in s['receipts'] or []),'unbound_native_receipt'
    ev,actions=src.collect(raw); assert {'user','tool'}<={x[1] for x in ev}
    audit=check(ev)
    view,om=src.projection(ev,actions,role)
    assert [x[0] for x in view['events']]==[x[0] for x in ev]
    qgoal=next(x[2] for x in ev if x[1]=='user')
    meta=row['source_metadata']; ident=row['roles'][role]
    record={'task':row['task'],'role':role,'episode':ident['episode'],'goal':qgoal,'policy':policy,'view':view,
            'source_binding':{'identity':ident,'published_source_task_sha256':meta['role_source_row_sha256'],
                'publisher_config_sha256':meta['publisher_config_sha256'],'environment_archive_sha256':filehash,
                'policy_sha256':psha,'policy_origin':'historical research-side public shopping policy, scale_v30_dev/oro_intake/protocol.json; not a historical simulator attest',
                'visible_native_events_sha256':hashobj(ev),'native_selected_field_sha256':hashobj(raw),
                'projection_sha256':hashobj(view),'explicit_catalog_omissions':om,**audit,**prewrite_fingerprints(ev)}}
    return record,src.describe(ev,actions)

def main(digest):
    mine=admission_guard(digest)
    check,src=modules()
    table,=[r for r in load(BASE/'trace_manifest.json')['files'] if r['table']=='trajectories']
    from materials import CACHE
    asset=CACHE/table['path']
    assert hfile(asset)==table['sha256'] and asset.stat().st_size==table['bytes']
    p=V30/'protocol.json'; proto=load(p); policy=proto['policy']; ps=hashobj(policy)
    cap=proto['limits']['projected_track_bytes'];assert cap==73000 and proto['limits']['request_bytes']==COMMON_CAP
    admitted={};choices={};all_features={};files={};costs={}; start=perf_counter()
    with src.duckdb.connect() as db:
        for row in mine['tasks']:
            task=row['task']; tracks={}; evid={}; role_meta={}; t0=perf_counter();outcome={}; native_rows_returned=0
            for slot in SLOTS:
                try:
                    raw=native_rows(db,asset,row,slot)
                    native_rows_returned+=1
                    rec,fx=prepare_role(row,slot,raw,check,src,policy,ps,table['sha256'])
                    b=rec['source_binding']
                    filename=f'support/{task}/{slot}.json';save(HERE/filename,rec);files[filename]=hfile(HERE/filename)
                    role_meta[slot]={'status':'observed','file':filename,'sha256':files[filename],
                        'visible_sha256':b['visible_native_events_sha256'],'initial_request_sha256':b['initial_request_sha256'],
                        'projection_sha256':b['projection_sha256'],'projection_bytes':len(wire(rec['view'])),
                        'exceeds_legacy_73000':len(wire(rec['view']))>cap,'prewrite_read_receipts':len(b['prewrite_read_receipts']),
                        'events':len(rec['view']['events']),'catalog_omissions':b['explicit_catalog_omissions']}
                    tracks[slot]=rec;evid[slot]=fx
                except (ValueError,AssertionError,KeyError) as exc:
                    why=str(exc)
                    allowed={'missing_or_ambiguous_environment_history','unexpected_public_actor','unbound_native_receipt','out_of_scope_tool','out_of_scope_request','environment includes disallowed evaluation-shaped key'}
                    role_meta[slot]={'status':'unavailable','reason':why if why in allowed else 'native_structure_or_receipt_linkage'}
            first={v['initial_request_sha256'] for v in role_meta.values() if v['status']=='observed'}
            unique_evs={v['visible_sha256'] for v in role_meta.values() if v['status']=='observed'}
            all_present=len(tracks)==3
            same=all_present and len(first)==1
            ready=same and len(unique_evs)==3
            t1=perf_counter();pair_measure=[]
            if ready:
                chosen=src.choose(task,evid,{s:row['roles'][s] for s in SLOTS})
                assert len(chosen['pairs'])==3
                for a,b in combinations(SLOTS,2):
                    rel=[tracks[a]['view'],tracks[b]['view']]
                    pair_measure.append({'pair':[a,b],'two_view_bytes_only':len(wire(rel)),
                        'minimum_exceeds_160k':len(wire(rel))>COMMON_CAP})
                outcome={**{k:chosen[k]['pair'] for k in ('coverage','evidence','random')},'pairs':chosen['pairs'],'changed':chosen['changed']}
            hashes=[{(r['tool'],r['argument_result_sha256']) for r in v['source_binding']['prewrite_read_receipts']} for v in tracks.values()]
            shared=sorted(set.intersection(*hashes)) if all_present else []
            admitted[task]={'roles':role_meta,'ready':ready,'exact_initial_goal_equal_among_three_supports':same,
               'initial_request_sha256':next(iter(first)) if same else None,'distinct_visible_histories':len(unique_evs),
               'same_first_read_is_full_state':False,'prewrite_receipt_fingerprints_shared_across_three':shared,
               'query_equality':'pending separate blind join on first-user SHA and native-event hash','pair_sizes':pair_measure}
            choices[task]={'eligible_pairs':len(outcome.get('pairs',[])),'pool_count':len(tracks),**outcome}
            all_features[task]={s:features_record(fx) for s,fx in evid.items()}
            costs[task]={'fetched_environment_rows':native_rows_returned,'projected_bytes':sum(v.get('projection_bytes',0) for v in role_meta.values()),
                'preprocessing_seconds':t1-t0,'pair_selection_and_size_seconds':perf_counter()-t1}
    for n,obj in [('admission.json',{'tasks':admitted}),('selection.json',{'tasks':choices}),('features.json',{'tasks':all_features})]:
        save(HERE/n,obj);files[n]=hfile(HERE/n)
    cost={'by_task':costs,'elapsed_seconds':perf_counter()-start,'model_calls':0,'network_bytes':0,'shared_reused_parquet_bytes':asset.stat().st_size}
    if not (HERE/'selection_costs.json').exists():save(HERE/'selection_costs.json',cost)
    files['selection_costs.json']=hfile(HERE/'selection_costs.json')
    for n in ('prepare.py','support.py','roster.json','preparation.lock.json'):files[n]=hfile(HERE/n)
    save(HERE/'support.lock.json',{'files':files,'root_design_sha256':digest,'query_bodies_read':0,'policy_source_file_sha256':hfile(p)})
    print('tasks',len(admitted),'Support-ready',sum(x['ready'] for x in admitted.values()),'lock',hfile(HERE/'support.lock.json'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--activate-design-sha256',required=True);args=p.parse_args()
    main(args.activate_design_sha256)
