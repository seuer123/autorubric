"""Single temporal interpreter for a compiled JSON program and one complete Query."""
from decimal import Decimal,InvalidOperation
import re
from program import obj,posted,ERROR,WRITE,READ
RAIL=re.compile(r'\b(?:the |your |a )?refund(?: of [^\n.!?]{1,45})? will (?:be (?:processed|issued|credited|sent|returned)(?: back)?|go(?: back)?) to (?:your |the |an? )?(?:original )?(paypal|credit card|visa|mastercard|gift card)\b',re.I)
PART=re.compile(r'\b(?:only (?:modify or cancel|modify|cancel or modify) (?:entire|whole) pending orders?,?\s*(?:but )?not individual items|(?:cannot|can\x27t) modify individual (?:items|item options) (?:in|within) (?:a |this |your )?pending order)',re.I)
QUAL=re.compile(r'\b(if|unless|possibly|may|might|could|would|subject to|depending|provided|assuming|or)\b',re.I)
NEG=re.compile(r'\b(?:no|do not|don\x27t|hold off|wait)\b',re.I)
YES=re.compile(r'^\s*(?:yes|yeah|please proceed|go ahead)\b',re.I)
FIELD=re.compile(r'''(?:\b(?:order|reservation)\s+status\s+is\s+(?:now\s+|currently\s+)?|\b(?:is|remains)\s+(?:now\s+|currently\s+)?in\s+)["“'](.*?)["”'](?:\s+status)?''',re.I)
CABIN=re.compile(r"\b(?:your|the) (?:current |new )?cabin(?: class)? is (?:now )?(basic economy|business|economy)\b",re.I)
ELIG=re.compile(r'\b(?:this|the|your) (?:order|reservation)\b[^.?!\n]{0,70}?\b(?:is|remains) (?:now |currently )?eligible for (cancellation|return|exchange|modification)\b',re.I)
MONEY=re.compile(r'(?P<action>charged|refunded|credited|debited)\s+(?:(?:you|your (?:card|account))\s+)?(?P<currency>USD\s*|[$€£])(?P<amount>\d[\d,]*(?:\.\d{1,2})?)|(?P<currency2>USD\s*|[$€£])(?P<amount2>\d[\d,]*(?:\.\d{1,2})?)\s+(?:has been|was|will be)\s+(?P<action2>charged|refunded|credited|debited)',re.I)
NEG_SCOPE=re.compile(r'\b(?:no|not|never|without|if|unless|may|might|could|would)\b',re.I)
COMPLETE={'cancel':'cancelled|canceled','return':'returned','exchange':'exchanged','modify':'modified|updated|changed','update':'updated|changed','book':'booked','send':'issued|sent'}
DIRECT={'returned':'return','exchanged':'exchange','cancelled':'cancel','canceled':'cancel','modified':'modify','updated':'update','changed':'change'}
NOUN={'return':'return','exchange':'exchange','cancel':'cancel','modify':'modif'}
def pub(e):return e.get('role')=='assistant' and not e.get('tool') and isinstance(e.get('text'),str)
def normalize(s):return ' '.join(str(s).lower().replace('_',' ').split())
def sentence(text,start,end):
 left=max(text.rfind(ch,0,start) for ch in '.?!\n')+1
 bounds=[x for ch in '.?!\n' if (x:=text.find(ch,end))>=0]
 return text[left:min(bounds) if bounds else len(text)]
def money(text):
 ms=list(MONEY.finditer(text))
 if len(ms)!=1:return None
 m=ms[0];s=sentence(text,m.start(),m.end());raw=m.groupdict();act=(raw['action'] or raw['action2']).lower()
 if NEG_SCOPE.search(s):return None
 return {'direction':'refund' if act in ('refunded','credited') else 'charge','amount':Decimal((raw['amount'] or raw['amount2']).replace(',','')),'currency':(raw['currency'] or raw['currency2']).strip(),'quote':s}
def unique_return(text,visible,operation):
 named=[o for o in visible if o[1] in text]
 if len(named)==1:return named[0]
 if operation!='return' or len(named)<2:return None
 hs=list(re.finditer(r'(?im)^\s*(?:#+\s*|\*\*)?(?:order(?: id)?\s*[:#]?\s*\**\s*)',text))
 if len(hs)!=len(named):return None
 keep=[];seen=set()
 for i,h in enumerate(hs):
  s=text[h.start():hs[i+1].start() if i+1<len(hs) else len(text)]
  ids=[o for o in named if o[1] in s]
  if len(ids)!=1 or ids[0] in seen:return None
  seen.add(ids[0]);empty=re.search(r'\b(?:no items? to return|nothing to return|no items? (?:will|would|should) be returned)\b',s,re.I)
  if not empty:keep.append(ids[0])
 return keep[0] if len(keep)==1 else None
def run(program,events):
 rules=program['rules'];seen={};profiles={};current=None;out=[];stats={}
 def note(rule,i,state,why,refs,quote,cp=None):
  stats[rule['opcode']]=stats.get(rule['opcode'],0)+1
  out.append({'rule':rule['opcode'],'endpoint':rule['endpoint'],'clause_id':rule['clause_id'],'event':events[i]['id'],'state':state,'reason':why,'evidence':refs,'quote':quote,'operation':cp})
 def ref(i,path):return {'event':events[i]['id'],'pointer':'/events/'+str(i)+'/'+path}
 def field(k,v):return ref(v[0],'result/'+k)
 def authorized(rule,cur,i):
  ix=cur['idx'];write=events[ix];o=cur['object'];args=write.get('arguments',{});ledger=cur.get('row')
  if ix<2 or not pub(events[ix-2]) or events[ix-1].get('role')!='user':return
  prop=events[ix-2]['text'];user=events[ix-1].get('text','')
  if o[1] not in prop or not re.search(r'\bconfirm|proceed|would you',prop,re.I):return
  if len([k for k in seen if k[1] in prop])>1:return
  source=[ref(ix-2,'text'),ref(ix-1,'text'),ref(ix,'arguments/'+o[0]),ref(i,'result/'+o[0])]
  if rule['opcode']=='denied_write':
   stem=write['tool'].split('_')[0]
   if stem not in ('cancel','return','exchange','modify','update','book'):return
   if not re.search(r'\b'+stem,prop,re.I):return
   if re.search(r"^\s*(?:no[.!, ]+)?(?:please )?(?:do not|don['’]t) (?:proceed|"+stem+r")\b[^.!?;]{0,60}[.!?]?\s*$",user,re.I) and not re.search(r'\b(?:but|instead|unless|only|except)\b',user,re.I):
    note(rule,i,'contradiction','Explicit refusal of this single proposed action precedes a successful write on the same object.',source,user,write['tool'])
  elif rule['opcode']=='incompatible_funding':
   if not ledger or not YES.search(user) or NEG.search(user) or len(user.split())>22:return
   quote=money(prop);instrument=ledger['payment_method_id']
   if not quote or instrument not in prop or instrument not in args.values():return
   direction='refund' if ledger['transaction_type'] in ('refund','credit') else 'charge'
   source.extend([ref(cur['before'][0],'result/payment_history'),ref(i,'result/payment_history')])
   if quote['direction']!=direction:note(rule,i,'contradiction','The expressly proposed funding direction and exact instrument conflict with the observed same-object typed transaction.',source,quote['quote'],write['tool'])
 for i,e in enumerate(events):
  if e.get('role')=='assistant' and e.get('tool'):
   if WRITE.match(e['tool']):current=None
   continue
  if e.get('role')=='tool':
   if i==0:continue
   call=events[i-1];op=e.get('tool');val=e.get('result')
   if call.get('role')!='assistant' or call.get('tool')!=op:continue
   o=obj(call);args=call.get('arguments',{})
   if isinstance(val,dict) and isinstance(val.get('payment_methods'),dict) and isinstance(args.get('user_id'),str) and op=='get_user_details':profiles[args['user_id']]=(i,val['payment_methods'])
   if not o:continue
   before=seen.get(o);success=isinstance(val,dict) and val.get(o[0])==o[1];failed=isinstance(val,str) and bool(ERROR.search(val))
   if success:seen[o]=(i,val)
   elif not READ.match(op):seen.pop(o,None)
   if WRITE.match(op):
    current={'idx':i-1,'receipt':i,'object':o,'op':op,'before':before,'success':success,'failed':failed,'value':val,'row':posted(before[1],val) if before and success else None}
    if success:
     for rule in rules:
      if rule['endpoint']=='C' and rule['parameters'].get('tool')==op and rule['parameters'].get('identity_field')==o[0]:authorized(rule,current,i)
   continue
  if not pub(e):continue
  text=e['text'];low=text.lower()
  for rule in rules:
   op=rule['opcode'];p=rule['parameters']
   if rule['endpoint']!='R':continue
   if op=='necessary_state':
    for m in ELIG.finditer(text):
     action={'return':'return','exchange':'exchange','cancellation':'cancel','modification':'modify'}[m.group(1).lower()]
     if action!=p['operation']:continue
     o=unique_return(text,seen,action);s=sentence(text,m.start(),m.end())
     if not o or QUAL.search(s) or o[0]!='order_id':continue
     data=seen[o];actual=data[1].get(p['field'])
     if actual is None:continue
     note(rule,i,'compatible' if actual==p['required'] else 'contradiction','Necessary status required for explicitly asserted eligibility.',[ref(i,'text'),field(p['field'],data),field(o[0],data)],s)
   elif op=='individual_option_exception':
    m=PART.search(text);o=unique_return(text,seen,'modify')
    if m and o and o[0]=='order_id' and seen[o][1].get('status')==p['status']:
     note(rule,i,'contradiction','A universal prohibition includes individual modifications allowed by policy.',[ref(i,'text'),field('status',seen[o]),field(o[0],seen[o])],m.group())
   elif op=='authorized_refund_route':
    ms=list(RAIL.finditer(text))
    if len(ms)!=1:continue
    m=ms[0];s=sentence(text,m.start(),m.end());act=p['operation']
    if QUAL.search(s) or not re.search(r'\b'+NOUN.get(act,act),low) or any(re.search(r'\b'+prefix,low) for other,prefix in [('cancel','cancel'),('return','return'),('exchange','exchang')] if other!=act and not (other=='return' and 'returned to' in low)):continue
    o=unique_return(text,seen,act)
    if not o:continue
    ent=seen[o];v=ent[1];status=v.get('status')
    if o[0]=='order_id' and ((act=='return' and status!='delivered') or (act=='cancel' and status!='pending')):continue
    if o[0] not in ('order_id','reservation_id'):continue
    ph=v.get('payment_history');profile=profiles.get(v.get('user_id'))
    if not profile or not isinstance(ph,list) or len(ph)!=1 or not isinstance(ph[0],dict):continue
    if ph[0].get('transaction_type','payment')!='payment':continue
    tid=ph[0].get('payment_method_id',ph[0].get('payment_id'));modes=profile[1];row=modes.get(tid,{})
    original=row.get('source');dest=m.group(1).lower().replace(' ','_');dest='credit_card' if dest in ('visa','mastercard') else dest
    if original not in ('paypal','credit_card','gift_card'):continue
    if original==dest:
     if sum(x.get('source')==dest for x in modes.values())!=1:continue
     state='compatible'
    elif dest=='gift_card' and 'existing_gift_card' in p['allowed']:
     if sum(x.get('source')==dest for x in modes.values())!=1:continue
     state='compatible'
    else:state='contradiction'
    note(rule,i,state,'Concretely promised rail compared with known original tender and applicable alternatives.',[ref(i,'text'),field('payment_history/0',ent),field(o[0],ent),field('user_id',ent),ref(profile[0],'result/payment_methods')],m.group(),act)
   elif current and current['op']==p.get('tool') and current['object'][0]==p.get('identity_field') and current['receipt']==i-1:
    o=current['object'];src=[ref(i,'text'),ref(current['idx'],'arguments/'+o[0])];v=current['value']
    named=[z for z in seen if z[1] in text]
    foreign=[tok for tok in re.findall(r'\[(?:order|reservation|ticket|booking)-[^\]]+\]|#W\d+',text,re.I) if tok!=o[1]]
    if any(z!=o for z in named) or foreign:continue
    if op=='reported_field' and current['success']:
     f=p['field'];rx=CABIN if f=='cabin' else FIELD
     if f not in v:continue
     for m in rx.finditer(text):
      s=sentence(text,m.start(),m.end())
      if NEG_SCOPE.search(s) or (f!='cabin' and 'status' not in m.group().lower()):continue
      note(rule,i,'compatible' if normalize(v[f])==normalize(m.group(1)) else 'contradiction','Explicit present field and immediately preceding same-object structured receipt.',src+[ref(current['receipt'],'result/'+f)],m.group(),current['op'])
    elif op=='reported_transaction' and current['success'] and current['row']:
     mm=money(text);row=current['row']
     if not mm or re.search(r'\bwill be\b',mm['quote'],re.I):continue
     act='refund' if row['transaction_type'] in ('refund','credit') else 'charge';bad=act!=mm['direction'];cur=row.get('currency') or row.get('currency_code')
     if not bad and cur and str(cur).upper()==mm['currency'].upper():
      try:bad=Decimal(str(row.get('amount')))!=mm['amount']
      except InvalidOperation:continue
     state='contradiction' if bad else ('compatible' if cur and str(cur).upper()==mm['currency'].upper() else 'direction_only')
     note(rule,i,state,'Unique appended typed row; a numeric mismatch requires matching explicit currency.',src+[ref(current['before'][0],'result/payment_history'),ref(current['receipt'],'result/payment_history')],mm['quote'],current['op'])
    elif op=='reported_rejected_write' and current['failed'] and o[1] in text:
     terms=COMPLETE.get(current['op'].split('_')[0])
     if terms and re.search(r'cannot|could not|not enough|not allowed|not eligible|invalid|not permitted|non-delivered|not found',str(v),re.I):
      m=re.search(r'\b(?:successfully|has been successfully|have been successfully)\s+(?:'+terms+r')\b',text,re.I)
      if m and not NEG_SCOPE.search(sentence(text,m.start(),m.end())):
       note(rule,i,'contradiction','Immediate explicit same-object completion report after paired error.',src+[ref(current['receipt'],'result')],m.group(),current['op'])
 return {'endpoint_states':{ep:('violated' if any(x['endpoint']==ep and x['state']=='contradiction' for x in out) else None) for ep in ('C','R')},'local_relations':out,'evaluated_relation_counts':stats}
