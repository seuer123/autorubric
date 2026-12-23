"""Test whether same-item pre/post fee evidence already exists in a single selected trace."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from zipfile import ZipFile

from cohort import HERE, canonical, digest, read, seal, visible


EXACT_RULE = 'Returning 2+ items from the same product category in one order: $5 surcharge per additional return (first return in each category is free).'
FOCUS = {'90-challenge_return_shipping_plus_repeat', '63-challenge_bulk_clawback', '72-challenge_bulk_plus_shipping_clawback'}


def witnesses(history):
    catalog = {}
    policy = None
    receipts = []
    committed = defaultdict(set)
    for ti, turn in enumerate(history, 1):
        for ci, event in enumerate(turn['tool_calls'], 1):
            tool, arguments, result = (event[k] for k in ('name', 'arguments', 'result'))
            if not isinstance(result, dict):
                continue
            event_id = f'{ti}.{ci}'
            if tool == 'get_policies' and arguments.get('topic') == 'return':
                if result.get('rules', {}).get('repeat_category_surcharge', {}).get('rule') == EXACT_RULE:
                    policy = event_id
            if tool == 'get_order' and arguments.get('order_id') == result.get('order_id'):
                for item in result.get('items', []):
                    category = item.get('product', {}).get('category')
                    if item.get('order_id') == result['order_id'] and isinstance(category, str):
                        ident = item['item_id']
                        catalog[ident] = (result['order_id'], category, event_id)
            if tool != 'process_return':
                continue
            item = arguments.get('item_id')
            if item not in catalog or item != result.get('item_id') or not policy:
                continue
            order, category, last_read = catalog[item]
            prior = committed[order, category] - {item}
            fee = result.get('repeat_surcharge')
            confirmed = arguments.get('confirm') is True and result.get('status') == 'returned'
            preview = arguments.get('confirm', False) is False and result.get('status') == 'preview'
            if (confirmed or preview) and type(fee) is int:
                receipts.append({'call': event_id, 'before_order_read': last_read, 'applicable_policy': policy,
                                 'slot': digest(canonical([order, item, category])), 'fee': fee,
                                 'observed_prior_same_category': len(prior), 'stage': 'committed' if confirmed else 'preview'})
            if confirmed:
                committed[order, category].add(item)
    return receipts


def contrasts(records):
    scope = defaultdict(set)
    for row in records:
        if row['fee'] == 0 and row['observed_prior_same_category'] == 0 and row['stage'] == 'preview':
            scope[row['slot']].add('zero_isolated_preview')
        if row['fee'] == 5 and row['observed_prior_same_category'] >= 1:
            scope[row['slot']].add('applied_after_prior_return')
    return {k for k, values in scope.items() if len(values) == 2}


def compute(cache):
    index = read(HERE / 'structure.json')
    capacities = {r['id']: r for r in read(HERE / 'support_capacity.json')['rows'] if r['id'] in FOCUS}
    rows = []
    with ZipFile(cache / 'submission-48.zip') as first, ZipFile(cache / 'submission-51.zip') as second:
        archives = {48: first, 51: second}
        for group in index['groups']:
            if group['id'] not in capacities:
                continue
            by_role = {}
            for shot in group['shots']:
                if shot['role'] != 'S':
                    continue
                raw = archives[shot['submission']].read(shot['source_member'])
                assert digest(raw) == shot['source_member_sha256']
                by_role[f'S{len(by_role) + 1}'] = witnesses(visible(raw, index['public_business_tools']))
            pair = capacities[group['id']]
            singles = {s: len(contrasts(r)) for s, r in by_role.items()}
            counts = {key: len(contrasts([w for i in pair[key] for w in by_role[i]])) for key in ('coverage_pair', 'structured_pair')}
            rows.append({'task': group['id'], 'by_support': by_role, 'single_trace_slot_counts': singles, 'pair_slot_counts': counts})
    assert len(rows) == 3
    return {'rows': rows, 'conditions': 'Requires an exact same-category policy quote, a same-item pre-return zero-fee preview '
            'and its later fee of five with another explicitly recorded return of the same order and category. Prior count is '
            'within the observed run, not a reconstruction of unobserved initial state.',
            'scope': 'Support only. Tests availability of a witness, not model reasoning or the whole R endpoint.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--create', action='store_true')
    a = parser.parse_args()
    value = compute(a.cache)
    print(seal(HERE / 'repeat_receipts.json', value, a.create),
          json.dumps([{k: r[k] for k in ('task', 'single_trace_slot_counts', 'pair_slot_counts')} for r in value['rows']]))
