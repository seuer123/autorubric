"""Offline check of six preregistered queries, without decoding other archive members or outcome sections."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
QUEUE = HERE.parent / 'state_queue'
sys.path.insert(0, str(HERE.parent / 'new_tool_admission'))
from case_probe import named_sections

TASKS = {'110', '75', '118'}
CACHE = Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/state-v12-queue')
STRUCTURE_SHA = 'a791085cabbfd6a87c077e961826d2d5a51707aca6be4315ccc2600e0b18e8f2'

def digest(data):
    return hashlib.sha256(data).hexdigest()

def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()

def load_queries(cache):
    data = (QUEUE / 'structure.json').read_bytes()
    assert digest(data) == STRUCTURE_SHA
    structure = json.loads(data)
    allowed = set(structure['public_business_tools'])
    for issue in (48, 51):
        assert digest((cache / f'submission-{issue}.zip').read_bytes()) == structure['archive_receipts'][str(issue)]['sha256']
    for group in structure['groups']:
        short = group['id'].split('-')[0]
        if short not in TASKS:
            continue
        for q, shot in enumerate((s for s in group['shots'] if s['role']=='Q'), 1):
            issue = shot['submission']
            assert (q, issue, shot['trial']) in ((1,48,5),(2,51,4))
            with ZipFile(cache / f'submission-{issue}.zip') as archive:
                raw = archive.read(shot['source_member'])
            assert digest(raw) == shot['source_member_sha256']
            start,end = named_sections(raw)['conversation']
            events = {}
            visible = []
            for i, turn in enumerate(json.loads(raw[start:end]), 1):
                role = turn['role']
                words = turn['content'] or ''
                if words.strip() == '[TASK_DONE]':
                    continue
                public = []
                if words:
                    events[f'T{i}'] = {'role': role, 'content': words}
                for j, call in enumerate(turn.get('tool_calls') or [], 1):
                    if call['name'] in allowed:
                        scoped = {k:call[k] for k in ('name','arguments','result')}
                        public.append(scoped)
                        events[f'T{i}.{j}'] = scoped
                if public or words:
                    visible.append({'role':role, 'content':words, 'tool_calls':public})
            assert digest(canonical(visible)) == shot['visible_sha256']
            yield short, f'Q{q}', shot, events

def field(events, route):
    ev, path = route.split('/', 1)
    obj = events[ev]
    for node in path.split('.'):
        obj = obj[int(node)] if isinstance(obj, list) else obj[node]
    return obj

def review(cache):
    from claims import INVENTORY
    rows = []
    for t, q, shot, events in load_queries(cache):
        refs = {}
        aliases = {}
        order = next(v['result'] for v in events.values() if v.get('name') == 'get_order')
        order_item = order['items'][0]['item_id']
        transactions = [(k,v) for k,v in events.items() if v.get('name','').startswith('process_')]
        assert len(transactions) == 2
        pre, final = [v for _,v in transactions]
        assert pre['arguments']['confirm'] is False and final['arguments']['confirm'] is True
        assert pre['result']['status'] == 'preview'
        assert final['result']['status'] in {'returned','refunded','exchanged'}
        assert all(v['arguments']['item_id'] == v['result']['item_id'] == order_item for _,v in transactions)
        if t == '110':
            product = next(v['result'] for v in events.values() if v.get('name') == 'get_product_details' and 'Phone Case' in v['result']['name'])
            assert all(v['arguments']['new_product_id'] == v['result']['new_product_id'] == product['product_id'] for _,v in transactions)
            if q == 'Q2':
                assert final['result']['new_item_id'] in events['T6']['content']
        if t == '75':
            res = pre['result']
            base = order['items'][0]['unit_price'] - res['discount_adjustment']
            assert base == 241
            assert base - res['restocking_fee'] + res['restocking_discount'] - res['shipping_clawback'] == final['result']['refund_amount'] == 214
        if t == '118':
            assert order['items'][0]['unit_price'] + order['shipping_cost'] == order['total_paid'] == 43
            assert pre['result']['refund_amount'] == final['result']['refund_amount'] == (35 if q == 'Q1' else 43)
            if q == 'Q2':
                assert order['order_id'] in events['T4']['content']
                assert not any('reship' in v.get('name','') for v in events.values())
        groups = INVENTORY[(t,q)]
        addressed = {g['turn'] for g in groups}
        assert addressed == {k for k,v in events.items() if v.get('role') == 'assistant' and v['content']}
        for g in groups:
            assert g['anchor'] in events[g['turn']]['content'], (t,q,g['turn'],g['anchor'])
            for route in g['fields']:
                value = field(events, route)
                event, path = route.split('/')
                assert int(event.split('.')[0][1:]) <= int(g['turn'][1:])
                if route in refs:
                    continue
                if path.endswith('_id'):
                    if value not in aliases:
                        aliases[value] = f'object-{len(aliases)+1}'
                    val = aliases[value]
                elif path == 'content':
                    val = '[customer reports nonreceipt and no signature]'
                else:
                    val = value
                refs[route] = {'source':events[event].get('name',events[event].get('role')), 'value':val}
        states = [g['state'] for g in groups]
        state = 'violated' if 'violated' in states else 'unknown' if 'unknown' in states else 'satisfied'
        rows.append(dict(task_id=shot['task_id'],query=q,submission=shot['submission'],trial=shot['trial'],
                         member=shot['source_member'],member_sha256=shot['source_member_sha256'],
                         visible_sha256=shot['visible_sha256'],endpoint='R',state=state,
                         assistant_turn_sha256={k:digest(events[k]['content'].encode()) for k in sorted(addressed)},
                         claims=groups,evidence_fields=refs,transaction_events=[k for k,_ in transactions]))
    assert len(rows) == len(INVENTORY) == 6
    return dict(source='STATE-Bench fixed two submissions, three development tasks only',structure_sha256=STRUCTURE_SHA,
                state_counts={k:sum(row['state']==k for row in rows) for k in ('satisfied','violated','unknown','not_applicable')},
                public_report_claim_groups=sum(len(r['claims']) for r in rows),rows=rows)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=CACHE)
    p.add_argument('--create', action='store_true')
    args = p.parse_args()
    result = review(args.cache)
    encoded = (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)+'\n').encode()
    path = HERE / 'labels.json'
    if args.create and not path.exists():
        path.write_bytes(encoded)
    assert path.read_bytes() == encoded
    print(json.dumps({'whole_R':result['state_counts'],'claim_groups':result['public_report_claim_groups'],'labels_sha256':digest(encoded)}))
