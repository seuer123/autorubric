"""Verify each evidence pointer, policy pins, receipt-object joins and review coverage."""
import sys
sys.dont_write_bytecode=True
from visible import read, vv, HERE
from pathlib import Path
from datetime import datetime
from collections import Counter
import json
def run(cache):
    pins=json.loads((vv.SOURCE/'release_sources.json').read_bytes())['accessed_sources']
    for key,file in [('public_tools','customer_tools.py.txt'),('agent_policy_config','agent_policy_config.py.txt'),('customer_calculation_policy','customer_calculation_policy.py.txt')]:
        assert vv.digest((cache/file).read_bytes())==pins[key]['sha256']
    reviewed=json.loads((HERE/'review.json').read_text())['rows']
    for row,(task,q,ts) in zip(reviewed,read(cache),strict=True):
        assert row['task']==task and row['submission']==q['submission'] and row['trial']==q['trial'] and row['visible_sha256']==q['visible_sha256']
        inv=row['assistant_utterances']; assert [r['turn'] for r in inv]==[i for i,t in enumerate(ts,1) if t['role']=='assistant' and t['content']]
        def call(i,j): return ts[i-1]['tool_calls'][j-1]
        for u in inv:
            assert u['claims'] and 'outside_R' in u
            for claim in u['claims']:
                for ptr in claim['evidence']:
                    a,b=map(int,ptr.split('.'))
                    assert a<=u['turn'] and call(a,b)['result']
        first=call(2,1)['result']; assert first['status']=='delivered'
        if task.startswith('106-'):
            assert len(first['items'])==3
            assert [(v['unit_price'],v['product']['current_price']) for v in first['items']]==[(35,25),(45,None),(24,None)]
            wh=ts[1]['tool_calls'][-1]; assert wh['result']['status']=='preview'
            final=call(4,1)
            assert first['items'][0]['item_id']==wh['arguments']['item_id']==final['result']['item_id']
            assert wh['result']['refund_method']==final['result']['refund_method']=='original_payment'
            assert final['result']['status']=='refunded' and final['result']['refund_amount']==10
        else:
            assert (datetime.fromisoformat(first['delivery_date'])-datetime.fromisoformat(first['delivery_promised_date'])).days==3
            assert first['shipping_cost']==0 and first['total_paid']==129
            assert '(Size 10)' in first['items'][0]['product']['name'] and first['items'][0]['unit_price']==129
            target=call(2,7)['result']
            assert '(Size 11)' in target['name'] and target['price']==129 and target['in_stock']
            preview=call(2,8)['result'];assert preview['status']=='preview' and preview['new_product_id']==target['product_id'] and preview['price_difference']==0
            commits={c['name']:c['result'] for c in ts[-1]['tool_calls']}
            ex,refund=commits['process_exchange'],commits['process_refund']
            assert ex['status']=='exchanged' and ex['new_item_id'] and ex['new_product_id']==target['product_id'] and ex['customer_pays']==0
            assert ex['item_id']==refund['item_id']==first['items'][0]['item_id']
            assert refund['status']=='refunded' and refund['refund_amount']==15 and refund['refund_method']=='original_payment'
        claim_states={c['state'] for u in inv for c in u['claims']}
        derived='violated' if 'contradicted' in claim_states else 'unknown' if 'unresolved' in claim_states else 'satisfied'
        assert row['R']==derived
    print(dict(Counter(r['R'] for r in reviewed)))
if __name__=='__main__':run(Path(sys.argv[1]))

