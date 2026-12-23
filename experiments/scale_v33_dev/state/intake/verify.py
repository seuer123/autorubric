"""Offline status-only independent check of both exporters and source links. No grader fields."""
from collections import Counter
from pathlib import Path
from receipts import HERE,STATE,EXP,V19,V17,READ,source,historical,read,sha,store
from materials import REG,approved

def verify():
    roster=approved();old=read(HERE/'materials.lock.json')
    for n,h in old['files'].items():assert sha(HERE/n)==h,n
    for n,h in old['pinned_code'].items():assert sha(EXP/n)==h,n
    shards=read(STATE/'roster.json')['reference_shards'];bounds={}
    for name,tasks in shards.items():
        p=STATE/f'query_{name}/release.lock.json';md=read(p)
        assert md['registration_sha256']==REG and md['tasks']==tasks and md['episode_count']==6
        for n,h in md['files'].items():assert sha(p.parent/n)==h,n
        bounds.update({t:p.parent for t in tasks})
    roles=read(HERE/'role_evidence.json')['tasks'];views=read(HERE/'supports.json');events=read(HERE/'event_hashes.json')
    assert set(roles)==set(bounds)==set(views)==set(events)=={r['task'] for r in roster}
    role_counts=Counter();check_raw=set();checked_anchors=0; ids={}
    for row in roster:
        t=row['task'];meta=roles[t];assert len(meta['anchor_by_role'])==10
        assert {k for k in views[t]}=={z['id'] for z in row['roles']['support']}
        for part in ('support','query'):
            for z in row['roles'][part]:
                slot=z['id'];init=meta['anchor_by_role'][slot]
                tr,nraw,_=historical.clean_turns(t,z)
                assert source.sig(tr)==z['visible_sha256']
                independently=historical.projected(tr,slot)
                if part=='support':assert independently==views[t][slot]
                else:
                    # Observe only equality with the root-published role packet and policy. No textual output stored.
                    export=read(bounds[t]/f'{t}__{slot}.json')
                    assert export['view']==independently and export['query']==slot and export['task']==t
                    assert export['source_binding']=={k:z[k] for k in ('submission','trial','member','raw_sha256','visible_sha256')}
                assert list(events[t][slot].keys())==[e[0] for e in independently['events']]
                assert all(source.sig(e)==events[t][slot][e[0]]['projected_event_sha256'] for e in independently['events'])
                assert all(a['operation']=='get_booking' and a['object_value_sha256'] is not None for a in init['anchor_events'])
                assert init['object_named_before_first_write'] and init['object_named_anywhere_by_user'];checked_anchors+=1
                check_raw.add(z['raw_sha256']);role_counts[part]+=1
        assert meta['distinct_opening_texts']==1; ids[t]=meta['common_prewriteread_sha256']
    assert len(check_raw)==60 and len(ids)==6 and role_counts=={'support':48,'query':12}
    return {'native_role_reconstruction':dict(role_counts),'query_packet_matches_external_exporter':12,'independently_reconstructed_supports':48,'released_tasks':6,'exact_starting_shopper_speech_each_task':6,'explicit_booking_value_in_shopper_speech_before_first_write':checked_anchors,'publication_fixture_metadata':6,'protected_tasks_decoded':0,'root_shard_lock_sha256':{k:sha(STATE/f'query_{k}/release.lock.json') for k in shards},'materials_lock_sha256':sha(HERE/'materials.lock.json')}
if __name__=='__main__':print(store('verification.json',verify()))
