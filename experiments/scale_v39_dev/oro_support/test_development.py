"""Exercise the same role code on three previously exposed v30 Supports; never address a reserved episode."""
from prepare import *
from support import modules,native_rows,prepare_role,features_record

def main():
    current=roster(); forbidden={r['task'] for r in current['tasks']}
    retired=load(V30/'roster.json')['tasks'][0]
    assert retired['task'] not in forbidden
    prev=load(V30/'support_sources.json')['tasks'][retired['task']]
    prev_rows=prev['tracks']
    row={'task':retired['task'],'roles':dict(zip(SLOTS,[identity(v) for v in retired['support_pool']],strict=True)),
         'held_out_query_identity_only':identity(retired['held_out_query']),
         'source_metadata':{'role_source_row_sha256':'development-test','publisher_config_sha256':'development-test'}}
    check,src=modules()
    from materials import CACHE
    info,=[r for r in load(BASE/'trace_manifest.json')['files'] if r['table']=='trajectories']
    p=CACHE/info['path'];proto=load(V30/'protocol.json')
    assert hfile(p)==info['sha256']
    fx={};results={}
    with src.duckdb.connect() as db:
        for s in SLOTS:
            raw=native_rows(db,p,row,s)
            rec,f=prepare_role(row,s,raw,check,src,proto['policy'],hashobj(proto['policy']),info['sha256'])
            older=prev_rows[s];bind=rec['source_binding']
            assert older['identity']['episode']==rec['episode']
            assert older['visible_sha256']==bind['visible_native_events_sha256']
            assert older['projected_events_sha256']==hashobj(rec['view']['events'])
            assert all(x['receipt'] in {e[0] for e in rec['view']['events']} for x in bind['prewrite_read_receipts'])
            fx[s]=f;results[s]={'projected_event_hash_matches_old':True,'native_event_hash_matches_old':True,'initial_request_sha256':bind['initial_request_sha256'],'bytes':len(wire(rec['view']))}
    choice=src.choose(row['task'],fx,row['roles'])
    from select_cases import Evidence
    rebuilt={}
    for key,original in fx.items():
        f=json.loads(wire(features_record(original)))
        rebuilt[key]=Evidence(set(f['coverage']),set(f['factors']),{tuple(x['item']):x['observations'] for x in f['item_states']})
    assert choice==src.choose(row['task'],rebuilt,row['roles'])
    assert len(choice['pairs'])==3
    return {'prior_task':row['task'],'roles':results,'roundtrip_selection_equal':True,'eligible_pairs':len(choice['pairs']),
            'planned_task_bodies_read':0,'query_bodies_read':0,'model_calls':0}
if __name__=='__main__':
    r=main();save(HERE/'test_receipt.json',r);print(r['prior_task'],r['eligible_pairs'])
