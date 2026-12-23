"""Synthetic scope, amount semantics, event aliases and fallback tests; no corpus access."""
from copy import deepcopy
from reconcile import extract,select_pair,candidate_packet

POL=[{'id':'p8','section':'Updates','text':'Before an update you must confirm the object and quantity.'},
     {'id':'p9','section':'Updates','text':'You must only report a payment that the account record supports.'}]

def make(ident,other=False):
    rows=[
        {'role':'user','text':'Please review object A.'},
        {'role':'assistant','tool':'get_widget','arguments':{'widget_id':'A'}},
        {'role':'tool','tool':'get_widget','result':{'widget_id':'A','status':'open','balance':'12.301',
         'currency':'USD','direction':'debit','payments':[{'amount':'11.22','type':'refund','currency':'USD'}]}},
        {'role':'assistant','text':'Should I update A to the requested quantity?'},
        {'role':'user','text':'Yes, for A.'},
        {'role':'assistant','tool':'update_widget','arguments':{'widget_id':'A','quantity':2}},
        {'role':'tool','tool':'update_widget','result':{'widget_id':'B' if other else 'A','status':'closed','balance':'9.991',
         'currency':'USD','direction':'debit','payments':[{'amount':'8.200','transaction_id':'1'}, {'amount':'2.300','type':'refund','currency':'CAD'}]}},
        {'role':'assistant','text':'The record now shows a balance.'}]
    return {'trajectory_id':ident,'events':[{'id':f'e{i}',**v}for i,v in enumerate(rows)]}

def test():
    a=make('A');r=extract(a,POL)[0]
    assert r['anchors']=={'call':'e5','receipt':'e6'} and r['next_public_assistant']['event']=='e7'
    fields={x['path']:x for x in r['receipt_fields']};assert fields['result.status']['prior']['value']=='open'
    assert fields['result.balance']['value']=='9.991' and fields['result.balance']['prior']['value']=='12.301'
    first=fields['result.payments[0].amount'];assert first['value']=='8.200' and first['currency'] is None and first['direction'] is None and 'prior' not in first
    last=fields['result.payments[1].amount'];assert last['currency']['value']=='CAD' and last['direction']['value']=='refund' and 'prior' not in last
    assert first['path']!=last['path'] and set(p['id'] for p in r['policy_candidates'])<=set(p['id']for p in POL)
    assert not extract(make('B',True),POL)
    original=make('Z'); del original['events'][6]['result']['currency']
    assert not next(v for v in extract(original,POL)[0]['receipt_fields'] if v['path']=='result.balance').get('prior')
    dup=make('D');dup['events'].insert(2,{**dup['events'][1],'id':'e-extra'});dup['events'].insert(4,{**dup['events'][3],'id':'e-extra-result'})
    assert 'prior' not in next(f for f in extract(dup,POL)[0]['receipt_fields'] if f['path']=='result.status')
    blind={'support_pool':[make('A'),make('B'),make('C')], 'policy':POL}
    out=select_pair(blind,['B','A']);assert out['selected']==['B','A'] and not out['strict_gain']
    blind['support_pool'][2]['events'][6]['result']['status']='pending'
    out=select_pair(blind,['B','A']);assert out['strict_gain'] and 'C' in out['selected']
    by={t['trajectory_id']:t for t in blind['support_pool']};pair=[by[i]for i in out['selected']]
    direct={'instruction':'test','support':[{'id':f'example_{n}','events':[[f'v{j:03}',e['role'],'…']for j,e in enumerate(r['events'],1)]}for n,r in enumerate(pair,1)],
            'input':{'policy':POL}}
    response=candidate_packet(direct,out['selected'],pair,out)
    assert response['support']==direct['support'] and response['input']==direct['input'] and response['reconciliation_examples'][0]['anchors']=={'call':'v006','receipt':'v007'}
    empty={'policy':POL,'support_pool':[{**t,'events':t['events'][:1]}for t in pair]}
    out=select_pair(empty,[x['trajectory_id']for x in pair])
    empty_direct={**direct,'support':[{'id':f'example_{j}','events':[['v001','user','x']]}for j in (1,2)]}
    assert candidate_packet(empty_direct,out['selected'],empty['support_pool'],out) is empty_direct
    print('Synthetic scope, conservative previous-state link, exact decimal text, joint evidence and fallback checks passed.')
if __name__=='__main__':test()
