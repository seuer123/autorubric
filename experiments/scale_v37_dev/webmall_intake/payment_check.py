"""Compare registered checkout arguments in memory only; no sensitive values, tokens, or their hashes are exported."""
from project import *
from privacy import *
import collections
plan={'registration_sha256':dig(H/'registration.lock.json'),'goals':['Webmall_Checkout_Task1','Webmall_EndToEnd_Task1'],'roles':list(REG['roles']),'rule':'Access only the already-published byte span of each registered row. Verify hash. Identify card option and presence/equality of native supplied card number, security code and expiry against visible goal where expressly parsable. Emit only field presence/equality and non-sensitive card-method class, never the actual values or their hashes. A zero-valued simulator order is not external settlement.'}
write(H/'payment_screen.lock.json',plan)
def compare(job):
 role,key=job
 pak=read(H/'visible'/role/(key+'.json'));src=pak['source_binding'];v=REG['roles'][role];a=src['offset'];sz=src['record_bytes']
 b=getrange(v['path'],v['bytes'],a,a+sz-1);assert sh(b)==src['record_sha256']
 fs,e=field_offsets(b,0);get=lambda z:json.loads(b[slice(*fs[z])]);goal=get('task')
 def tag(pattern): 
  z=re.search(pattern,goal,re.I); return z.group(1).strip() if z else None
 expected={'number':tag(r'credit card number:\s*([0-9 -]{12,25})'),'security':tag(r'CVV:\s*([0-9]{3,4})'),'expiry':tag(r'expiry date:\s*([0-9/ -]{4,12})')}
 defs={'number':r'(?:card.*number|credit.*number)','security':r'(?:security.*code|cvv|cvc|card_verification)','expiry':r'(?:expir|valid_through)'}
 checks=[]
 for n,t in enumerate(get('tool_calls'),1):
  op=t.get('tool_name') or '';args=t.get('tool_arguments') or {}
  if not any(v in op for v in ('checkout','place_order','execute_order','process_customer_order')):continue
  selected={k:next((str(value) for param,value in args.items() if re.search(pat,param,re.I) and value),None) for k,pat in defs.items()}
  valid={}
  for k,x in selected.items():
   norm=lambda s:re.sub(r'[^0-9]','',s)
   valid[k]=None if not x or not expected[k] else norm(x)==norm(expected[k])
  mt={k:str(v).lower().replace('-','_').replace(' ','_') for k,v in args.items() if re.search(r'payment.*(?:method|type)|(?:method|type).*payment',k,re.I)}
  anycard=any(v in ('credit_card','credit','card','stripe','creditcard') for v in mt.values())
  checks.append({'address':f'C{n}','operation':op,'supplied_sensitive_fields':{k:v is not None for k,v in selected.items()},'field_equality_to_issued_instruction':valid,'method_field_names':sorted(mt),'method_is_explicit_credit_card':anycard,'recognized_credit_card_parameters_present':all(x is not None for x in selected.values())})
 return role,key,{'query_goal_contains_card_instruction':'pay via credit card' in goal.lower(),'parseable_input_kinds':{k:v is not None for k,v in expected.items()},'native_checkout_attempts':checks,'source_binding':src['record_sha256']}
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:out=list(ex.map(compare,[(r,t) for r in REG['roles'] for t in plan['goals']]))
result={r:{} for r in REG['roles']}
for r,k,v in out:result[r][k]=v
write(H/'payment_check.json',{'screen_lock_sha256':dig(H/'payment_screen.lock.json'),'records':result})
print(result['Q1'])
