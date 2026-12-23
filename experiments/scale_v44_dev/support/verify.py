"""Replay the completed Support manifest, byte budget and one-to-one source citation addresses offline."""
from pathlib import Path
import argparse,json
from sources import BASE,HERE,prior_support,sha,compact,pretty,store

def verify():
    manifest_path=HERE/'manifest.json';manifest=json.loads(manifest_path.read_bytes()); rows=manifest['rows'];assert len(rows)==24 and len({(r['task'],r['slot']) for r in rows})==24
    assert sha((BASE/'registration.lock.json').read_bytes())==manifest['registration_sha256']
    assert sha((BASE/'archive_view.py').read_bytes())==manifest['projection_sha256']
    old=prior_support();group={};bound_files=[]
    for r in rows:
        t=r['task'];slot=r['slot'];role=r['source_role'];assert role!='Q1' and role in old[t]
        assert r['source_git_blob']==old[t][role]['blob'] and r['source_compressed_bytes']==old[t][role]['size']
        expected_base='support/';assert r['packet'].startswith(expected_base) and r['evidence'].startswith(expected_base)
        p=BASE/r['packet'];ev=BASE/r['evidence'];assert p.resolve().is_relative_to(HERE) and ev.resolve().is_relative_to(HERE)
        body=p.read_bytes();proof_raw=ev.read_bytes();view=json.loads(body);proof=json.loads(proof_raw)
        assert sha(body)==r['packet_sha256'] and len(compact(view))==r['compact_bytes']<=56000
        assert sha(proof_raw)==r['evidence_sha256'] and proof['source_git_blob']==r['source_git_blob']
        assert len(proof['visible_citations'])==r['event_count']==len(view['view']['events'])
        assert len(body)==len(compact(view)) and body==compact(view) and view['task']==t and view['slot']==slot
        assert r['normalized_prompt_sha256']==view['normalized_prompt_sha256'] and sha(view['objective'].encode())==r['objective_sha256']
        for event in view['view']['events']:
            alias,actor,payload=event;bound=proof['visible_citations'][alias]
            assert sha(compact(event))==bound['projected_event_canonical_sha256'] and 'e'+str(bound['id']).zfill(3)==alias
            assert payload['kind']==bound['native_kind']
            if payload.get('for') is not None:assert 'e'+str(bound['native_cause_id']).zfill(3)==payload['for']
        assert len({n['id'] for n in proof['visible_citations'].values()})==r['event_count']
        assert proof['native_event_count']==len(proof['native_ids_not_present_in_model_view'])+r['event_count']
        group.setdefault(t,[]).append(role);bound_files.extend([p,ev])
    assert len(group)==8 and all(len(rs)==len(set(rs))==3 for rs in group.values())
    sources_total=sum(r['source_compressed_bytes'] for r in rows);packed=[r['compact_bytes'] for r in rows]
    return manifest,bound_files,{'cases':len(group),'roles':len(rows),'min_compact_bytes':min(packed),'max_compact_bytes':max(packed),'total_compact_bytes':sum(packed),'source_compressed_bytes':sources_total,'event_citations':sum(r['event_count'] for r in rows),'model_calls':0,'query_or_evaluator_bodies':0}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--seal',action='store_true');args=parser.parse_args();m,paths,stats=verify()
    common=[HERE/f for f in ('sources.py','evidence.py','driver.py','verify.py','README.md','manifest.json')];lock={'registration_sha256':m['registration_sha256'],'projection_sha256':m['projection_sha256'],'files':{str(p.relative_to(HERE)):sha(p.read_bytes()) for p in [*common,*paths]},'counts':stats}
    if args.seal:store(HERE/'delivery.lock.json',pretty(lock))
    assert json.loads((HERE/'delivery.lock.json').read_bytes())==lock
    print(json.dumps(stats))
