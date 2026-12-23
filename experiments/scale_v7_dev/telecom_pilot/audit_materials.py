"""Offline recomputation of selected IDs and role/receipt/packet integrity without reader or method outputs."""
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import re
from build import ENDPOINTS, canonical, PHONE, EMAIL, IDPAT, SEC
from freeze import HERE, EXP, SCOPE, INV, read, dump, sha, uid, h, parse, coarse, main as freeze_queue

def verify():
    freeze_queue()
    origin=read(HERE/'materials.lock.json')
    for f,d in origin['files'].items():assert sha(HERE/f)==d
    for f,d in origin['sources'].items():assert sha(EXP.parent/f)==d
    queue=read(HERE/'queue.lock.json')
    old=set(queue['exposed_earlier_scope']); reserve=set(queue['held_out_metadata_only']); dev={r['source_task']for r in queue['development']}
    assert len(old|reserve|dev)==114 and len((old|dev)&reserve)==0
    def parts(t):return set(parse(t)['components'])
    old_near=[];old_coarse=[];maxj=Fraction(0)
    for x in reserve:
        for y in old:
            a,b=parts(x),parts(y);j=Fraction(len(a&b),len(a|b));maxj=max(maxj,j)
            if j>=Fraction(3,4):old_near.append((x,y))
            if set(map(coarse,a))==set(map(coarse,b)):old_coarse.append((x,y))
    counts=Counter();bysplit={k:Counter()for k in ('support','query')};sizes=Counter();fps=set();native=set();policysets=set(); endpoints=set();summary_refs=[]
    grid=read(HERE/'source_roles.json')['rows'];source={(r['task_alias'],r['role'],r['ordinal']):r for r in grid}
    qfiles=set();gfiles=set();rolemodels={}
    for task in read(HERE/'role_index.json')['tasks']:
        gfile=task['generation'];k=task['task_alias'];assert task['source_task']in dev and k==uid('t',task['source_task'])
        g=read(HERE/gfile['path']);assert set(g)=={'task_id','objective','policy','endpoints','support_pool'} and g['task_id']==k
        assert g['endpoints']==ENDPOINTS and [s['trajectory_id'] for s in g['support_pool']]==['S01','S02','S03','S04']
        first=next(e for e in g['support_pool'][0]['events']if e['role']=='user' and e.get('text')and not e.get('calls'));assert g['objective']==first['text']
        gfiles.add(gfile['path']);traces=[('support',i,tr)for i,tr in enumerate(g['support_pool'],1)]
        for f in task['reference']:
            row=read(HERE/f['path']);assert set(row)=={'query','policy','endpoints'} and row['query']['trajectory_id']=='current'
            assert row['endpoints']==g['endpoints'] and row['policy']==g['policy']
            assert f['path'] not in qfiles;qfiles.add(f['path']);traces.append(('query',f['ordinal'],row['query']))
        policysets.add(h(canonical(g['policy'])));endpoints.add(h(canonical(g['endpoints'])))
        taskroles={'support':set(),'query':set()}
        for role,i,tr in traces:
            receipt=source[k,role,i];recfile=INV/'receipts'/(receipt['source_run_id']+'.json');rec=read(recfile)
            assert rec['task_id']==task['source_task'] and rec['role'].lower()==role
            assert receipt['trial']==rec['trial'] and receipt['submission']==rec['submission']
            assert receipt['source_url']==rec['source'] and receipt['native_bytes']==rec['native_bytes']
            assert h(canonical(tr))==receipt['projected_trace_sha256'] and h(canonical(tr['events']))==receipt['scope_filtered_trace_sha256']
            assert receipt['visible_source_sha256']==rec['visible_sequence_sha256'] and receipt['source_record_sha256']==rec['native_sha256']
            assert receipt['visible_source_sha256'] not in fps and receipt['source_record_sha256'] not in native
            fps.add(receipt['visible_source_sha256']);native.add(receipt['source_record_sha256']);taskroles[role].add((receipt['submission'],receipt['trial']))
            ev=tr['events'];positions=[e['source_position']for e in ev]
            assert len(positions)==len(set(positions))and sorted(positions)==positions
            assert len(ev)==sum(rec['visible_message_counts'].values()) and [e['id']for e in ev]==[f'e{x:03}'for x in range(1,len(ev)+1)]
            calls={};returns={};c=Counter()
            for e in ev:
                ekeys=set(e)
                assert ekeys<={'id','role','actor','source_position','calls','tool','arguments','text','requestor','matched_call','matched_call_event','result','error'}
                if e['role']=='tool':
                    assert e['matched_call'] in calls and e['matched_call'] not in returns
                    actor,op,ev_id=calls[e['matched_call']];assert (actor,op,ev_id)==(e['requestor'],e['tool'],e['matched_call_event']) and e['actor']==actor
                    returns[e['matched_call']]=e['id'];c['error_returns']+=bool(e['error']);c[actor+'_receipts']+=1
                else:
                    if e.get('text'):c[e['role']+('_mixed_text' if e.get('calls') else '_ordinary_text')]+=1
                    for call in e.get('calls',[]):
                        assert call['actor']==e['role']==e['actor'] and call['id']not in calls
                        calls[call['id']]=(call['actor'],call['tool'],e['id']);c[e['role']+'_calls']+=1
                for text in [e.get('text',''),e.get('result',''),canonical(e.get('calls',[])).decode()]:
                    assert not any(rx.search(text) for rx in (PHONE,EMAIL,IDPAT,SEC))
            assert set(calls)==set(returns) and len(calls)==rec['tool_call_count']
            c['events']=len(ev);c['records']=1
            bysplit[role].update(c);counts.update(c);sizes[role]+=receipt['native_bytes']
        assert not taskroles['support']&taskroles['query'] and {n for _,n in taskroles['support']}=={0,1} and {n for _,n in taskroles['query']}=={2}
        assert {x for x,_ in taskroles['support']}=={x for x,_ in taskroles['query']} and len(taskroles['support'])==4 and len(taskroles['query'])==2
        rolemodels[k]=True
    assert len(gfiles)==12 and len(qfiles)==24 and len(policysets)==len(endpoints)==1
    assert {str(f.relative_to(HERE))for f in (HERE/'generation').glob('*.json')}==gfiles
    assert {str(f.relative_to(HERE))for f in (HERE/'reference').glob('*.json')}==qfiles
    result={'packet_counts':{'tasks':12,'generation_files':12,'support_records':48,'candidate_count_per_task':4,'selection_k_per_task':2,'single_query_files':24,'trace_total':72},
            'task_sources':{'previous_scope_exposed':6,'new_development':12,'remaining_inventory_only':96,
                            'previous_six_vs_remaining_96':{'pairs':576,'maximum_jaccard':str(maxj),'pairs_ge_0.75':len(old_near),'reserve_ids_with_previous_near_neighbor':len({a for a,b in old_near}),
                             'equal_coarsened_full_component_set_pairs':len(old_coarse),'reserve_ids_with_old_exact_coarse':len({a for a,b in old_coarse})},
                            'development_vs_other_partitions':queue['cross_partition']},
            'counts':dict(counts),'counts_by_role':{k:dict(v)for k,v in bysplit.items()},'unique_record_bytes_by_role':dict(sizes),
            'successful_unique_record_bytes':sum(sizes.values()),'http_attempts_recorded_to_success':sum(r['fetch_attempts']for r in grid),
            'unique_raw_sha256':len(native),'unique_visible_sha256':len(fps),'policy_canonical_sha256':next(iter(policysets)),'endpoints_canonical_sha256':next(iter(endpoints)),
            'same_endpoints_all_generation_and_query':True,'extraction_model_calls':0,
            'limits':'Public trajectories only. No hidden objectives, rewards, raw model reasoning or current trials. Identifiers pseudonymized deterministically; pattern checks cannot prove all possible narrative identifiers removed. Source SHA checks and object IDs/metadata identify the original simulator instance; fault families, simulator and source models can be shared. These are development materials.'}
    dump(HERE/'audit.json',result)
    print('PASS offline: 12 tasks, 48 candidate Support, 24 independent Query, same policy/endpoints, all visible events and source call receipts.',dict(counts),result['task_sources']['previous_six_vs_remaining_96'])
if __name__=='__main__':verify()
