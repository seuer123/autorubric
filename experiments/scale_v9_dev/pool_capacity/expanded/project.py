"""Decode only the 35 registered Support trajectories; reconstruct original privacy projection."""
import argparse
from collections import defaultdict
from pathlib import Path
import sys
from register import CAP, COHORT, EXP, HOME_DIR, REPO, digest, read, register, write_or_verify
from inventory import CACHE, MARK

sys.path.insert(0,str(COHORT))
from prepare import FIELDS, clean_packet, field, spans, v1
import json

def project(cache, create):
    plan=register(False)
    roles=read(COHORT/'source_rows.json')
    indexed={r['visible_fingerprint'] for r in roles}
    clean_seen=set()
    eligible=defaultdict(dict)
    for task in plan['tasks']:
        for r in task['admitted']:
            eligible[r['file']][r['index']]=r
    cache_hash=read(CAP/'inventory.json')['verified_cached_sources']
    added=defaultdict(list)
    newly_decoded=[]
    for name, wanted in sorted(eligible.items()):
        blob=(cache/name).read_bytes()
        assert digest(blob)==cache_hash[name]['file_sha256']
        markers=list(MARK.finditer(blob))
        for i, r in sorted(wanted.items()):
            start=markers[i].start()+2
            stop=markers[i+1].start() if i+1<len(markers) else len(blob)
            body=blob[start:blob.rindex(b'\n  }',start,stop)+4]
            assert r['native_sha256']==digest(body) and r['terminal_eligible']
            assert r['task']==f"tau-{name[:-5].rsplit('-',1)[1]}-{int(markers[i][1])}"
            marks=spans(body,FIELDS,body.rindex(b'\n  }'))
            assert int(field(body,marks['trial']))==r['trial']
            messages=json.loads(field(body,marks['traj']))
            ok,reason=v1.completion_status({'traj':messages})
            assert ok and reason==r['terminal_reason']
            events=v1.without_origin_fields(messages)
            fp=v1.sha([{k:v for k,v in e.items() if k!='id'} for e in events])
            assert r['visible_sha256']==fp and fp not in indexed
            indexed.add(fp)
            tid='S-'+v1.rank(r['task'],r['model'],r['trial'])[:9]
            packet={'trajectory_id':tid,'events':events}
            red=v1.Redactor(r['task'])
            red.collect(packet)
            red.compile()
            safe=clean_packet(red.render(packet))
            event_fp=digest(v1.canonical(safe['events']))
            assert event_fp not in clean_seen
            clean_seen.add(event_fp)
            # Re-use canonical events suffix with each frozen alias. This rejects exact safe
            # copies including copies of a held Query, without reading Query events.
            for existing in roles:
                fp_test=digest(v1.canonical({'trajectory_id':existing['trajectory_id'],'events':safe['events']}))
                assert fp_test!=existing['published_safe_projection_sha256'], 'duplicate already published visible event stream'
            assert all(not(e.get('tool')=='think' and 'text' in e) for e in safe['events'])
            normalized_policy=v1.policy_lines(messages[0]['content'].strip())
            added[r['task']].append((safe,normalized_policy))
            newly_decoded.append({'task_id':r['task'],'trajectory_id':tid,'source_file':name,'source_index':i,
                                  'source_native_sha256':r['native_sha256'],'source_scenario_sha256':r['scenario_sha256'],
                                  'visible_fingerprint':fp,'source_model':r['model'],'trial':r['trial'],
                                  'safe_projection_sha256':digest(v1.canonical(safe)),'safe_events_sha256':event_fp,
                                  'safe_event_count':len(safe['events'])})
    paths=[]
    for spec in plan['tasks']:
        task=spec['task_id']
        old=read(COHORT/f'generation/{task}.json')
        assert 'queries' not in old and len(old['support_pool'])==8
        original=[r for r in roles if r['role']=='support' and r['task_id']==task]
        identities={r['trajectory_id']:r['published_safe_projection_sha256'] for r in original}
        for entry in old['support_pool']:
            assert digest(v1.canonical(entry))==identities[entry['trajectory_id']]
        assert all(p==old['policy'] for _,p in added[task])
        ext=old['support_pool']+[new for new,_ in added[task]]
        assert len({r['trajectory_id'] for r in ext})==len(ext) in (9,10)
        packet=dict(old,support_pool=ext)
        path=HOME_DIR/'generation'/f'{task}.json'
        if create:path.parent.mkdir(exist_ok=True)
        write_or_verify(path,packet,create)
        paths.append(path)
    assert len(newly_decoded)==len(clean_seen)==35
    provenance=HOME_DIR/'support_provenance.json'
    write_or_verify(provenance,{'new_supports':newly_decoded,'incoming_native_records_decoded':35,'query_payloads_decoded':0,
                     'other_task_payloads_decoded':0,'safe_same_event_stream_comparisons_with_old_roles':35*len(roles),
                     'safe_projected_exact_copies_found':0,'old_support_safe_hashes_checked':144,
                     'policy_equivalence_with_each_original_generation_packet':True},create)
    paths.extend([provenance,HOME_DIR/'project.py',HOME_DIR/'design.lock.json'])
    write_or_verify(HOME_DIR/'materials.lock.json',{'stage':'additional Support projected and old Support checked before any selector comparison',
                    'files':{str(p.relative_to(HOME_DIR)):digest(p.read_bytes()) for p in paths}},create)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--cache',type=Path,default=CACHE)
    parser.add_argument('--create',action='store_true')
    args=parser.parse_args()
    project(args.cache,args.create)
    print('Reconstructed all 18 packets and 35 added Support projections.',digest((HOME_DIR/'materials.lock.json').read_bytes()))
