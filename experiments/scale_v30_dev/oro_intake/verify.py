"""Verify both role partitions and independent reconstruction of every admitted native record."""
import json
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from query_materials import HERE, EXP, cfg, src, h, verify_reg, check_native
from support_materials import native_bulk

def check_files(root, files):
    for name, digest in files.items():
        assert cfg.sha(root/name)==digest,name

def verify():
    verify_reg()
    delivery=HERE/'delivery.lock.json'
    if delivery.exists():check_files(HERE,cfg.load(delivery)['files'])
    status=cfg.load(HERE/'admission.json'); plan=cfg.load(HERE/'protocol.json')
    roster=cfg.load(HERE/'roster.json'); tracks=cfg.load(HERE/'support_sources.json')['tasks']
    selection=cfg.load(HERE/'selection.json')['tasks']; views=cfg.load(HERE/'supports.json')
    index=cfg.load(HERE/'query_index.json')
    binding=cfg.load(HERE/'support.lock.json')
    check_files(HERE,binding['files']);check_files(EXP,binding['original_code'])
    ordered=roster['source_order']
    assert len(ordered)==len(set(ordered))==8
    assert len(roster['remaining_structure_only'])==19
    assert set(roster['remaining_structure_only']).isdisjoint(ordered)
    assert sorted(ordered+roster['remaining_structure_only'],key=cfg.hid)[:8]==ordered
    for shard, tasks in roster['reference_shards'].items():
        lock=cfg.load(HERE/f'reference_parts/{shard}.lock.json')
        check_files(HERE,lock['files']);assert lock['ready_tasks']==tasks and len(tasks)==4
        assert {n for n in lock['files'] if n.startswith('query_native/')}=={f'query_native/{t}.json' for t in tasks}
    assert set(ordered)==set(index)==set(views)==set(tracks)==set(selection)
    q_episodes={r['held_out_query']['episode'] for r in roster['tasks']};assert len(q_episodes)==8
    source=src.assets()['trajectories'];s_count=0;pair_count=0;comparisons=0
    with src.duckdb.connect() as db:
        for reg in roster['tasks']:
            t=reg['task'];q=reg['held_out_query'];j=index[t]
            qf=cfg.load(HERE/j['native_path']);old=cfg.load(HERE/j['path'])
            assert qf['source']['row_identity']==q and qf['query']==j['query']==q['episode']
            ev,ops=src.native(db,source,t,q);projection,omissions=src.projection(ev,ops,'current')
            assert h(ev)==qf['visible_sha256']==j['visible_sha256']==h(qf['events'])
            assert old==projection and omissions==j['omissions'] and h(projection)==j['digest_projected_view']
            assert j['native_events']==j['projected_events']==[x[0] for x in qf['events']]
            assert qf['endpoints']==plan['endpoints'] and qf['policy']==plan['policy']
            first=check_native(ev)['initial_request_sha256'];comparisons+=sum(role=='assistant' and isinstance(body,dict) and body.get('tool')=='compare' for eid,role,body in ev)
            entries=tracks[t]['tracks']; assert entries.keys()==views[t].keys() and len(entries)>=3
            subjects=[x['identity'] for x in entries.values()]
            natives=native_bulk(db,source,t,subjects)
            assert q_episodes.isdisjoint(natives) and len(natives)==len(entries)
            fingerprints={h(ev)}
            for slot,info in entries.items():
                ident=info['identity']; a,v,r,raw=natives[ident['episode']]
                assert (a,v,r)==tuple(ident[k] for k in ('agent','agent_version','run_id'))
                assert q['agent']!=a and set(q['models_observed']).isdisjoint(ident['models_observed'])
                se,so=src.collect(raw);view,ignored=src.projection(se,so,'historical_1')
                assert check_native(se)['initial_request_sha256']==first
                assert h(se)==info['visible_sha256'] and h(se) not in fingerprints
                fingerprints.add(h(se))
                assert h(view['events'])==info['projected_events_sha256']==h(views[t][slot]['events'])
                assert ignored==info['omissions'] and len(src.wire(view))<=plan['limits']['projected_track_bytes']
            elig={(a,b) for (a,u),(b,v) in combinations(sorted(entries.items()),2) if u['identity']['agent']!=v['identity']['agent'] and set(u['identity']['models_observed']).isdisjoint(v['identity']['models_observed'])}
            assert len(elig)==status['tasks'][t]['eligible_pairs']
            for arm in ('random','evidence','coverage'):assert tuple(sorted(selection[t][arm])) in elig
            s_count+=len(entries);pair_count+=len(elig)
    return dict(registered=len(ordered),native_queries=len(q_episodes),native_supports=s_count,eligible_pairs=pair_count,unchanged_source_views=True,query_native_compare_calls=comparisons,untouched_structure_only=len(roster['remaining_structure_only']))

if __name__=='__main__':print(json.dumps(verify(),sort_keys=True))
