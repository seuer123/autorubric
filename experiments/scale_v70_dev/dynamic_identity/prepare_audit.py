"""Register a small reference calibration and a separate unopened reserve."""

from collections import defaultdict
from hashlib import sha256

from join import HERE, LOCK, REVISION, digest, read, seal, verify_design


SAMPLE = 12


def stable_hash(*parts):
    return sha256((':'.join(parts)).encode('ascii')).hexdigest()


def source_keys(row):
    values = [('source_trace',row['spec_source_trace_sha256'])]
    for r in row['roles'].values():
        values.append(('user',r['first_user_sha256']))
    return {(category,value) for category,value in values if value}


def prepare():
    verify_design()
    roster = HERE/'role_addresses.json'
    census = read(HERE/'identity_census.json')
    payload = read(roster)
    assert payload['design_sha256']==digest(LOCK)==census['design_sha256']
    assert payload['candidate_index_sha256']==census['candidate_index_sha256']
    rows = payload['rows']
    assert census['summary']['scope_allowed_four_role_tasks']==len(rows)
    buckets = defaultdict(list)
    for row in rows:
        signature = tuple(row['declared_services'])
        buckets[signature].append(row)
    sigs = sorted(buckets,key=lambda s:stable_hash(REVISION,'scope-calibration',*s))
    for signature in sigs:
        buckets[signature].sort(key=lambda r:stable_hash(REVISION,'task-calibration',r['task_sha256']))
    queue = []
    for n in range(max(map(len,buckets.values()),default=0)):
        queue.extend(buckets[s][n] for s in sigs if n<len(buckets[s]))
    selected = []
    touched = set()
    siblings = set()
    for row in queue:
        keys = source_keys(row)
        if keys & touched:
            siblings.add(row['task_sha256'])
            touched |= keys
        elif len(selected) < SAMPLE:
            selected.append(row)
            touched |= keys
    # Keep exact source/prompt siblings out of the reserve, including transitive ones.
    while True:
        added = [r for r in rows if r not in selected and r['task_sha256'] not in siblings and source_keys(r) & touched]
        if not added:
            break
        for row in added:
            siblings.add(row['task_sha256']); touched |= source_keys(row)
    calibration_ids = {r['task_sha256'] for r in selected}
    reserve = [r for r in rows if r['task_sha256'] not in calibration_ids | siblings]
    assert len(selected)+len(reserve)+len(siblings)==len(rows)
    assert all(not source_keys(r)&touched for r in reserve)
    common = {'revision':REVISION,'identity_addresses_sha256':digest(roster),
              'identity_census_sha256':digest(HERE/'identity_census.json')}
    for name, subset in [('calibration',selected),('unopened_reserve',reserve)]:
        for lane_name in ('support','query'):
            slots = ('S1','S2','S3') if lane_name=='support' else ('Q1',)
            prefix = 'dm_cal' if name=='calibration' else 'dm_res'
            seal(HERE/name/f'{lane_name}.json', {**common,'packet_bodies_opened':0,'rows':[
                {**{k:v for k,v in row.items() if k!='roles'},'alias':f'{prefix}{i:03d}',
                 'roles':{slot:row['roles'][slot] for slot in slots}}
                for i,row in enumerate(subset,1)]})
    totals = {'available':len(rows),'calibration_tasks':len(selected),'reserve_tasks':len(reserve),
              'calibration_distinct_declared_service_signatures':len({tuple(r['declared_services']) for r in selected}),
              'quarantined_exact_source_or_prompt_siblings':len(siblings),'packet_bodies_opened':0}
    parts = [HERE/name/f'{lane}.json' for name in ('calibration','unopened_reserve') for lane in ('support','query')]
    seal(HERE/'audit_roster.lock.json', {**common,'method':'Hash-ordered round robin across declared-service signatures. '
         'Choose at most twelve for reference calibration; keep exact source-trace or initial-request siblings out of reserve. '
         'No final-answer presence, candidate outcome or benchmark label influenced assignment.',
         'code_sha256':digest(HERE/'prepare_audit.py'),'files':{str(p.relative_to(HERE)):digest(p) for p in parts},
         'summary':totals,'quarantined_task_hashes':sorted(siblings)})
    print(totals,flush=True)


if __name__ == '__main__':
    prepare()
