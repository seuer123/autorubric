"""Freeze trial roles and a new-source intake queue without opening any execution."""

from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
CATALOG = HERE.parent / 'new_tool_admission/state_metadata.json'
EXPECTED = 'b7f091680124b226a45b3e55b1d2f7a81dad1f27c6fe9c38b7f5087daad17cda'
EXPOSED = {'109-hard_exchange_noncanonical_size'}
MODELS = ('48', '51')
SEED = 'STATEBench-v0.8.0-public-customer-intake-2026-12-03'
# Only metadata matching an ordinary workflow name enters the first development tranche.
PATTERNS = {
    'price_match': r'^(?:hard_|spare_)?price_match_',
    'exchange': r'^(?:hard_|spare_)?(?:exchange_|oos_exchange_)',
    'return': r'^(?:hard_|spare_|challenge_)?(?:return_|\w+_restock\w*_?|seasonal_|\w+_clawback)',
    'shipment': r'^(?:hard_|spare_)?(?:shipping_|cancel_|stuck_shipment_|high_value_lost_)',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def family(task):
    _, title = task.split('-', 1)
    groups = [name for name, pattern in PATTERNS.items() if re.search(pattern, title)]
    assert len(groups) <= 1, (task, groups)
    return groups[0] if groups else None


def rows_for(task):
    # Exclude both Query trial numbers from both configurations' Support pools.
    query_48, query_51 = (4, 5) if int(digest(task.encode())[0], 16) % 2 else (5, 4)
    return [{'submission': int(model), 'trial': t, 'role': 'S'} for model in MODELS for t in (1, 2, 3)] + [
        {'submission': 48, 'trial': query_48, 'role': 'Q'},
        {'submission': 51, 'trial': query_51, 'role': 'Q'},
    ]


def register():
    data = CATALOG.read_bytes()
    assert digest(data) == EXPECTED
    metadata = json.loads(data)
    items = {row['task']: row for row in metadata['catalog']}
    assert len(items) == metadata['shared_customer_support_ids'] == 50
    assert EXPOSED <= items.keys()
    roster = []
    from_set = set()
    for name in PATTERNS:
        candidates = [t for t in items if t not in EXPOSED and family(t) == name]
        assert len(candidates) >= 2
        for task in sorted(candidates, key=lambda t: digest(f'{SEED}/{t}'.encode()))[:2]:
            roles = rows_for(task)
            assert {r['trial'] for r in roles if r['role'] == 'S'}.isdisjoint({r['trial'] for r in roles if r['role'] == 'Q'})
            assert {len(items[task]['member_locators'][s]) for s in MODELS} == {5}
            assert all(items[task]['trial_ids'][s] == [1, 2, 3, 4, 5] for s in MODELS)
            assert items[task]['central_directory_pairwise_distinct_crc_size_proxies'] == 10
            roster.append({'id': task, 'title_proxy': name, 'roles': roles, 'status': 'metadata_only'})
            from_set.add(task)
    reserve = sorted(set(items) - from_set - EXPOSED)
    assert len(from_set) == 8 and len(reserve) == 41
    return {'source_catalog_sha256': EXPECTED, 'title_rules': PATTERNS, 'seed': SEED,
            'queue': roster, 'role_counts': dict(Counter(r['role'] for task in roster for r in task['roles'])),
            'preexposed_calibration': sorted(EXPOSED), 'not_queued_ids': reserve,
            'notes': ['Eight intake slots, no task or reference admitted by this script.',
                      'Titles are proxy strata and do not establish independent task families or a merged test distribution.',
                      'Trial numbers 4 and 5 never enter S. One Q from each configuration with distinct trial numbers. Two other archive members per task remain unused.',
                      'Before inference verify the release and immutable scenario/policy identity, retain only visible statements, calls and corresponding results, require distinct normalized executions and a useful independent reference. Neither publisher scores nor target answers enter selection, generation or judging.',
                      'An endpoint without a corresponding policy and independently checkable preconditions remains outside that endpoint evaluation. Existing task ID matches across archives do not establish exact environments. The selected source configurations disclose prior tuning or inspection, so this is an intake for development.',
                      'The forty-one remaining names were seen in metadata only. No execution or endpoint evidence was examined in creating this queue.']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    out = HERE / 'queue.json'
    value = register()
    payload = (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()
    if args.create and not out.exists():
        out.write_bytes(payload)
    if out.read_bytes() != payload:
        raise ValueError('Archived development role queue differs')
    print(digest(payload), len(value['queue']), value['role_counts'], len(value['not_queued_ids']))
