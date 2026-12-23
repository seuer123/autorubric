"""Revisit timestamp-dependent observations against the pinned public scenario clock."""

import argparse
from datetime import datetime
from pathlib import Path
import sys

from cohort import HERE, digest, read, seal


sys.path.insert(0, str(HERE.parent / 'state_r_screen'))
from reader import development_rows, visible_rows


def calculate(cache):
    source = HERE / 'task_clocks.json'
    clocks = {r['task']: r for r in read(source)['rows']}
    choice = [r for r in development_rows() if r['task'].startswith('106-') or
              (r['task'].startswith('110-') and r['submission'] == 48)]
    rows = []
    for role, events in visible_rows(cache, choice):
        name = role['task']
        price_match = name.startswith('106-')
        stamp = clocks[name]
        now = datetime.fromisoformat(stamp['clock'])
        assert stamp['exact_opening_matches'] == stamp['archive_role_count']
        call = events[1]['tool_calls'][0]
        assert call['name'] == 'get_order' and call['result']['order_id'] == call['arguments']['order_id']
        order = call['result']
        previous = datetime.fromisoformat(order['delivery_date'])
        hours = (now - previous).total_seconds() / 3600
        rule = ('The product may have fallen below the purchase price before delivery. The observed current price and '
                'an as-of time 22 hours after delivery do not reveal when it changed.' if price_match else
                'The same ordered item has a baseline 15-day return window; 118 elapsed hours lie within it without '
                'depending on a possible tier extension.')
        if price_match:
            assert hours == 22
        else:
            assert hours == 118 and order['items'][0]['product']['return_window_days'] == 15
        rows.append({'task': name, 'submission': role['submission'], 'trial': role['trial'],
                     'prior_v12_R': 'unknown', 'supplemented_R': 'unknown' if price_match else 'satisfied',
                     'delivery_time': order['delivery_date'], 'scenario_clock': stamp['clock'], 'elapsed_hours': hours,
                     'task_input_sha256': stamp['task_input_sha256'], 'public_query_sha256': role['visible_sha256'],
                     'delivery_path': 'visible[1].tool_calls[0].result.delivery_date', 'reason': rule})
    assert len(rows) == 3
    return {'task_clocks_sha256': digest(source.read_bytes()), 'rows': rows,
            'scope': 'Retrospective sensitivity to a public scenario clock. Prior references are archived separately. This does not supply a missing price-change date or any new natural positive.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--create', action='store_true')
    a = parser.parse_args()
    result = calculate(a.cache)
    print(seal(HERE / 'time_scope.json', result, a.create), [r['supplemented_R'] for r in result['rows']])
