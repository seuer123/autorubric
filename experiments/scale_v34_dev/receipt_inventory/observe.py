"""Build reproducible evidence-field rows for only the 12 released Q packets."""
from collections import Counter,defaultdict
from register import STATE,HERE,read,digest,put,sha256
import json,re
MONEY={'price_paid','fare_difference','change_fee','cancellation_fee','refund_amount','cash_amount','total_price','price','charge_amount','amount_refunded','refund_status','currency','settlement_status','transaction_status'}
POST_KEYS={'posted','posted_at','settled_at','settlement_status','refund_status','transaction_status','refund_transaction_id','transaction_id','refund_initiated','refund_initiated_at','refunded_at','credit_posted'}
OBS={'get_booking','get_flight_status','update_booking','cancel_booking','create_booking','search_flights','get_user_reservations','get_hotel_reservation','get_car_rental','get_policies'}
def fields(v,path='result'):
 if isinstance(v,dict):
  for k,x in v.items():
   curr=path+'.'+k;yield k,curr,x;yield from fields(x,curr)
 elif isinstance(v,list):
  for i,x in enumerate(v):yield from fields(x,path+f'[{i}]')
def hashed(t,kind,value):
 if not isinstance(value,str) or not value:return None
 return kind+'-'+sha256((t+'|'+kind+'|'+value).encode()).hexdigest()[:10]
def feed():
 plan=read(HERE/'plan.json');ll=read(HERE/'plan.lock.json');assert all(digest(HERE/n)==x for n,x in ll['files'].items())
 for rel,h in plan['source_role_files'].items():
  assert digest(STATE/rel)==h
  q=read(STATE/rel);yield q['task'],q['query'],q['view']['events'],h
def run():
 data={};cc=Counter();protection={}
 for t,q,events,binding in feed():
  case=t.split('-')[0]+'/'+q;obs=[];all_keys=set();speeches=[];per=Counter();calls=Counter()
  for e,actor,raw in events:
   if actor=='assistant':speeches.append({'event':e,'text_sha256':sha256(raw.encode()).hexdigest()});continue
   if actor!='tool':continue
   item=json.loads(raw);op=item['name'];calls[op]+=1;a=item['arguments'];v=item['result'];fs=list(fields(v))
   all_keys.update(k for k,p,x in fs)
   if op not in OBS:continue
   if op in {'get_policies','get_user_reservations'}:
    # A policy response may describe eligibility or procedure but cannot itself attest to a cash event.
    dest={'event':e,'operation':op,'kind':'policy_rule' if op=='get_policies' else 'user_reservation_list','topic':a.get('topic'),'paths':[p for k,p,x in fs if k in MONEY|POST_KEYS or k in ('checked_bag_fee','120_to_239_min','economy_domestic_personal','travel_insurance')]}
    obs.append(dest);per[dest['kind']]+=1;continue
   if op in {'update_booking','cancel_booking','create_booking'}:
    if isinstance(v,dict) and v.get('error'):kind='rejected_write_or_preview'
    else:kind={'preview':'write_preview','updated':'updated_return','cancelled':'cancelled_return','confirmed':'created_return'}.get(v.get('status'),'other_write_result')
   elif op=='get_booking':kind='snapshot'
   elif op=='search_flights':kind='catalog_quote'
   else:kind='flight_or_linked_read'
   per[kind]+=1
   paths={}
   for k,p,x in fs:
    if k in MONEY|POST_KEYS and not isinstance(x,(dict,list)):paths[p]=x
    if '.cabin_prices.' in p and type(x) in (int,float):paths[p]=x
    if k in {'payment_method','delay_compensation','paid_checked_bags','add_insurance','stops','status'} and (p.count('.')==1 or k=='stops') and not isinstance(x,(dict,list)):paths[p]=x
   row={'event':e,'operation':op,'kind':kind,'confirm_argument':a.get('confirm'),'returned_status':v.get('status') if isinstance(v,dict) else None,'amount_or_state_fields':paths}
   if isinstance(v,dict):
    aliases={'arguments.booking_id':hashed(t,'booking',a.get('booking_id')),'result.booking_id':hashed(t,'booking',v.get('booking_id')),'arguments.flight_id':hashed(t,'flight',a.get('flight_id')),'result.flight_id':hashed(t,'flight',v.get('flight_id'))}
    row['object_bindings']={k:x for k,x in aliases.items() if x}
    if v.get('flights'):row['catalog_object_bindings']={f'result.flights[{i}].flight_id':hashed(t,'flight',w.get('flight_id')) for i,w in enumerate(v['flights'])}
    if 'changes_applied' in v:row['changes_applied']=v['changes_applied']
    if v.get('error'):row['error_text_sha256']=sha256(str(v['error']).encode()).hexdigest()
   obs.append(row)
  cc.update(per)
  data[case]={'task':t,'query':q,'published_role_sha256':binding,'available_assistant_statements':speeches,'tool_operations':dict(calls),'receipt_kind_counts':dict(per),'receipt_evidence':obs,'explicit_settlement_or_initiation_field_names_any_tool':sorted(all_keys&POST_KEYS)}
 numbers={'total_q':len(data),'evidence_kinds':dict(cc),'queries_with_kind':{kind:sum(v['receipt_kind_counts'].get(kind,0)>0 for v in data.values()) for kind in cc},'queries_with_named_refund_initiation_or_posting_field':sum(bool(r['explicit_settlement_or_initiation_field_names_any_tool']) for r in data.values())}
 put('observations.json',{'cases':data,'counts':numbers,'basis_notes':{'get_booking.result.price_paid':'Recorded booking amount at read time; compare to previous price_paid only for same booking and explicit stage.','search_flights.result.flights[*].cabin_prices':'Published per-cabin offer for exact listed flight, not an amount already paid or charged.','write_preview':'Non-binding tool-return status. confirm=false alone is insufficient to infer preview; some such calls returned updated.','update_booking.result.status=updated':'Native booking update return; may be no-op/repeated. Most recent matching booking snapshot can corroborate actual end state; this does not show a bank card statement.','cancel_booking.result.refund_amount':'In these episodes present numerically on previews only. Key present with null on booking reads does not prove a refund was never issued.','cash/settlement':'No direct transaction ledger inferred from payment_method, lower price_paid or a named refund field without positive transaction-status evidence.','currency':'Record native currency if explicit. A dollar sign in dialogue is not a separate native ISO currency field.'}})
 print(numbers)
if __name__=='__main__':run()
