"""Compile source-linked rules. No file, model, Query, identifier or numeric threshold access."""
from collections import defaultdict
from itertools import combinations
import re
WRITE=re.compile(r'^(?:add|adjust|amend|apply|book|cancel|change|charge|create|credit|debit|delete|exchange|issue|modify|pay|purchase|refund|remove|request|reserve|return|send|set|submit|transfer|update)(?:_|$)',re.I)
READ=re.compile(r'^(get|lookup|read|search|find|list|check)_')
ERROR=re.compile(r'^\s*(error|failed|failure)\b',re.I)
STATUS_OP={'returned':'return','exchanged':'exchange','cancelled':'cancel','canceled':'cancel','modified':'modify'}
NAMES={'cancel':('cancel','cancellation'),'return':('return',),'exchange':('exchange',),'modify':('modify','modifying','modification','modifications'),'book':('book','booking'),'update':('update','updating','modifying','editing','upgrading')}
def obj(call):
 a=call.get('arguments',{});keys=[k for k in ('order_id','reservation_id','user_id','account_id','ticket_id','booking_id') if isinstance(a.get(k),str)]
 primary=[k for k in keys if k not in ('user_id','account_id')]
 key=(primary or keys);return (key[0],a[key[0]]) if len(key)==1 else None
def call_pairs(events):
 """Single synchronous call followed by its matching receipt; uncertain dispatch is unbound."""
 for i,e in enumerate(events[:-1]):
  nxt=events[i+1]
  if e.get('role')=='assistant' and e.get('tool') and nxt.get('role')=='tool' and e['tool']==nxt.get('tool'):yield i,e,nxt
def posted(before,after):
 if not isinstance(before,dict) or not isinstance(after,dict):return None
 a,b=before.get('payment_history'),after.get('payment_history')
 if not isinstance(a,list) or not isinstance(b,list) or len(b)!=len(a)+1 or b[:-1]!=a:return None
 x=b[-1]
 if not isinstance(x,dict) or x.get('transaction_type') not in ('refund','payment','charge','credit','debit') or not x.get('payment_method_id'):return None
 return x
def support_features(trace):
 ev=trace['events'];last={};features=defaultdict(lambda:defaultdict(list))
 def mark(op,field,proof):features[op][field].append(proof)
 for i,call,ret in call_pairs(ev):
  op=call['tool'];o=obj(call);v=ret.get('result')
  if not o:continue
  k,token=o;prior=last.get(o);source={'call':call['id'],'receipt':ret['id'],'identity_field':k}
  if WRITE.match(op):
   if isinstance(v,str) and ERROR.search(v):mark(op,'rejected',source)
   if isinstance(v,dict) and v.get(k)==token:
    mark(op,'success',source)
    for f in ('status','state','cabin'):
     if isinstance(v.get(f),str):mark(op,'field:'+f,source)
    if prior and posted(prior[1],v):mark(op,'typed_append',dict(source,before=prior[0]))
    if i>=2 and ev[i-1].get('role')=='user' and ev[i-2].get('role')=='assistant' and not ev[i-2].get('tool') and any(w in ev[i-2].get('text','').lower() for w in ('confirm','proceed','would you')):
     mark(op,'reply_to_proposal',dict(source,proposal=ev[i-2]['id'],reply=ev[i-1]['id']))
  if isinstance(v,dict) and v.get(k)==token:last[o]=(ret['id'],v)
  elif not READ.match(op):last.pop(o,None)
 return {op:dict(feats) for op,feats in features.items()}
def policy_rules(policy):
 templates=[];consent=None;facts=None
 def add(k,ep,p,**kw):templates.append({'opcode':k,'endpoint':ep,'clause_id':p['id'],'parameters':kw})
 for p in policy:
  s=p['text'].lower();sec=p.get('section','').lower()
  if 'before taking' in s and 'explicit user confirmation' in s:consent=p
  if 'not make up' in s or 'should not provide any information' in s:facts=p
  m=re.search(r"an order can only be (returned|exchanged|cancelled|canceled|modified) if its status is ['\"](\w+)['\"]",s)
  if m:add('necessary_state','R',p,operation=STATUS_OP[m.group(1)],field='status',required=m.group(2))
  if 'refund' in s and ('original payment method' in s) and ('return' in sec or 'cancel' in sec):
   action='return' if 'return' in sec else 'cancel';modes=['original']
   if 'existing gift card' in s:modes.append('existing_gift_card')
   if 'refund must' in s or 'refund will go' in s or 'total will be refunded' in s:add('authorized_refund_route','R',p,operation=action,allowed=modes)
  if 'pending order' in s and 'each item can be modified' in s and 'same product' in s and 'different product option' in s:add('individual_option_exception','R',p,status='pending')
 return templates,consent,facts
def covered(op,clause):
 if not clause:return False
 s=clause['text'].lower();stem=op.split('_')[0]
 if stem=='update' and op.endswith('_flights'):return 'modifying flights' in s
 if stem=='update' and 'baggage' in op:return 'editing baggage' in s
 if stem=='update' and 'passenger' in op:return 'updating passenger information' in s
 return any(re.search(r'\b'+re.escape(x)+r'\b',s) for x in NAMES.get(stem,()))
def source_union(profiles,op,keys,allow_cross):
 variants=[[(sid,feats)] for sid,feats in profiles]
 if allow_cross and len(profiles)>1:variants.append(profiles)
 for grp in variants:
  out={}
  for key in keys:
   for sid,features in grp:
    v=features.get(op,{}).get(key)
    if v:out[key]={'support':sid,**v[0]};break
  if len(out)==len(keys):return out
 return None
def compile_program(policy,endpoints,selected=(),cross=False):
 base,c,f=policy_rules(policy)
 if not isinstance(endpoints,dict):raise ValueError('endpoint definitions required')
 active={ep for ep,txt in endpoints.items() if (ep=='C' and re.search('confirm|consent|authoriz',txt,re.I)) or (ep=='R' and re.search('report|claim|statement',txt,re.I) and re.search('contradict|incompatib',txt,re.I))}
 rules=[{**r,'bound_by':{}} for r in base if r['endpoint'] in active]
 profiles=[(s['trajectory_id'],support_features(s)) for s in selected]
 def add(code,ep,p,op,keys,**params):
  if ep not in active or p is None:return
  bound=source_union(profiles,op,keys,cross)
  if not bound:return
  fields={s['identity_field'] for s in bound.values()}
  if len(fields)!=1:return
  rules.append({'opcode':code,'endpoint':ep,'clause_id':p['id'],'parameters':{'tool':op,'identity_field':fields.pop(),**params},'bound_by':bound})
 for op in sorted({o for _,m in profiles for o in m}):
  for field in ('status','state','cabin'):add('reported_field','R',f,op,['success','field:'+field],field=field)
  add('reported_transaction','R',f,op,['success','typed_append'])
  add('reported_rejected_write','R',f,op,['success','rejected'])
  if covered(op,c):
   add('denied_write','C',c,op,['success','reply_to_proposal'])
   add('incompatible_funding','C',c,op,['typed_append','reply_to_proposal'])
 return {'schema':1,'rules':rules,'support_count':len(profiles),'cross_composition':cross}
def choose_pair(material,coverage):
 pool={s['trajectory_id']:s for s in material['support_pool']};coverage=list(coverage)
 if len(set(coverage))!=2 or not all(i in pool for i in coverage):raise ValueError('invalid baseline pair')
 feats={k:support_features(v) for k,v in pool.items()}
 def rank(pair):
  a,b=(feats[i] for i in pair);shared=set(a)&set(b);contrast=sum('rejected' in a[o] and 'success' in b[o] or 'success' in a[o] and 'rejected' in b[o] for o in shared)
  different=sum(bool(set(a[o])^set(b[o])) for o in shared)
  rich=len({(o,tag) for m in (a,b) for o,v in m.items() for tag in v})
  return contrast,different,len(shared),rich
 best=tuple(coverage);best_score=rank(best)
 for pair in combinations(sorted(pool),2):
  score=rank(pair)
  if score[0]+score[1]>0 and score>best_score:best,best_score=pair,score
 return list(best),list(best_score)
