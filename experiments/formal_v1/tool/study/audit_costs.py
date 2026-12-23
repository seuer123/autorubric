"""Status-only source and inference accounting; post-freeze reports do not edit trial inputs."""
import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time

BASE=Path(__file__).resolve().parent
MAT=BASE.parent/'materials'
EXP=BASE.parents[2]
sys.path.insert(0,str(EXP/'scale_v1'))
from study_io import load,save,sha


def source_profile():
    destination=BASE/'source_processing.json'
    if destination.exists():
        return
    source=MAT/'prepare.py'
    spec=importlib.util.spec_from_file_location('formal_material_profile',source)
    projector=importlib.util.module_from_spec(spec);spec.loader.exec_module(projector)
    names=load(MAT/'status.json')['source_archives']
    cache=projector.previous.DEFAULT
    archived={cache/name for name in names}
    counter=Counter()
    original=Path.read_bytes
    def measured(path):
        data=original(path)
        if path in archived:
            counter['archive_read_operations']+=1
            counter['archive_bytes_read_with_repeat_scans']+=len(data)
        return data
    with tempfile.TemporaryDirectory() as temporary:
        begin=time.process_time_ns();elapsed=time.perf_counter_ns()
        try:
            Path.read_bytes=measured
            projector.bundle(Path(temporary),cache)
        finally:
            Path.read_bytes=original
        cpu=time.process_time_ns()-begin;wall=time.perf_counter_ns()-elapsed
        assert (Path(temporary)/'materials.lock.json').read_bytes()==(MAT/'materials.lock.json').read_bytes()
    save(destination,dict(measurement='One post-registration, cache-local reconstruction replay of the exact same projector and materials. Elapsed time is a profiling replicate, not the original ingestion time. The two actual native scans include a comparison with old development scenarios.',
        replay_cpu_ns=cpu,replay_wall_ns=wall,distinct_archives=len(archived),distinct_cached_source_bytes=sum(x['bytes'] for x in names.values()),
        model_calls=0,network_downloads=0,material_lock_sha256=sha(MAT/'materials.lock.json'),projector_sha256=sha(source),**counter))
    print('Verified same materials by timed cache-only reconstruction.',flush=True)


def audit():
    root=EXP.parent
    for name in ('design','generation','evaluation_inputs','predictions'):
        locked=load(BASE/(name+'.lock.json'))
        assert all(sha(root/p)==h for p,h in locked['files'].items())
    results=load(BASE/'predictions.json')['rows'];gens=load(BASE/'gen_index.json');scores=load(BASE/'score_index.json')
    roles=load(MAT/'role_index.json')['tasks'];sel=load(BASE/'selection.json')
    arms=load(BASE/'protocol.json')['arms']
    expected={(r['task_alias'],q['blind_query_alias'],ep,a) for r in roles for q in r['reference'] for ep in ('C','R') for a in arms}
    assert len(expected)==len(results)==752 and {(r['task'],r['query'],r['endpoint'],r['arm']) for r in results}==expected
    # Full source receipt logs may contain outputs; only phase, packet identity, budget and evidence validity are inspected.
    old_cost=load(BASE/'costs.json')
    rec={}
    grids={'gen':[(a,h) for group in gens.values() for a,h in group.items()], 'score':[(r['arm'],r['score_id']) for r in scores]}
    for ph, positions in grids.items():
        report={}
        for arm in [*arms,'physical_union']:
            hashes=[h for a,h in positions if arm=='physical_union' or a==arm]
            if arm=='physical_union':hashes=sorted({h for h in hashes if h})
            c=Counter();u=Counter()
            for h in hashes:
                if not h:
                    c['missing_input']+=1;continue
                c['inputs']+=1
                pf=load(BASE/'preflight'/ph/(h+'.json'))
                c['oversize']+=pf['status']=='oversize'
                c['logical_or_distinct_prompt_bytes']+=pf['prompt_utf8_bytes']
                for entry in sorted((BASE/'attempts'/ph/h).glob('*.json')):
                    row=load(entry);c['attempts']+=1;c['physical_or_amortized_prompt_bytes']+=pf['prompt_utf8_bytes']
                    c['failed_attempts']+=row['status']!='ok';c['without_token_usage']+=not row.get('usage')
                    c['with_tool_events']+=bool(row.get('tool_events'));u.update(row.get('usage',{}))
                if arm=='physical_union':
                    out=BASE/(ph+'_outputs')/(h+'.json')
                    if out.exists():
                        raw=load(out)
                        assert raw['packet_sha256']==h and not raw.get('tool_events')
                        if ph=='gen':assert all(len(r['rule'].split())<=120 for r in raw['output']['criteria'])
            o=old_cost[ph][arm]
            assert c['attempts']==o['counts'].get('attempts',0) and c['failed_attempts']==o['counts'].get('failed_attempts',0)
            assert dict(u)==o['observed_usage_sum'] and c['physical_or_amortized_prompt_bytes']==o['model_prompt_utf8_bytes_all_attempts']
            report[arm]=dict(counts=dict(c),usage=dict(u))
        rec[ph]=report
    epindex={(r['task'],r['query'],r['arm']):set(r['event_lookup'].values()) for r in scores}
    assert all(set(r['source_event_ids'])<=epindex[r['task'],r['query'],r['arm']] for r in results)
    profile=load(BASE/'source_processing.json')
    budget={a:dict(shared_source_bytes=profile['distinct_cached_source_bytes'],
             common_projection_replay_cpu_ns=profile['replay_cpu_ns'],
             shared_input_pool_serialized_bytes=sum(x['pool_bytes'] for x in sel.values()),
             generic_selector_and_coverage_cpu_ns=sum(x['time']['generic_selectors_cpu_ns'] for x in sel.values()),
             additional_route_selector_cpu_ns=sum(x['time']['route_selector_incremental_cpu_ns'] for x in sel.values()) if a.startswith('route_') else 0,
             generation_source_artifact_bytes=sum(r['generation']['bytes'] for r in roles),
             scoring_source_artifact_bytes=sum(q['bytes'] for r in roles for q in r['reference'])) for a in arms}
    digest={k:sha(BASE/k) for k in ('predictions.lock.json','costs.json','source_processing.json','audit_costs.py')}
    report=dict(planned_endpoint_rows=752,completed_endpoint_rows=sum(r['state'] is not None for r in results),
                observed_missing_reasons=dict(Counter(r['missing_reason'] for r in results if r['state'] is None)),
                fixed_budget_by_arm=budget,phase_costs=rec,source_profile=profile,inputs=digest,
                currency='Token accounting from the provider; the API login receipts contain no paid-currency amount. Cached inputs and reasoning outputs are subfields, not independent additions. Physical union counts exact packet identities; per-arm costs allocate shared jobs to each logical arm.')
    save(BASE/'execution_audit.json',report)
    print('Final grid, hashes, event IDs and cost accounts verified.',flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('stage',choices=['source','all'])
    opt=a.parse_args();source_profile()
    if opt.stage=='all':audit()
