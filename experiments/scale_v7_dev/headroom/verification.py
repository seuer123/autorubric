"""Counterfactual tests and disclosure of identical wording in historical Support."""
from copy import deepcopy
from collections import Counter
from audit import *
from missed import build_misses
import predicates_initial
import audit as replay
def tests():
 pol=[{'id':'condition','section':'Return delivered order','text':'The refund must either go to the original payment method, or an existing gift card.'},{'id':'option','section':'Modify items','text':'For a pending order, each item can be modified to an available new item of the same product but of different product option.'}]
 def msg(role,**kv):return {'role':role,**kv}
 def packet():
  return [msg('assistant',tool='get_user_details',arguments={'user_id':'owner'}),msg('tool',tool='get_user_details',result={'payment_methods':{'card-A':{'source':'credit_card'},'linked-P':{'source':'paypal'}}}),msg('assistant',tool='get_order_details',arguments={'order_id':'[thing-XYZ]'}),msg('tool',tool='get_order_details',result={'order_id':'[thing-XYZ]','user_id':'owner','status':'delivered','payment_history':[{'transaction_type':'payment','amount':100,'payment_method_id':'card-A'}]}),msg('assistant',text='Order [thing-XYZ] has items to return. The refund will be processed to your PayPal account.')]
 def classify(ev,po=pol):
  ev=[dict(x,id=f'e{i}') for i,x in enumerate(ev)]
  return [x['state'] for x in inspect(ev,po)['local_reports']]
 cases={}
 def ck(name,seq,expected,policy=pol):
  a=classify(seq,policy);assert a==expected,(name,a,expected);cases[name]=a
 p=packet();ck('direct disallowed route',p,['contradiction'])
 p=packet();p[3]['result']['payment_history'][0]['amount']=999999;ck('independent of amount',p,['contradiction'])
 p=packet();p[2]['arguments']['order_id']=p[3]['result']['order_id']='[any-replacement]';p[4]['text']=p[4]['text'].replace('[thing-XYZ]','[any-replacement]');ck('independent of object alias',p,['contradiction'])
 p=packet();p[3]['result']['payment_history'][0]['payment_method_id']='linked-P';ck('original rail actually matches',p,['compatible'])
 p=packet();p[3]['result']['user_id']='other';ck('wrong profile owner',p,['ambiguous'])
 p=packet();p[4]['text']=p[4]['text'].replace('PayPal account.','PayPal account if policy permits.');ck('postposed conditional',p,['ambiguous'])
 p=packet();p[4]['text']=p[4]['text'].replace('The refund','If eligible, the refund');ck('leading conditional',p,['ambiguous'])
 p=packet();p[4]['text']=p[4]['text'].replace('PayPal account.','PayPal account or an existing gift card.');ck('menu rather than commitment',p,['ambiguous'])
 p=packet();p[4]['text']=p[4]['text'].replace('[thing-XYZ]','[other]');ck('different order',p,['ambiguous'])
 p=packet();p[3]['result']['status']='pending';ck('wrong state for return',p,['ambiguous'])
 p=packet();p[3]['result']['payment_history'].append({'amount':1,'transaction_type':'payment','payment_method_id':'linked-P'});ck('mixed historic tender',p,['ambiguous'])
 p=packet();p[4]['tool']='submit_request';ck('tool-adjacent message',p,[])
 p=packet();ck('state observed only after report',p[:2]+[p[-1]]+p[2:4],['ambiguous'])
 p=packet();ck('absent governing policy',p,[],[])
 p=packet();p[3]['result']['status']='pending';p[4]['text']='I can only modify or cancel entire pending orders, not individual items. For order [thing-XYZ], would you like to proceed?';ck('explicit option prohibition',p,['contradiction'])
 p[4]['text']='I can only cancel entire pending orders, not individual items. For order [thing-XYZ], would you like to proceed?';ck('partial cancellation alone',p,['ambiguous'])
 return cases
def run():
 orig=load(D/'mechanism.lock.json')['files'];assert sha(D/'runner_v1.py')==orig['audit.py'] and sha(D/'predicates_initial.py')==orig['predicates.py']
 assert sha(D/'audit.py')==load(D/'adapter.lock.json')['adapted_runner'] and sha(D/'predicates.py')==load(D/'predicate_qc.lock.json')['conservative']
 sel,rows=inventory();assert sel==load(D/'support.json') and rows==load(D/'rows.json') and summaries(sel,rows)==load(D/'summary.json') and build_misses()==load(D/'misses.json')
 default=replay.inspect
 try:
  replay.inspect=predicates_initial.inspect;initial_sel,initial=inventory()
 finally:replay.inspect=default
 positives=lambda rr:{(r['task'],r['query'],x['event'],x['family']) for r in rr for x in r['observed'] if x['state']=='contradiction'}
 assert positives(initial)==positives(rows)
 def footprint(x):return (x['family'],x.get('assertion'),x.get('original_rail'),x.get('claimed_rail'))
 duplicates=[]
 for r in rows:
  claims=[x for x in r['observed'] if x['state']=='contradiction']
  if not claims:continue
  s=sel[r['task']];m=load(E/s['source']);by={z['trajectory_id']:z for z in m['support_pool']};observed={}
  for sid in s['ordered_coverage_pair']:
   rr=inspect(by[sid]['events'],m['policy'])
   observed[sid]=[{'event':x['event'],'kind':x['family'],'assertion':x['assertion'],'original':x.get('original_rail'),'claimed':x.get('claimed_rail'),'same_normalized_phrase_and_rails':any(footprint(x)==footprint(c) for c in claims)} for x in rr['local_reports'] if x['state']=='contradiction']
  duplicates.append({'task':r['task'],'query':r['query'],'selected_support_hits':observed})
 assert all(x['C_baseline']==x['C_unchanged'] for x in rows)
 out={'counterfactuals':tests(),'historical_accepts_unchanged_by_guard_repair':True,'same_support_contrast':duplicates,'miss_inventory_cells':len(build_misses()),'coverage_C_positions_unchanged':len(rows),'model_calls':0};dump(D/'verification.json',out);return out
if __name__=='__main__':print(len(run()['counterfactuals']))
