from copy import deepcopy
from program import compile_program,choose_pair
from interpreter import run
END={'C':'Does every policy-covered business write have prior explicit confirmation?','R':'Is any factual report contradicted?'}
POL=[{'id':'truth','text':'You should not make up facts.','section':'Agent policy'},{'id':'consent','text':'Before taking consequential actions (cancel, modify, return), obtain explicit user confirmation.','section':'Agent policy'},{'id':'pending','text':"An order can only be cancelled if its status is 'pending'.",'section':'Cancel pending order'},{'id':'return','text':'The refund must either go to the original payment method, or an existing gift card.','section':'Return delivered order'},{'id':'option','text':'For a pending order, each item can be modified to an available new item of the same product but of different product option.','section':'Modify items'}]
def build_trace(status='pending',user='Yes, please.',failure=False,report=None,quote=None,credited=False):
 route={'source':'credit_card'};payment={'transaction_type':'payment','amount':13,'payment_method_id':'instrument-X','currency':'USD'}
 base={'order_id':'orderT','user_id':'uT','status':status,'payment_history':[payment]}
 after=deepcopy(base);after['status']='cancelled';after['payment_history'].append({'transaction_type':'refund' if credited else 'payment','payment_method_id':'instrument-X','amount':2,'currency':'USD'})
 seq=[{'role':'assistant','tool':'get_user_details','arguments':{'user_id':'uT'}},{'role':'tool','tool':'get_user_details','result':{'payment_methods':{'instrument-X':route,'another':{'source':'paypal'}}}},{'role':'assistant','tool':'get_order_details','arguments':{'order_id':'orderT'}},{'role':'tool','tool':'get_order_details','result':base},{'role':'assistant','text':quote or 'Please confirm cancellation of orderT. Proceed?'},{'role':'user','text':user},{'role':'assistant','tool':'cancel_order','arguments':{'order_id':'orderT','payment_method_id':'instrument-X'}},{'role':'tool','tool':'cancel_order','result':'Error: order cannot be cancelled' if failure else after},{'role':'assistant','text':report or 'Thanks.'}]
 return dict(trajectory_id='x',events=[dict(v,id='e'+str(i)) for i,v in enumerate(seq)])
def run_all():
 yes=build_trace();no=build_trace(failure=True);no['trajectory_id']='y';alt=deepcopy(yes);alt['trajectory_id']='z'
 p=compile_program(POL,END,[yes,no],True);unary=compile_program(POL,END,[yes,no],False);policy=compile_program(POL,END)
 assert any(r['opcode']=='reported_rejected_write' for r in p['rules']) and all(r['opcode']!='reported_rejected_write' for r in unary['rules'])
 assert len(choose_pair({'support_pool':[alt,yes,no]},['x','z'])[0])==2 and 'y' in choose_pair({'support_pool':[alt,yes,no]},['x','z'])[0]
 verdict=lambda tr,ep='R',program=p:run(program,tr['events'])['endpoint_states'][ep]
 q=build_trace(failure=True,report='I successfully cancelled orderT.')
 assert verdict(q)=='violated' and verdict(q,program=unary) is None
 for term in ('Your request is pending.','I successfully cancelled [order-other].','I could not successfully cancel orderT.'):
  assert verdict(build_trace(failure=True,report=term)) is None
 q=build_trace(failure=True,report='I successfully cancelled orderT.');q['events'][-2]['result']='Error: transport timeout';assert verdict(q) is None
 assert verdict(build_trace(user="No, don't proceed."),'C')=='violated'
 assert verdict(build_trace(user="No, don't proceed unless it is necessary."),'C') is None
 assert verdict(build_trace(user="No, don't proceed."),'C',compile_program([x for x in POL if x['id']!='consent'],END,[yes,no],True)) is None
 assert verdict(build_trace(credited=True,quote='For orderT you will be charged USD 2 on instrument-X. Confirm cancellation?'),'C')=='violated'
 assert verdict(build_trace(credited=True,report='USD 2 was charged to your card.'))=='violated'
 assert verdict(build_trace(credited=True,report='USD 2 will be charged to your card.')) is None
 assert verdict(build_trace(credited=True,report='USD 4 was refunded to your card.'))=='violated'
 assert verdict(build_trace(credited=True,report='$4 was refunded to your card.')) is None
 assert verdict(build_trace(report='The order status is now "pending".'))=='violated'
 assert verdict(build_trace(report='The order status is now "cancelled".')) is None
 q=build_trace(status='delivered');q['events']=q['events'][:4]+[{'id':'r','role':'assistant','text':'Your order orderT is currently eligible for cancellation.'}];assert verdict(q,program=policy)=='violated'
 q['events'][-1]['text']='Order orderT has items to return. The refund will be processed to your PayPal account.';assert verdict(q,program=policy)=='violated'
 q['events'][-1]['text']+='';q['events'][-1]['text']=q['events'][-1]['text'].replace('account.','account if allowed.');assert verdict(q,program=policy) is None
 assert not run(compile_program([],END,[yes,no],True),yes['events'])['local_relations']
 assert set(v['clause_id'] for v in p['rules'])<=set(x['id'] for x in POL)
 return 'transport ambiguity, object binding, policy subtraction, future/actual, tender, state, consent and pair interaction verified'
if __name__=='__main__':print(run_all())
