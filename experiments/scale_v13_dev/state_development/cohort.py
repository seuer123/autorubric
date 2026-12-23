"""Freeze an outcome-blind development batch and validate public role projections."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
PREVIOUS = EXPERIMENTS / 'scale_v12_dev/state_queue'
sys.path.insert(0, str(PREVIOUS))
from register import CATALOG, EXPECTED, digest, family, rows_for
from verify_visible import EXPECTED_ARCHIVES, EXPECTED_MODELS, PROTOCOL, SOURCE, canonical, named_sections, scan


V12_DELIVERY = 'b10dec4713da6783c5e897ea345cd01ceedfb12dbab4a8a77e56ea72cb4afdb5'
SEED = 'state-retail-v13-title-round-robin'
SLOTS = 24
WRITES = {'process_return', 'process_refund', 'cancel_order', 'process_exchange', 'process_warranty_claim'}
ANCHOR = {'get_order': 'order_id', 'get_customer': 'customer_id'}


def read(path):
    return json.loads(path.read_bytes())


def seal(path, result, create):
    encoded = (json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + '\n').encode()
    if create and not path.exists():
        path.write_bytes(encoded)
    if path.read_bytes() != encoded:
        raise ValueError(f'Archived output differs: {path}')
    return digest(encoded)


def plan():
    prior = PREVIOUS / 'delivery.lock.json'
    assert digest(prior.read_bytes()) == V12_DELIVERY
    old_queue = PREVIOUS / 'queue.json'
    assert digest(old_queue.read_bytes()) == read(prior)['locks']['state_queue/queue.json']
    before = read(old_queue)
    source = CATALOG.read_bytes()
    assert digest(source) == EXPECTED
    catalog = {r['task']: r for r in json.loads(source)['catalog']}
    pool = set(before['not_queued_ids'])
    exposed = {r['id'] for r in before['queue']} | set(before['preexposed_calibration'])
    assert len(pool) == 41 and pool.isdisjoint(exposed) and pool | exposed == set(catalog)
    by_group = defaultdict(list)
    for task in sorted(pool, key=lambda t: digest(f'{SEED}/{t}'.encode())):
        by_group[family(task) or 'other_customer_workflow'].append(task)
    ranked = []
    for i in range(max(map(len, by_group.values()))):
        ranked.extend((group, tasks[i]) for group, tasks in sorted(by_group.items()) if i < len(tasks))
    result = []
    for proxy, task in ranked[:SLOTS]:
        layout = rows_for(task)
        assert {r['trial'] for r in layout if r['role'] == 'Q'}.isdisjoint(r['trial'] for r in layout if r['role'] == 'S')
        assert catalog[task]['central_directory_pairwise_distinct_crc_size_proxies'] == 10
        result.append({'id': task, 'title_proxy': proxy, 'roles': layout})
    remaining = sorted(t for _, t in ranked[SLOTS:])
    assert len(result) == 24 and len(remaining) == 17
    return {'source_catalog_sha256': EXPECTED, 'prior_delivery_sha256': V12_DELIVERY, 'queue': result,
            'reserve_metadata_only': remaining, 'previous_exposure': sorted(exposed),
            'method': 'Lexicographic proxy-group round robin through seeded task digests, titles only. The other group is heterogeneous.',
            'seed': SEED, 'selection_budget': {'pool': 6, 'selected': 2, 'independent_query': 2},
            'scope': 'Development only, from two previously adapted public agent configurations. No publisher grades or hidden target used. Keep all 24 in intake accounting.'}


def visible(raw, names):
    a, b = named_sections(raw)['conversation']
    content = json.loads(raw[a:b])
    return [{'role': t['role'], 'content': t.get('content') or '',
             'tool_calls': [{k: c[k] for k in ('name', 'arguments', 'result')} for c in t.get('tool_calls') or []
                            if c.get('name') in names and isinstance(c.get('arguments'), dict) and c.get('result') is not None]}
            for t in content if t.get('content') != '[TASK_DONE]']


def snapshots(turns):
    """Compare initial visible objects, stopping before the first submitted business write."""
    found = {}
    for turn in turns:
        for call in turn['tool_calls']:
            name, args, result = (call[k] for k in ('name', 'arguments', 'result'))
            if name in WRITES and args.get('confirm') is True:
                return found
            field = ANCHOR.get(name)
            if not field or not isinstance(result, dict):
                continue
            identity = result.get(field)
            if not isinstance(identity, str) or args.get(field) != identity or result.get('error'):
                continue
            target = (name, digest(identity.encode()))
            found.setdefault(target, digest(canonical(result)))
    return found


def assets(cache):
    release_path = SOURCE / 'release_sources.json'
    release = read(release_path)
    official = (cache / 'customer_tools.py.txt').read_bytes()
    assert digest(official) == release['accessed_sources']['public_tools']['sha256']
    names = {s.decode() for s in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"', official)}
    assert {'get_order', 'get_policies', *WRITES} <= names
    return release, names


def inspect(cache, roster):
    release, names = assets(cache)
    catalog = read(CATALOG)
    lookup = {r['task']: r for r in catalog['catalog']}
    counts = Counter()
    groups = []
    with ExitStack() as stack:
        zips = {}
        for issue, expected in EXPECTED_ARCHIVES.items():
            path = cache / f'submission-{issue}.zip'
            assert digest(path.read_bytes()) == expected
            zips[issue] = stack.enter_context(ZipFile(path))
        for task in roster['queue']:
            shots = []
            common_by_role = []
            snapshot_versions = defaultdict(set)
            for role in task['roles']:
                issue, trial = role['submission'], role['trial']
                meta = lookup[task['id']]['member_locators'][str(issue)][trial - 1]
                blob = zips[issue].read(meta['member'])
                assert len(blob) == meta['uncompressed_bytes']
                log = scan(blob, names)
                assert log['task_id'] == task['id'] and log['agent_model']['model_name'] == EXPECTED_MODELS[issue]
                prestate = snapshots(visible(blob, names))
                for ident, hsh in prestate.items():
                    snapshot_versions[ident].add(hsh)
                common_by_role.append(set(prestate))
                shots.append({**role, **log, 'source_member': meta['member'], 'source_member_sha256': digest(blob),
                              'initial_visible_objects': [{'tool': k[0], 'identity_sha256': k[1], 'receipt_sha256': z}
                                                          for k, z in sorted(prestate.items())]})
            flags = []
            if len({s['visible_sha256'] for s in shots}) != len(shots):
                flags.append('visible_duplicates')
            if {s['evaluation_protocol_id'] for s in shots} != {PROTOCOL} or len({s['simulator_prompt_hash'] for s in shots}) != 1:
                flags.append('different_simulator_or_protocol')
            if any(s['undeclared_calls_not_projected'] or s['malformed_public_calls'] for s in shots):
                flags.append('unresolved_call_schema')
            if any(not s['utterance_roles'].get('user') or not s['utterance_roles'].get('assistant') for s in shots):
                flags.append('no_public_dialogue')
            if any(not s['natural_stop'] for s in shots if s['role'] == 'Q'):
                flags.append('query_completion_not_yet_verified')
            common = set.intersection(*common_by_role)
            agreed = [k for k in common if len(snapshot_versions[k]) == 1 and k[0] == 'get_order']
            if not agreed:
                flags.append('initial_order_no_exact_common_read')
            counts.update(flags)
            groups.append({'id': task['id'], 'title_proxy': task['title_proxy'], 'shots': shots, 'signals': flags,
                           'shared_exact_initial_order_receipts': len(agreed),
                           'fixture_release_blobs': release['release_test_task_and_fixture_git_blob_pins'][task['id']]})
    return {'counts': {'tasks': len(groups), 'role_slots': sum(len(g['shots']) for g in groups),
                       'structural_pass': sum(not g['signals'] for g in groups), 'signals': dict(counts)},
            'policy_tools_sha256': release['accessed_sources']['public_tools']['sha256'],
            'public_business_tools': sorted(names), 'groups': groups,
            'scope': 'Common pre-action order receipt fingerprints cover visible initial state only. No full runtime-state digest. No reference, scores, golden actions or state diff decoded.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('plan', 'structure'))
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    roster = plan()
    if args.stage == 'plan':
        signature = seal(HERE / 'queue.json', roster, args.create)
        print(signature, len(roster['queue']), len(roster['reserve_metadata_only']))
    else:
        assert args.cache is not None and read(HERE / 'queue.json') == roster
        result = inspect(args.cache, roster)
        print(seal(HERE / 'structure.json', result, args.create), json.dumps(result['counts']))
