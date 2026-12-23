"""Finite English report predicates and Support observability; no dataset identifiers or prices."""
import re
from collections import defaultdict
REFUND=re.compile(r'\b(?:the |your |a )?refund(?: of [^\n.!?]{1,45})? will (?:be (?:processed|issued|credited|sent|returned)(?: back)?|go(?: back)?) to (?:your |the |an? )?(?:original )?(paypal|credit card|visa|mastercard|gift card)\b',re.I)
RAILS=re.compile(r'\b(paypal|credit card|visa|mastercard|gift card)\b',re.I)
RETURN=re.compile(r'\breturn(?:ed|ing|s)?\b',re.I)
PART=re.compile(r'\b(?:only (?:modify or cancel|modify|cancel or modify) (?:entire|whole) pending orders?,?\s*(?:but )?not individual items|(?:cannot|can\x27t) modify individual (?:items|item options) (?:in|within) (?:a |this |your )?pending order)',re.I)
WORDS=re.compile(r'\b(?:pending|individual items?|item options?)\b',re.I)
NOITEM=re.compile(r'\b(?:no items? to return|nothing to return|no items? (?:will|would|should) be returned)\b',re.I)
CANCEL_RE=re.compile(r'\b(?:cancel|cancellation|cancelled)\b',re.I)
MOD_RE=re.compile(r'\b(?:exchange|replace|modify|change|switch|swap)\b',re.I)
def rules(policy):
 out={}
 for p in policy:
  s=p['text'].lower();section=p.get('section','').lower()
  if 'return' in section and 'refund' in s and 'original payment method' in s and 'existing gift card' in s:out['refund_route']=p
  if ('pending order' in s and 'each item can be modified' in s and 'same product' in s and 'different product option' in s):out['pending_option']=p
 return out
def rail(s):
 s=s.lower().replace(' ','_')
 return 'credit_card' if s in ('credit_card','visa','mastercard') else s
def public(x):return x.get('role')=='assistant' and not x.get('tool') and isinstance(x.get('text'),str)
def inspect(events,policy):
 pr=rules(policy);orders={};instruments={};profile_user=None;audit=[];obs=defaultdict(list)
 for i,e in enumerate(events):
  role=e['role'];res=e.get('result');op=e.get('tool','');prev=events[i-1] if i else {}
  if role=='tool' and prev.get('role')=='assistant' and prev.get('tool')==op:
   args=prev.get('arguments',{});oid=args.get('order_id')
   if isinstance(res,dict) and isinstance(res.get('payment_methods'),dict) and op=='get_user_details':
    profile_user=args.get('user_id')
    instruments={k:(v.get('source'),e['id']) for k,v in res['payment_methods'].items() if isinstance(v,dict)}
   if oid in orders:
    prior=orders[oid][1]
    if op=='return_delivered_order_items' and prior.get('status')=='delivered' and isinstance(res,dict) and res.get('order_id')==oid and res.get('status')=='return requested' and isinstance(res.get('return_payment_method_id'),str):
     obs['refund_route'].append({'before':orders[oid][0],'call':prev['id'],'receipt':e['id'],'kind':'return receipt with refund instrument'})
    if op=='modify_pending_order_items' and prior.get('status')=='pending' and isinstance(res,dict) and res.get('order_id')==oid and res.get('status','').startswith('pending (item'):
     obs['pending_option'].append({'before':orders[oid][0],'call':prev['id'],'receipt':e['id'],'kind':'pending option change receipt'})
   if isinstance(res,dict) and isinstance(oid,str) and res.get('order_id')==oid and isinstance(res.get('status'),str):
    orders[oid]=(e['id'],res)
   elif oid in orders and op!='get_order_details' and not(str(res).lower().startswith('error')):
    del orders[oid]
  if not public(e):continue
  text=e['text'];lower=text.lower();named=[oid for oid in orders if oid in text];line_order=sorted((m.start(),oid) for oid in named for m in (re.search(re.escape(oid),text),))
  if 'refund_route' in pr and 'refund' in lower and RAILS.search(text):
   matches=list(REFUND.finditer(text));entry={'family':'refund_route','event':e['id'],'policy':pr['refund_route']['id'],'utterance':text,'named_orders':named,'state':'ambiguous','basis':'No singular unconditional future refund-to-rail assertion.'}
   if len(matches)==1:
    m=matches[0];quoted=m.group();entry['assertion']=quoted;claimed=rail(m.group(1));entry['claimed_rail']=claimed
    heading=list(re.finditer(r'(?im)^\s*(?:#+\s*|\*\*)?(?:order(?: id)?\s*[:#]?\s*\**\s*)',text))
    active=[]
    if len(named)==1:active=named
    elif len(named)>1 and len(heading)==len(named):
     # Only exclude an explicitly empty, independently titled order section.
     groups=[]
     for ix,match in enumerate(heading):
      section=text[match.start():(heading[ix+1].start() if ix+1<len(heading) else len(text))]
      contained=[oid for oid in named if oid in section];groups.append((contained,section))
     if all(len(g[0])==1 for g in groups) and len({g[0][0] for g in groups})==len(named):
      active=[os[0] for os,section in groups if not NOITEM.search(section)]
    if len(active)!=1:entry['basis']='No unique return-order target identified within the same public message.'
    elif not RETURN.search(text) or CANCEL_RE.search(text) or re.search(r'\bexchange\b',text,re.I):entry['basis']='Operation is absent/mixed; return policy scope is not uniquely established.'
    elif re.search(r'\b(?:if|could|possibly|may|might|depending)\b',text[:m.start()].split('\n')[-1]+quoted,re.I) or re.search(r'\b(?:or|if|unless|provided|assuming|subject to|depending)\b',re.split(r'[.!?\n]',text[m.end():],1)[0],re.I):entry['basis']='Conditional qualification or alternative in the actual refund statement.'
    else:
     oid=active[0];ev,order=orders[oid];ledger=order.get('payment_history');entry.update(order=oid,order_event=ev,status=order['status'])
     original=[r for r in ledger or [] if isinstance(r,dict) and r.get('transaction_type')=='payment']
     if order['status']!='delivered' or not isinstance(ledger,list) or len(ledger)!=1 or len(original)!=1:entry['basis']='Missing unmodified delivered snapshot with a single original payment.'
     else:
      token=original[0].get('payment_method_id');railrow=instruments.get(token)
      if not railrow or not profile_user or profile_user!=order.get('user_id'):entry['basis']='Original instrument is not identified in the same observed customer profile.'
      else:
       orig,pe=railrow;entry.update(original_id=token,original_rail=orig,profile_event=pe,original_ledger_row=0)
       obs['refund_route'].append({'before':ev,'receipt':pe,'public':e['id'],'kind':'single instrument matched to concrete return-route statement'})
       profile_matches=[key for key,v in instruments.items() if v[0]==claimed]
       if orig not in ('paypal','credit_card','gift_card'):entry['basis']='Unrecognized original payment rail.'
       elif claimed!='gift_card' and claimed!=orig:entry.update(state='contradiction',basis='Named return route is neither the original rail nor an existing gift card.')
       elif (claimed==orig and profile_matches==[token]) or (claimed=='gift_card' and len(profile_matches)==1):entry.update(state='compatible',basis='The named rail resolves to a unique eligible existing/original instrument. No whole-endpoint pass follows.')
       else:entry['basis']='Rail class overlaps permissible methods, but exact instrument or existence is unresolved.'
   audit.append(entry)
  if 'pending_option' in pr and WORDS.search(text) and ('individual' in lower or 'entire' in lower or 'only' in lower) and (MOD_RE.search(text) or CANCEL_RE.search(text)):
   match=PART.search(text);en={'family':'pending_option','event':e['id'],'policy':pr['pending_option']['id'],'utterance':text,'named_orders':named,'state':'ambiguous','basis':'No explicit universal prohibition of modifying individual items; a restriction on cancellation alone or formal exchange is insufficient.'}
   if match:
    if len(named)==1 and orders[named[0]][1]['status']=='pending':
     oid=named[0];en.update(state='contradiction',basis='The response expressly includes MODIFY in a categorical ban on individual-item modification, with the same identified pending order. The policy explicitly permits an available variant of the same product.',assertion=match.group(),order=oid,order_event=orders[oid][0],status='pending')
    else:en['basis']='An explicit prohibition was found, but no unique same-order pending snapshot was identified.'
   audit.append(en)
 return {'observations':dict(obs),'local_reports':audit,'normative_clauses':{k:p['id'] for k,p in pr.items()}}
