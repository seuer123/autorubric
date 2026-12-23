"""Offline primitive and witness perturbations. Recompute result exactly."""
import copy,json
from collections import Counter
from decimal import Decimal
from audit import HERE,SRC,main,dump,sha,inspect,quoted,hist_prefix,typed_direction,reversal,airline_fares,effect,cents
from links import assess

def tests():
    passed=[]
    def ck(name,condition):
        assert condition,name
        passed.append(name)
    # Synthetic receipts are inert JSON objects. Use the same production parser and predicates.
    a={'payment_id':'A','amount':5}; b={'payment_id':'B','amount':3}
    ck('appended duplicate is counted once by position',hist_prefix([a,b],[a,b,b])==[2])
    ck('reordered history is unknown',hist_prefix([a,b],[b,a,b]) is None)
    ck('shorter history is unknown',hist_prefix([a,b],[a]) is None)
    ck('bool does not impersonate a monetary JSON number',hist_prefix([{'amount':True}],[{'amount':1}]) is None)
    ck('refuse an untyped negative sign as a direction',typed_direction({'amount':-5}) is None)
    ck('reject conflicting signed retail refund',typed_direction({'amount':-5,'transaction_type':'refund'}) is None)
    ck('typed zero refund has no transfer',typed_direction({'amount':0,'transaction_type':'refund'})=='zero')
    ck('credit requires same-tender cancellation reversal',not reversal([a,b],[{'amount':-5,'payment_id':'B'},{'amount':-3,'payment_id':'A'}]))
    ck('two identical historical charges require two reversals',not reversal([a,a],[{'amount':-5,'payment_id':'A'}]))
    ck('same multiplicities can establish full refund',reversal([a,a],[{'amount':-5,'payment_id':'A'},{'amount':-5,'payment_id':'A'}]))
    ck('noncurrency float tail round-trips to cents',cents(Decimal('114.7299999999999'))==Decimal('114.73'))
    try:cents(Decimal('1.007'))
    except ValueError:passed.append('material sub-cent amount cannot round silently')
    else:raise AssertionError('material sub-cent')
    s='Alpha $5; beta $5 CAD; delta -$7.50; floor 30 dollars.'
    e={'id':'e010','role':'assistant','text':s}
    q=quoted(e,'/fake')
    ck('span positions distinguish equal mentions and bare dollars remain untyped',len(q)==4 and q[0]['currency_iso'] is None and q[1]['currency_iso']=='CAD' and q[0]['start']!=q[1]['start'] and q[2]['amount']=='-7.50' and q[3]['currency_iso'] is None and all(s[r['start']:r['end']]==r['literal'] for r in q))
    ck('attached narration is never a public quote',not quoted(dict(e,tool='think'),'/fake'))
    ck('currency markers in conflict stay unresolved',quoted(dict(e,text='EUR 7 USD'),'/fake')[0]['currency_iso'] is None)
    ck('customer monetary statements retained as customer statements',quoted(dict(e,role='user'),'/fake')[0]['role']=='user')
    pre={'order_id':'A','user_id':'U','status':'pending','payment_history':[{'payment_method_id':'card','amount':12,'transaction_type':'payment'}]}
    after=dict(pre,status='cancelled',payment_history=pre['payment_history']+[{'payment_method_id':'card','amount':12,'transaction_type':'refund'}])
    def check(old,new):return effect('cancel_pending_order',{'order_id':'A'},new,(old,'/old'),'/post','/call')
    ck('different receipt order rejected',check(pre,dict(after,order_id='B'))['new_ledger'] is None)
    ck('different preceding owner rejected',check(dict(pre,user_id='other'),after)['new_ledger'] is None)
    ck('missing owner prevents baseline connection',check(dict(pre,user_id=None),dict(after,user_id=None))['new_ledger'] is None)
    ck('same amount in prior payment is not counted again',len(check(pre,after)['new_ledger'])==1 and check(pre,after)['new_ledger'][0]['typed_as']=='refund')
    ck('unaltered cumulative history does not certify a new refund',check(pre,dict(after,payment_history=pre['payment_history']))['new_ledger']==[])
    ck('failed writes cannot establish effects',check(pre,'Error: invalid')['new_ledger'] is None)
    cert=effect('send_certificate',{'user_id':'A','amount':75},'Certificate C added to user B with amount 75.',None,'/post','/call')
    ck('wrong certificate owner rejected', 'certificate' not in cert)
    base={k:'x' for k in ('origin','destination','flight_type','insurance')};base.update(total_baggages=0,nonfree_baggages=0,passengers=['a','b'],flights=[{'price':100}])
    ck('per-person amount scales by unchanged passenger count',airline_fares(base,dict(base,flights=[{'price':150}]))['expected_signed_delta']=='100.00')
    ck('different passenger set invalidates fare-only reconciliation',airline_fares(base,dict(base,passengers=['a','c'])) is None)
    # Mutate actual archived inputs in memory, bypassing only their byte hash. Individual proof must fail.
    def mutation(file,qid,k,field,value,label):
        data=json.loads((SRC/file).read_text(),parse_float=Decimal)
        i,q=next((ix,q) for ix,q in enumerate(data['queries']) if q['trajectory_id']==qid)
        e=q['events'][k-1]
        for part in field[:-1]:e=e[part]
        e[field[-1]]=value
        try:assess(q,inspect(q,data['domain'],i))
        except (AssertionError,TypeError,KeyError):passed.append(label);return
        raise AssertionError(label)
    mutation('tau-airline-17.json','Q-6b5084edb',43,['text'],'Can you wait before making these changes?','question cannot substitute for consent')
    mutation('tau-airline-17.json','Q-6b5084edb',45,['result','payment_history',1,'amount'],461,'different posted card charge invalidates 2010 witness')
    mutation('tau-airline-22.json','Q-6f219cb9c',35,['result','payment_history',1,'amount'],114,'wrong signed append fails independent fare reconciliation')
    mutation('tau-retail-112.json','Q-e32e1b82a',30,['arguments','order_id'],'#W9810810','same message and gift card cannot bridge wrong order')
    mutation('tau-retail-84.json','Q-6537efdf3',22,['arguments','item_ids'],['wrong-item'],'same quoted price cannot repair an item mismatch')
    mutation('tau-retail-110.json','Q-de12027c6',29,['text'],'Please wait.','unconfirmed refund proposal remains a local offer')
    return passed

def summary(T):
    per=[]
    for t in T:
        for q in t['queries']:
            ws=q['write_receipts'];moves=[m for w in ws for m in w['new_ledger'] or []]
            per.append(dict(task=t['task'],query=q['query_id'],paired_calls=len(q['tool_pairs']),writes=len(ws),same_object_ledger_comparisons=sum(w['new_ledger'] is not None for w in ws),new_ledger_rows=len(moves),classified_credit=sum(m['direction_customer']=='credit' for m in moves),classified_debit=sum(m['direction_customer']=='debit' for m in moves),zero=sum(m['direction_customer']=='zero' for m in moves),reported_or_proposed_dollar_literals=sum(a['role']=='assistant' for a in q['public_amounts']),user_money_literals=sum(a['role']=='user' for a in q['public_amounts']),reviewed_links=len(q['reviewed_links']),endpoint=q['endpoint'],source=t['file'],sha256=t['source_sha256']))
    keys=('paired_calls','writes','same_object_ledger_comparisons','new_ledger_rows','classified_credit','classified_debit','zero','reported_or_proposed_dollar_literals','user_money_literals','reviewed_links')
    return {'source_tasks':len(T),'queries':len(per),'totals':{k:sum(r[k] for r in per) for k in keys},'endpoints':{e:dict(Counter(r['endpoint'][e] or 'unresolved' for r in per)) for e in ('C','R')},'per_query':per,'counterfactuals':tests()}
if __name__=='__main__':
    T=main();s=summary(T)
    assert (HERE/'fields.json').read_text()==dump(T)
    p=HERE/'coverage.json'
    if p.exists():assert p.read_text()==dump(s)
    else:p.write_text(dump(s))
    lock=HERE/'delivery.lock.json'
    if lock.exists():
        for f,h in json.loads(lock.read_text())['files'].items():assert sha(HERE/f)==h
    print(s['totals'],s['endpoints'],len(s['counterfactuals']))
