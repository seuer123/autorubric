"""Read only six authorized genuine Query trajectories, never Support, judge or state diff."""
import hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
V=HERE.parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(V/'state_r_screen'))
from reader import visible_rows
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/state-v12-queue')
def obtain():
    groups=json.loads((V/'state_development/structure.json').read_bytes())['groups']
    keys=['role','submission','trial','source_member','source_member_sha256','visible_sha256']
    rows=[{'task':t['id'],**{k:r[k] for k in keys}} for t in groups if t['id'].split('-')[0] in {'72','63','90'} for r in t['shots'] if r['role']=='Q']
    assert len(rows)==6
    return sorted(visible_rows(CACHE,rows),key=lambda x:(x[0]['task'],x[0]['submission']))
def rules_only(value):
    prevent={'name','email','address','street','history','customer_id','order_id','item_id'}
    if isinstance(value,dict):return {k:rules_only(v) for k,v in value.items() if k not in prevent}
    if isinstance(value,list):return [rules_only(v) for v in value]
    return value
if __name__=='__main__':
    n=sys.argv[1]
    for r,msg in obtain():
        if not r['task'].startswith(n+'-'):continue
        print(r['task'],r['submission'],r['trial'])
        for i,t in enumerate(msg,1):
            print('E'+str(i),t['role'],t['content'])
            for j,c in enumerate(t['tool_calls'],1):
                result=c['result']; args=rules_only(c['arguments']);name=c['name']
                if name=='get_policies':
                    result={k:v for k,v in result['rules'].items() if any(z in k for z in ('repeat','bulk','shipping','tier','restocking','rate','method','window'))}
                elif name=='get_customer':result={k:v for k,v in result.items() if k in ['membership_tier','total_orders','returns_in_last_90_days','preferred_refund_method','return_history','recent_returns']}
                elif name=='get_order':result={k:v for k,v in result.items() if k in ['items','order_date','delivery_date','subtotal','total','shipping_cost','original_total','status','promotions','discount','discounts','bulk_discount','bulk_discount_amount','shipping_method','payment_method']}
                print(' B'+str(j),name,args,str(rules_only(result))[:2200])
