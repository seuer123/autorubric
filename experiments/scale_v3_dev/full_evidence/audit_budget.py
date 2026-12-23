"""Audit full projection completeness and cost without loading reference judgments."""
from collections import Counter
from statistics import median
from full_score import RUN,OLD,REPO,ARMS,TASKS,BANK,bank,inputs,load,save,key,packed,shared,sha,wire

def record_cost(jobs):
    receipts=[v for job in jobs for v in job]
    u=Counter()
    for r in receipts:u.update({k:v for k,v in r.get('usage',{}).items() if isinstance(v,int)})
    return {'attempts':len(receipts),'reported_usage_attempts':sum(bool(r.get('usage')) for r in receipts),
            'failed_attempts':sum(r['status']!='ok' for r in receipts),'usage':dict(u),
            'uncached_input_tokens':u['input_tokens']-u['cached_input_tokens']}

def main():
    shared.verify(OLD/'predictions.lock.json')
    shared.verify(RUN/'evaluation_inputs.lock.json');shared.verify(RUN/'predictions.lock.json')
    positions,jobs,units,old_sizes,new_sizes,_=inputs()
    pre=load(RUN/'preflight.json');assert positions==load(RUN/'score_index.json')
    for h,j in jobs.items():assert j==load(RUN/'score_inputs'/(h+'.json'))
    cap=load(RUN/'protocol.json')['budget']['new_hard_wire_utf8_bytes']
    oldset=set(pre['same_predecessor_inputs'])
    for h in oldset:assert sha(RUN/'score_outputs'/(h+'.json'))==sha(OLD/'score_outputs'/(h+'.json'))
    def attempts(base,h):return [load(f)for f in sorted((base/'attempts/score'/h).glob('*.json'))]
    before={h:attempts(OLD,h) for h in old_sizes}
    after={h:attempts(OLD if h in oldset else RUN,h) for h in new_sizes}
    fresh={h:attempts(RUN,h) for h in new_sizes}
    assert all(before.values()) and all(after.values()) and all(not fresh[h] for h in oldset)
    stats={}
    for k,v in [('old',old_sizes),('full',new_sizes)]:
        nums=list(v.values());stats[k]={'unique_count':len(nums),'total_bytes':sum(nums),'min':min(nums),'median':median(nums),'max':max(nums)}
    unit_info=[]
    for u,info in units.items():
        t,q=u.split('/')
        old=bank.approved('scoring',t)[1]
        source=next(z for z in old['queries'] if z['trajectory_id']==q)
        rows=[r for r in positions if r['task']==t and r['query']==q]
        reference_free=jobs[rows[0]['score_id']]['queries'][0]['events']
        # Reparse every emitted multi-field event, checking complete message and argument values.
        for e,a in zip(source['events'],reference_free):
            original={k:e[k] for k in ('text','tool','calls') if k in e}
            if 'calls' in original:
                assert all(set(c)<= {'tool','args'} for c in e['calls'])
            marker=bool(e.get('projection')) and '[omitted]' not in str(e.get('text','')).lower()
            if set(original)=={'text'} and not marker:
                assert a[2]==e['text']
            else:
                import json
                parsed=json.loads(a[2]);assert {k:parsed[k] for k in original}==original
        unit_info.append({'task':t,'query':q,'events':len(source['events']),
                          'restored_middle_event_count':len(info['changed_event_aliases']),
                          'full_query_bytes':info['full_query_bytes'],'old_query_bytes':info['short_query_bytes'],
                          'sanitized_source_projection_event_counts':info['source_omissions_by_kind'],
                          'unchanged_logical_positions':sum(r['score_id']==r['old_score_id'] for r in rows)})
    arms={}
    for a in ARMS:
        v=[r for r in positions if r['arm']==a]
        arms[a]={'logical_positions':len(v),'old_total_virtual_wire_bytes':sum(r['old_input_bytes'] for r in v),
                 'full_total_virtual_wire_bytes':sum(r['new_input_bytes'] for r in v),
                 'old_virtual':record_cost([before[r['old_score_id']] for r in v]),
                 'full_virtual_including_carried_receipts':record_cost([after[r['score_id']] for r in v]),
                 'incremental_virtual':record_cost([fresh[r['score_id']] for r in v])}
    rows=load(RUN/'predictions.json')['rows'];assert len(rows)==32
    assert all(len(load(RUN/'score_inputs'/(h+'.json'))['queries'])==1 for h in jobs)
    report={'predecessor_and_current_locks_verified':True,'direct_reference_files_read':0,
            'unchanged_logical_positions':sum(r['score_id']==r['old_score_id'] for r in positions),
            'recomputed_logical_positions':sum(r['score_id']!=r['old_score_id'] for r in positions),
            'strict_old_and_new_equivalent_unique_wire_bytes':stats,'uniform_new_hard_cap':cap,
            'old_full_physical':record_cost(before.values()),'new_physical_incremental':record_cost(fresh.values()),
            'new_equivalent_full_unique_grid_including_reused_receipts':record_cost(after.values()),
            'virtual_arm_costs':arms,'units':unit_info,'prediction_lock_sha256':sha(RUN/'predictions.lock.json')}
    save(RUN/'budget_audit.json',report)
    print({k:v for k,v in report.items() if k not in ('units','virtual_arm_costs')})
if __name__=='__main__':main()
