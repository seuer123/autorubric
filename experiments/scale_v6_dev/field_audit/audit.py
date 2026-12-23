"""Local source-only field audit; reads only the 18 pinned scoring packets."""
import hashlib,json,re
from collections import Counter
from decimal import Decimal
from pathlib import Path

HERE=Path(__file__).resolve().parent
SRC=HERE.parents[1]/'scale_v3_dev/next_cohort/scoring'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(x):return json.dumps(x,indent=2,ensure_ascii=False,default=str)+'\n'
def amount(x):
    if type(x) not in (int,Decimal):raise ValueError('not a JSON number')
    return Decimal(x)
def cents(x):
    raw=amount(x); rounded=raw.quantize(Decimal('.01'))
    if abs(raw-rounded)>Decimal('0.0000001'):raise ValueError('material sub-cent precision')
    return rounded
def hist_prefix(a,b):
    if not isinstance(a,list) or not isinstance(b,list) or len(b)<len(a):return None
    def eq(x,y):
        if type(x) in (Decimal,int) and type(y) in (Decimal,int):return amount(x)==amount(y)
        if type(x)!=type(y):return False
        if isinstance(x,dict):return set(x)==set(y) and all(eq(v,y[k]) for k,v in x.items())
        if isinstance(x,list):return len(x)==len(y) and all(eq(i,j) for i,j in zip(x,y))
        return x==y
    return list(range(len(a),len(b))) if all(eq(x,y) for x,y in zip(a,b)) else None
READ={'find_user_id_by_name_zip','find_user_id_by_email','get_user_details','get_order_details','get_reservation_details','get_product_details','get_flight_status','list_all_airports','list_all_product_types','search_direct_flight','search_onestop_flight','think','calculate','transfer_to_human_agents'}
RULES={'cancel_pending_order':['p035','p037','p039'],'return_delivered_order_items':['p065','p067','p069','p071'],'exchange_delivered_order_items':['p075','p077','p079','p081'],'modify_user_address':['p003','p011'],'modify_pending_order_address':['p043','p045'],'modify_pending_order_items':['p057','p059','p061'],'cancel_reservation':['p056','p058','p060','p062'],'update_reservation_flights':['p044','p046','p052'],'update_reservation_passengers':['p050'],'update_reservation_baggages':['p036','p048'],'send_certificate':['p066','p068','p070']}
MONEY=re.compile(r'(?<![\w.])(?:(?P<leading>[+-])?(?P<sym>USD\s*\$?|CAD\s*\$?|AUD\s*\$?|EUR\s*|GBP\s*|[$€£])\s*(?P<a>[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?:\s+(?P<iso>USD|CAD|AUD|EUR|GBP)\b)?|(?P<b>[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s+(?P<word>dollars?|USD|CAD|AUD|EUR|GBP)\b)',re.I)
def currency(symbol):
    return {'EUR':'EUR','GBP':'GBP','€':'EUR','£':'GBP','USD':'USD','CAD':'CAD','AUD':'AUD'}.get(symbol.upper().strip().rstrip('$').strip())
def quoted(e,path):
    if 'tool' in e or e['role'] not in ('assistant','user'):return []
    s=e.get('text','');rows=[]
    for m in MONEY.finditer(s):
        unit=(m['sym'] or m['word']).strip()
        prefix=currency(unit)
        trailing=(m['iso'] or '').upper() or None
        if prefix and trailing and trailing!=prefix:
            iso=None
        else:
            iso=trailing or prefix
        raw=m['a'] or m['b']
        if m['leading'] and raw[0] in '+-': continue
        raw=(m['leading'] or '')+raw
        rows.append(dict(event=e['id'],role=e['role'],path=path+'/text',start=m.start(),end=m.end(),literal=m[0],amount=str(Decimal(raw.replace(',',''))),currency_marker=unit,currency_iso=iso,line=s[s.rfind('\n',0,m.start())+1:s.find('\n',m.end()) if '\n' in s[m.end():] else len(s)],meaning='literal only; role/polarity/object unresolved unless a reviewed link cites it'))
    return rows

def item_count(items):return Counter(i['item_id'] for i in items)
def typed_direction(entry):
    t=entry.get('transaction_type');a=cents(entry['amount'])
    if a<0 or t not in ('payment','refund'):return None
    return 'zero' if a==0 else ('credit' if t=='refund' else 'debit')

def airline_fares(old,new):
    assert len(old['passengers'])>0
    if (old['passengers']!=new['passengers'] or any(old[k]!=new[k] for k in ('insurance','total_baggages','nonfree_baggages','origin','destination','flight_type'))):return None
    def each(flights):
        if not flights or any(f.get('price') is None or cents(f['price'])<0 for f in flights):return None
        return sum(cents(f['price']) for f in flights)
    before,after=each(old['flights']),each(new['flights'])
    if before is None or after is None:return None
    return {'old_fare_per_traveler':str(before),'new_fare_per_traveler':str(after),'travelers':len(old['passengers']),'expected_signed_delta':str((after-before)*len(old['passengers']))}
def reversal(old_rows,added):
    if not old_rows or not added:return False
    def key(row):
        return (row.get('payment_id'),cents(row['amount']))
    if any(not x.get('payment_id') or cents(x['amount'])<=0 for x in old_rows) or any(not x.get('payment_id') or cents(x['amount'])>=0 for x in added):return False
    return Counter(key(x) for x in old_rows)==Counter((x['payment_id'],-cents(x['amount'])) for x in added)

def object_key(tool,a):
    k='reservation_id' if ('reservation' in tool) else 'user_id' if tool in ('modify_user_address','send_certificate','get_user_details') else 'order_id'
    return k,a.get(k)
def field_diffs(old,new,keys):
    return {k:{'before':old[k] if old and k in old else None,'after':new[k]} for k in keys if k in new and (not old or old.get(k)!=new[k])}
def effect(tool,a,after,before,evpath,callpath):
    field,key=object_key(tool,a)
    obj={'type':field,'id':key,'write_path':callpath+'/arguments/'+field}
    out={'tool':tool,'object':obj,'receipt_path':evpath+'/result','rules':RULES[tool],'prior_path':None,'evidence':'unknown','new_ledger':None,'movement_basis':None,'comparisons':{}}
    if isinstance(after,str):
        if after.startswith('Error:'):
            out.update(evidence='rejected attempt; no positive state evidence',error=after)
        elif tool=='send_certificate':
            m=re.fullmatch(r'Certificate (\S+) added to user (\S+) with amount (\d+(?:\.\d+)?)\.',after)
            if m and m[2]==key and Decimal(m[3])==cents(a['amount']):
                out.update(evidence='matching explicit issuance receipt',certificate={'id':m[1],'face_amount':m[3],'currency_iso':None,'instrument':'certificate; no cash payment or refund proven'})
        return out
    if not isinstance(after,dict) or key is None or after.get(field)!=key:
        out['evidence']='receipt object identifier absent or differs; no same-object inference';return out
    obj['receipt_id_path']=evpath+'/result/'+field
    old,base=before if before else (None,None)
    if old and (old.get(field)!=key or not after.get('user_id') or after.get('user_id')!=old.get('user_id')):old,base=None,None
    out.update(evidence='same-object receipt; occurrence of field transition requires baseline',prior_path=base)
    out['comparisons']=field_diffs(old,after,['status','cabin','total_baggages','nonfree_baggages','address','cancel_reason','return_items','return_payment_method_id','passengers','flights','items'])
    if old is None or 'payment_history' not in old or 'payment_history' not in after:
        out['movement_basis']='no complete same-object ledger baseline';return out
    prev,cur=old['payment_history'],after['payment_history']
    indices=hist_prefix(prev,cur)
    if indices is None:
        out['movement_basis']='history changed or reordered; no attributable append';return out
    out['new_ledger']=[];out['evidence']='matched object and ordered same-entity ledger prefix'
    out['movement_basis']='new receipt rows only; external bank settlement and ISO currency are unobserved'
    out['ledger_prefix_length']=len(prev)
    fares=airline_fares(old,after) if tool=='update_reservation_flights' else None
    if fares:out['fare_check']=fares
    reverse=(tool=='cancel_reservation' and after.get('status')=='cancelled' and reversal(prev,[cur[i] for i in indices]))
    if tool=='return_delivered_order_items':
        wanted=a.get('item_ids',[]); prior=old.get('items',[])
        amount_counts=Counter(wanted)
        selected=[i for i in prior if i['item_id'] in amount_counts]
        if (wanted and all(v==1 for v in amount_counts.values()) and item_count(selected)==amount_counts==Counter(after.get('return_items',[])) and after.get('status')=='return requested' and after.get('return_payment_method_id')==a.get('payment_method_id')):
            out['return_request']={'count':len(wanted),'item_ids':wanted,'original_item_price_sum':str(sum(cents(i['price']) for i in selected)),'tender':a.get('payment_method_id'),'meaning':'selected item value and refund route; no settlement inference'}
    if tool=='modify_pending_order_items':
        oi,ni=a.get('item_ids',[]),a.get('new_item_ids',[])
        olditems,newitems=old.get('items',[]),after.get('items',[])
        if oi and len(oi)==len(ni) and len(set(oi))==len(oi) and len(set(ni))==len(ni) and all(item_count(olditems)[k]==1 for k in oi) and all(item_count(newitems)[k]==1 for k in ni) and item_count(olditems)-Counter(oi)==item_count(newitems)-Counter(ni):
            delta=sum(cents(i['price']) for i in newitems)-sum(cents(i['price']) for i in olditems)
            out['item_check']={'selected_old_ids':oi,'selected_new_ids':ni,'quantity':len(oi),'basket_signed_price_delta':str(delta)}
    for i in indices:
        row=cur[i]
        raw=cents(row['amount']);tender=row.get('payment_method_id',row.get('payment_id'))
        dirn=typed_direction(row);basis='explicit retail transaction_type' if dirn else None
        if fares and len(indices)==1 and tender==a.get('payment_id') and raw==Decimal(fares['expected_signed_delta']):
            dirn='debit' if raw>0 else 'credit' if raw<0 else 'zero';basis='separately recomputed same-passenger pre/post fare change on same tender'
        if reverse:
            dirn='credit';basis='p062 cancellation refund and bijective equal/opposite original-tender entries, preserving multiplicity'
        out['new_ledger'].append({'row_path':evpath+'/result/payment_history/'+str(i),'amount_raw':str(row['amount']),'amount_absolute_cents_precision':str(abs(raw)),'typed_as':row.get('transaction_type'),'direction_customer':dirn,'direction_evidence':basis,'tender':tender,'currency_iso':None})
    return out

def inspect(q,domain,ix):
    base='/queries/'+str(ix)+'/events/'
    ev=q['events'];memory={};amounts=[];calls=[];writes=[];public_inputs=[]
    for i,e in enumerate(ev):
        path=base+str(i)
        amounts.extend(quoted(e,path))
        if e['role']=='user' and e.get('text'):public_inputs.append({'event':e['id'],'path':path+'/text','interpretation':'user message; not automatically assent'})
        if e['role']=='tool':
            assert i>0 and ev[i-1]['role']=='assistant' and ev[i-1].get('tool')==e['tool'];continue
        if 'tool' not in e:continue
        tool=e['tool'];a=e['arguments'];rr=ev[i+1]
        assert e['role']=='assistant' and rr['role']=='tool' and rr['tool']==tool and 'result' in rr
        result=rr['result'];rp=base+str(i+1)
        assert tool in READ or tool in RULES,tool
        calls.append([e['id'],tool,rr['id'],'operation' if tool in RULES else 'read/control'])
        field,k=object_key(tool,a)
        if tool in RULES:
            w=effect(tool,a,result,memory.get((field,k)),rp,path)
            w.update(call_event=e['id'],receipt_event=rr['id'],arguments=a);writes.append(w)
            if k:
                memory.pop((field,k),None)
            else:
                # An unidentified write could touch any object of the same type.
                memory={pair:v for pair,v in memory.items() if pair[0]!=field}
        if tool in {'get_order_details','get_reservation_details'}|set(RULES) and k and isinstance(result,dict) and result.get(field)==k:
            memory[(field,k)]=(result,rp+'/result')
    return {'query_id':q['trajectory_id'],'domain':domain,'query_index':ix,'events':len(ev),'tool_pairs':calls,'public_amounts':amounts,'customer_turns':public_inputs,'write_receipts':writes,'reviewed_links':[],'endpoint':{'C':'not_applicable' if not writes else None,'R':None},'endpoint_basis':{'C':'closed inventory: every action is a paired read/control, zero business mutations' if not writes else None,'R':None}}

def main():
    from links import assess
    plan=json.loads((HERE/'plan.json').read_text());assert sha(HERE/'plan.json')==json.loads((HERE/'plan.lock.json').read_text())['plan_sha256']
    tasks=[]
    for name,h in plan['sources'].items():
        p=SRC/name;assert sha(p)==h
        d=json.loads(p.read_text(),parse_float=Decimal); qs=[]
        for ix,q in enumerate(d['queries']):
            row=inspect(q,d['domain'],ix);assess(q,row);qs.append(row)
        assert len(qs)==2
        used=set(sum((w['rules'] for q in qs for w in q['write_receipts']),[]))|set(sum(d['endpoint_policy_sources'].values(),[]))
        if d['domain']=='airline':used|={'p036','p052','p062'}
        else:used|={'p039','p067','p069','p071'}
        policy=[{'id':v['id'],'source':'/policy/'+str(i)+'/text','text':v['text']} for i,v in enumerate(d['policy']) if v['id'] in used]
        assert {p['id'] for p in policy}==used
        tasks.append({'task':d['task_id'],'file':name,'source_sha256':h,'endpoint_policy_sources':d['endpoint_policy_sources'],'policy':policy,'queries':qs})
    assert len(tasks)==18 and len({q['query_id'] for t in tasks for q in t['queries']})==36
    return tasks
if __name__=='__main__':
    (HERE/'fields.json').write_text(dump(main()))
