"""Reuse v24 eligibility, ranking and amount caps offline. Generate complete same-task candidate views."""
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from time import monotonic_ns,process_time_ns
from query_materials import HERE,EXP,cfg,h,src,verify_reg,check_native

def native_bulk(db,asset,task,pool):
    ids=[p['episode'] for p in pool];assert len(set(ids))==len(ids)
    rows=db.execute("""SELECT episode_result_id,agent_id,agent_version_id,eval_run_id,list_transform(steps,s -> struct_pack(
       step_id := s.step_id, source := s.source, message := s.message,
       calls := list_transform(s.tool_calls,c -> struct_pack(id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
       receipts := list_transform(s.observation_results,o -> struct_pack(id := o.source_call_id, body := o.content))))
       FROM read_parquet(?) WHERE task_id=? AND track='environment' AND episode_result_id=ANY(?)""",
       [str(asset),task,ids]).fetchall()
    result={}
    for eid,a,v,r,steps in rows:
        assert eid not in result
        result[eid]=(a,v,r,steps)
    return result

def metadata(db,asset,task):
    rows=db.execute("""SELECT episode_result_id,agent_id,agent_version_id,eval_run_id,
      list(DISTINCT lower(trim(s.model_name))) FILTER(WHERE s.source='agent' AND s.model_name IS NOT NULL)
      FROM read_parquet(?), unnest(steps) as t(s) WHERE task_id=? GROUP BY ALL""",[str(asset),task]).fetchall()
    return {(e,a,v,r):sorted({src.ALIASES.get(m,m) for m in mods or [] if m}) for e,a,v,r,mods in rows}

def main():
    wall=monotonic_ns();cpu=process_time_ns();verify_reg();assets=src.assets();rr=cfg.load(HERE/'roster.json')
    cap=cfg.load(HERE/'protocol.json')['limits']['projected_track_bytes'];index=cfg.load(cfg.ORO/'trace_manifest.json')
    hold=rr['tasks'];episodes={r['held_out_query']['episode'] for r in hold};authors={r['held_out_query']['agent'] for r in hold};models={m for r in hold for m in r['held_out_query']['models_observed']}
    supports={};selection={};sources={}; timing={};statuses={}; num_native=0
    with src.duckdb.connect() as db:
        for row in hold:
            task=row['task'];q=row['held_out_query'];rstart=process_time_ns(); rejected=Counter()
            pool=src.support_pool(db,assets['inference_trajectories'],row,rejected)
            metas=metadata(db,assets['inference_trajectories'],task)
            def model_verified(identity):return metas.get(tuple(identity[k] for k in ('episode','agent','agent_version','run_id')))==identity['models_observed']
            assert model_verified(q),'Q model signature changed'
            assert all(model_verified(m) for m in pool),'S model signature changed'
            assert episodes.isdisjoint({w['episode'] for w in pool})
            edata=native_bulk(db,assets['trajectories'],task,pool);num_native+=len(edata)
            qmeta=cfg.load(HERE/'query_admission.json')[task]; qitem=cfg.load(HERE/'query_index.json').get(task,{})
            tracks={};views={};features={};seen=set();excluded=[];slots_all=[]
            init_hist=Counter();visible_events=0;projected_bytes=0
            for i,w in enumerate(pool,1):
                slot=f'S{i:02d}';slots_all.append(slot);reason=None
                if w['episode'] not in edata:reason='missing_environment_row'
                else:
                    a,v,run,steps=edata[w['episode']]
                    assert (a,v,run)==tuple(w[k] for k in ('agent','agent_version','run_id'))
                    assert w['agent']!=q['agent'] and set(w['models_observed']).isdisjoint(q['models_observed'])
                    try:
                        assert {s['source'] for s in steps if s['message']}<={'user','agent'},'unexpected_public_actor'
                        assert all(o['id'] and o['body'] for s in steps for o in s['receipts'] or []),'unbound_native_receipt'
                        ev,acts=src.collect(steps); assert {'user','tool'}<={e[1] for e in ev}
                        audit=check_native(ev)
                        view,om=src.projection(ev,acts,'historical_1');size=len(src.wire(view));vis=h(ev)
                        if size>cap:reason='projected_trace_byte_limit'
                        elif vis in seen:reason='visible_duplicate'
                        elif vis==qitem.get('visible_sha256'):reason='exact_query_duplicate'
                        elif audit['initial_request_sha256']!=qmeta.get('initial_request_sha256'):reason='initial_public_request_different'
                    except (ValueError,AssertionError,KeyError) as exc:
                        reason=str(exc) if str(exc) in ('out_of_scope_tool','out_of_scope_request','unexpected_public_actor','unbound_native_receipt','environment includes disallowed evaluation-shaped key') else 'failed_source_receipt_linkage'
                if reason:
                    rejected[reason]+=1;entry={'slot':slot,'episode':w['episode'],'reason':reason}
                    if reason=='projected_trace_byte_limit':entry['bytes']=size
                    excluded.append(entry);continue
                seen.add(vis);views[slot]={'id':slot,'events':view['events']};features[slot]=src.describe(ev,acts)
                tracks[slot]={'identity':w,'visible_sha256':vis,'projection_bytes':size,'omissions':om,'projected_events_sha256':h(view['events']),'initial_request_sha256':audit['initial_request_sha256'],'all_visible_user_turns_sha256':audit['all_visible_user_turns_sha256'],'visible_event_count':len(ev)}
                init_hist[audit['initial_public_request_sha256'] if 'initial_public_request_sha256' in audit else audit['initial_request_sha256']]+=1
                visible_events+=len(ev);projected_bytes+=size
            prep=process_time_ns();identities={k:r['identity'] for k,r in tracks.items()}
            safe=[(a,b) for (a,x),(b,y) in combinations(identities.items(),2) if x['agent']!=y['agent'] and set(x['models_observed']).isdisjoint(y['models_observed'])]
            option=src.choose(task,features,identities) if len(tracks)>=3 and len(safe)>=2 else None
            choice={k:(option[k]['pair'] if option else []) for k in ('random','coverage','evidence')}
            if option:assert {tuple(x['pair']) for x in option['pairs']}=={tuple(sorted(x)) for x in safe}
            choice.update(pool_count=len(tracks),eligible_pairs=len(safe),changed=option['changed'] if option else None,missing_reason=None if option else 'insufficient distinct candidates or pairs')
            gs=[w for w in pool if w['agent'] not in authors and models.isdisjoint(w['models_observed'])]
            detail={'tracks':tracks,'metadata_candidates':len(pool),'rejected':dict(rejected),'exclusions':excluded,'all_choices':option,
                'query_identity_metadata_only':q,'global_exclusion_metadata_only':{'episodes':len(gs),'distinct_model_signatures':len({tuple(z['models_observed']) for z in gs})}}
            selection[task]=choice;supports[task]=views;sources[task]=detail
            statuses[task]={'enrolled':True,'support_candidates':len(tracks),'candidate_models':len({tuple(x['models_observed']) for x in identities.values()}),'candidate_agents':len({x['agent'] for x in identities.values()}),'eligible_pairs':len(safe),'query_roles':int(task in cfg.load(HERE/'query_index.json')),'initial_request_verified':bool(tracks) and len(init_hist)==1,'admitted':bool(option and task in cfg.load(HERE/'query_index.json')),'excluded_slots':len(excluded)}
            timing[task]={'common_pool_projection_bytes':projected_bytes,'visible_events':visible_events,'eligible_pairs':len(safe),'preprocess_cpu_ns':prep-rstart,'selector_joint_cpu_ns':process_time_ns()-prep,'common_fetched_archive_bytes':sum(f['bytes'] for f in index['files'])}
            print(task,len(tracks),len(safe),len(edata),flush=True)
    totals={'tasks':len(hold),'pool_roles':sum(len(x) for x in supports.values()),'eligible_pairs':sum(s['eligible_pairs'] for s in statuses.values()),'exported_roles':sum(map(len,supports.values())),'changed':sum(x['changed'] is True for x in selection.values()),'ineligible':[t for t,s in statuses.items() if not s['admitted']],'excluded_counts':dict(sum((Counter(v['rejected']) for v in sources.values()),Counter())),'source_bytes':sum(f['bytes'] for f in index['files']),'query_bodies_decoded_in_support_preparation':0,'model_calls':0,'network_bytes':0,'support_native_environment_rows_examined':num_native}
    cfg.put('supports.json',supports);cfg.put('selection.json',{'tasks':selection,'totals':totals});cfg.put('support_sources.json',{'tasks':sources,'original_assets':index['files'],'role_scope':'Episode/agent/model exclusion within task; no held-out episode can enter any Support pool. Enforces aligned initial public task text without reading Query bodies here. All accepted candidate views retained, including unused selected-pair alternatives.'});cfg.put('admission.json',{'tasks':statuses,'totals':totals})
    cost={'totals':totals,'by_task':timing,'elapsed_ms':(monotonic_ns()-wall)/1e6,'cpu_ms':(process_time_ns()-cpu)/1e6,'downloads_this_stage':0}
    if not (HERE/'selection_costs.json').exists():cfg.put('selection_costs.json',cost)
    else:
        old=cfg.load(HERE/'selection_costs.json');assert old['totals']==totals
        for t,v in timing.items():assert all(old['by_task'][t][k]==v[k] for k in ('common_pool_projection_bytes','visible_events','eligible_pairs'))
    part=['register.py','query_materials.py','support_materials.py','registration.lock.json','protocol.json','roster.json','supports.json','selection.json','support_sources.json','selection_costs.json','admission.json']
    print('support seal',cfg.put('support.lock.json',{'files':{n:cfg.sha(HERE/n) for n in part},'original_code':{str(x.relative_to(EXP)):cfg.sha(x) for x in [src.DEVELOPMENT/'materials.py',src.DEVELOPMENT/'select_cases.py',src.DEVELOPMENT/'expanded.py',cfg.S18/'source.py',cfg.ORO/'trace_manifest.json']}}),totals,flush=True)
if __name__=='__main__':main()
