"""Join only verified identity/shape metadata from the four role archives."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha1, sha256
from pathlib import Path
import json
import os
import stat

from candidate_index import CACHE, PIN, PIN_SHA256, REVISION, identifier, server_token


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ROLES = ('S1','S2','S3','Q1')
LOCK = HERE/'design.lock.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def seal(path, value):
    payload = json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True)+'\n'
    if path.exists():
        if path.read_text() != payload:
            raise ValueError(f'Frozen output differs: {path.name}')
    else:
        with path.open('x', encoding='utf-8') as out:
            out.write(payload)


def freeze():
    policy = read(HERE/'scope_policy.json')
    yes, no = set(policy['allowed_exact']), set(policy['excluded_exact'])
    assert yes and not yes & no
    assert all(v in yes | no for v in policy.get('aliases',{}).values())
    protocol = read(HERE/'protocol.json')
    assert protocol['data_revision'] == REVISION and tuple(protocol['roles']) == ROLES and digest(PIN) == PIN_SHA256
    files = [HERE/f for f in ('protocol.json','scope_policy.json','candidate_index.py','download.py','join.py')]+[PIN]
    seal(LOCK, {'scope':'Identity and structure metadata only', 'files':{str(p.relative_to(ROOT)):digest(p) for p in files}})
    print(digest(LOCK),flush=True)


def verify_design():
    for name,h in read(LOCK)['files'].items():
        path = (ROOT/name).resolve()
        assert path.is_relative_to(ROOT) and digest(path)==h, name


def read_spec_identity(pin):
    """Return identity, declared tool services and source-trace hash only."""
    item = pin['source_companions']['specs.jsonl']
    path = CACHE/item['path']
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    specs = defaultdict(list)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        assert stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077
        assert info.st_size == item['bytes'] and item['lfs_sha256'] is None
        h = sha1(f'blob {info.st_size}\0'.encode('ascii'))
        count = 0
        for raw in stream:
            h.update(raw); count += 1
            try:
                row = json.loads(raw)
                ident = identifier(row['task_id'])
                config = row['servers_used']; assert isinstance(config,list)
                declared = sorted({server_token(x) for x in config})
                seed = row.get('source_trace_id')
                specs[ident].append({'declared':declared,'source_trace_sha256':identifier(seed) if seed else None})
            except (ValueError,TypeError,KeyError,AssertionError):
                raise ValueError(f'Spec row {count}: unsupported identity structure') from None
        assert h.hexdigest()==item['git_oid']
    return specs, count


def classify(servers, policy, require):
    known = {policy.get('aliases',{}).get(s,s) for s in servers}
    if known & set(policy['excluded_exact']):
        return 'explicitly_excluded'
    if known - set(policy['allowed_exact']) or (require and not known):
        return 'unresolved_service'
    return 'allowed'


def agreement(values):
    known = {v for v in values if v is not None}
    if len(known)>1:
        return 'conflict'
    if known and all(v is not None for v in values):
        return 'same'
    return 'not_recorded_in_all_roles'


def choose(task, role, rows):
    def sort_key(r):
        identifier = ':'.join((REVISION,task,role,r['run_sha256']))
        return (sha256(identifier.encode('ascii')).hexdigest(), r['row_sha256'], r['ordinal'])
    return min(rows,key=sort_key)


def address(row):
    keys=('run_sha256','row_sha256','ordinal','offset','bytes','servers','role_counts','calls','receipts','bound_receipts',
          'first_user_sha256','seed_sha256','world_sha256','final_present')
    return {k:row[k] for k in keys}


def audit():
    verify_design()
    policy = read(HERE/'scope_policy.json')
    pin = read(PIN)
    raw = read(HERE/'candidate_index.json')
    assert raw['archive_pin_sha256'] == digest(PIN) and raw['revision'] == REVISION
    assert set(raw['rows']) == set(ROLES) == set(raw['archives'])
    specs, count = read_spec_identity(pin)
    grouped = {}
    archive_counts = {}
    for slot in ROLES:
        archive = raw['archives'][slot]
        assert archive['bytes']==pin['rows'][slot]['bytes'] and archive['sha256']==pin['rows'][slot]['lfs_sha256']
        rows = raw['rows'][slot]; assert len(rows)==archive['rows']
        tasks = defaultdict(list); running_offset=0
        for i,r in enumerate(rows,1):
            assert r['ordinal']==i and r['offset']==running_offset and r['bytes']>0
            running_offset += r['bytes']; tasks[r['task_sha256']].append(r)
        assert running_offset==archive['bytes']
        grouped[slot]=tasks
        archive_counts[slot]={'developer':archive['developer'],'model':archive['model'],'rows':len(rows),'unique_tasks':len(tasks),
                              'unique_run_ids':len({r['run_sha256'] for r in rows}),'task_ids_missing_from_specs':len(tasks.keys()-specs.keys()),
                              'final_present':sum(r['final_present'] for r in rows),
                              'rows_with_bound_receipts':sum(r['bound_receipts']>0 for r in rows)}
    union = set.union(*(set(m) for m in grouped.values()))
    overlap = set.intersection(*(set(m) for m in grouped.values()))
    support_overlap = set.intersection(*(set(grouped[r]) for r in ROLES[:-1]))
    raw_roles = Counter(str(sum(t in m for m in grouped.values())) for t in union)
    census = Counter()
    worlds, seeds, requests = Counter(), Counter(), Counter()
    selected = []
    four_way = []
    for task in sorted(overlap):
        lines = specs.get(task,[])
        row = {'task_sha256':task, 'runs_per_role':{role:len(grouped[role][task]) for role in ROLES}}
        four_way.append(row)
        if len(lines)!=1:
            status = 'unmatched_or_duplicate_spec'
        else:
            status = classify(lines[0]['declared'],policy,require=True)
        row['declared_scope']=status
        census[status]+=1
        if status!='allowed':
            continue
        row['declared_services']=lines[0]['declared']
        masks = {role:Counter(classify(candidate['servers'],policy,require=False)
                              for candidate in grouped[role][task]) for role in ROLES}
        row['candidate_scope_counts_by_role']={role:dict(kinds) for role,kinds in masks.items()}
        if any(not kinds['allowed'] for kinds in masks.values()):
            row['eligible_all_roles']=False
            continue
        row['eligible_all_roles']=True
        elected={role:choose(task,role,[r for r in grouped[role][task] if classify(r['servers'],policy,require=False)=='allowed'])
                 for role in ROLES}
        items = list(elected.values())
        w = agreement([r['world_sha256'] for r in items]); worlds[w]+=1
        s = agreement([r['seed_sha256'] for r in items]); seeds[s]+=1
        p = agreement([r['first_user_sha256'] for r in items]); requests[p]+=1
        selected.append({'task_sha256':task,'declared_services':row['declared_services'],
                         'spec_source_trace_sha256':lines[0]['source_trace_sha256'],
                         'recorded_world_identity':w,'recorded_seed_identity':s,'first_user_identity':p,
                         'roles':{k:address(r) for k,r in elected.items()}})
    shape={role:{'message_user_and_assistant':sum(bool(r['roles'][role]['role_counts'].get('user') and r['roles'][role]['role_counts'].get('assistant')) for r in selected),
                 'final_present':sum(r['roles'][role]['final_present'] for r in selected),
                 'bound_receipt_present':sum(r['roles'][role]['bound_receipts']>0 for r in selected)} for role in ROLES}
    census_result={'task_spec_rows':count,'task_spec_unique_ids':len(specs),'archives':archive_counts,
                   'candidate_task_union':len(union),'tasks_with_exactly_n_roles':dict(raw_roles),
                   'unfiltered_three_support_role_intersection':len(support_overlap),
                   'all_support_roles_but_no_pinned_query':len(support_overlap-overlap),
                   'unfiltered_four_way_intersection':len(overlap),'four_way_declared_scope':dict(census),
                   'scope_allowed_four_role_tasks':len(selected),'world_identity_across_selected_roles':dict(worlds),
                   'seed_identity_across_selected_roles':dict(seeds),'first_user_identity_across_selected_roles':dict(requests),
                   'selected_shape_by_role':shape,'all_roles_have_final_and_bound_receipt':sum(
                       all(r['final_present'] and r['bound_receipts']>0 for r in t['roles'].values()) for t in selected)}
    seal(HERE/'identity_census.json',{'design_sha256':digest(LOCK),'candidate_index_sha256':digest(HERE/'candidate_index.json'),
         'summary':census_result,'four_way_tasks':four_way})
    seal(HERE/'role_addresses.json',{'design_sha256':digest(LOCK),'candidate_index_sha256':digest(HERE/'candidate_index.json'),
         'scope':'Exact hashed addresses only. Unknown world or request equivalence remains unknown. No author verdict used.',
         'rows':selected})
    print(json.dumps(census_result,sort_keys=True),flush=True)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('step', choices=('freeze','join'))
    args=cli.parse_args()
    if args.step=='freeze':
        freeze()
    else:
        audit()
