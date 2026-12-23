from source_io import *
def objkey(a):
    names=[a.get(k) for k in ('user_id','reservation_id','origin','destination')]
    fs=[(x.get('flight_number'),x.get('date')) for x in a.get('flights',[]) if isinstance(x,dict)]
    people=a.get('passengers',[])
    # Generated reservation IDs differ between independently created reservations. The request anchor
    # for creation uses customer, itinerary and passengers only, and never the generated order ID.
    return key([names,fs,people]) if any(names) and (a.get('reservation_id') or fs and people) else None

def money(raw):
    if not isinstance(raw,list) or any(not isinstance(x,dict) or not isinstance(x.get('amount'),(int,float,str)) for x in raw):return None
    try:return str(sum((Decimal(str(x['amount'])) for x in raw),Decimal(0)).normalize().quantize(Decimal('0.01')))
    except ArithmeticError:return None

def profile(role,tr):
    base,_=describe({'events':events(tr)});features=set(base);rows=[]
    previous=None;prior=None
    for i,e in enumerate(tr):
        if e['role']=='user':previous=(i,e['content'] or '',prior)
        if e['role']=='assistant' and e['content']:prior=(i,e['content'])
        for c in json.loads(e['tool_calls'] or '[]'):
            if c['name'] not in WRITE:continue
            a=c['arguments'];next_event=tr[i+1];assert next_event['role']=='tool'
            raw=next_event['content']
            try:d=json.loads(raw)
            except ValueError:d=raw
            accepted=isinstance(d,dict) and bool(d.get('reservation_id') or d.get('certificate_id')) and 'error' not in d
            failed=isinstance(d,str) and bool(re.search(r'^\s*error\b',d,re.I)) or isinstance(d,dict) and bool(d.get('error'))
            status='accepted' if accepted else 'rejected' if failed else 'unresolved'
            fields={}
            if accepted:
                for x in ['cabin','total_baggages','nonfree_baggages','insurance','status']:
                    if x in d and d[x] is not None:fields[x]=d[x]
                pay=d.get('payment_history')
                amount=money(pay)
                if amount is not None:
                    fields['payment_total']=amount
                    fields['payment_method_classes']=sorted({str(x.get('payment_id','')).rsplit('_',1)[0] for x in pay})
            assent=bool(previous and ASSENT.search(previous[1]))
            userterms=[]
            if previous:
                z=previous[1].lower()
                userterms=[n for n,rx in [('amount',r'\$\s*\d'),('payment',r'certificate|gift card|credit card'),('insurance',r'insurance'),('bags',r'baggage|bags?\b')] if re.search(rx,z)]
            why=None
            if failed:
                why='payment_sum' if 'amount does not add up' in raw.lower() else 'object_missing' if 'not found' in raw.lower() else 'other_error'
            features.update(['write:'+c['name'],'process:'+status,'write_after_assent:'+str(assent)])
            if why:features.add('error_kind:'+why)
            for x,v in fields.items():features.add('receipt:'+x+'='+packed(v))
            for x in userterms:features.add('prior_user_term:'+x)
            rows.append(dict(call=f't{i:03}a1',receipt=f't{i+1:03}c',operation=c['name'],request_object=objkey(a),state=status,fields=fields,
                             preceding_user=f't{previous[0]:03}c' if previous else None,previous_assistant_proposal=f't{previous[2][0]:03}c' if previous and previous[2] else None,
                             assent_word=assent,prior_user_term_types=userterms,failure_class=why))
    return {'id':role,'features':sorted(features),'writes':rows}
def comparison(a,b):
    examples=[];cf=[]
    for x in a['writes']:
        for y in b['writes']:
            if x['operation']!=y['operation'] or not x['request_object'] or x['request_object']!=y['request_object']:continue
            if {x['state'],y['state']}=={'accepted','rejected'}:cf.append([x['receipt'],y['receipt']])
            if x['state']==y['state']=='accepted' and x['assent_word'] and y['assent_word']:
                delta=[k for k in x['fields'].keys()&y['fields'].keys() if x['fields'][k]!=y['fields'][k]]
                if delta:examples.append({'count':len(delta),'fields':sorted(delta),'receipt':[x['receipt'],y['receipt']],'user':[x['preceding_user'],y['preceding_user']]})
    best=max(examples,key=lambda e:(e['count'],e['receipt']),default=None)
    fa=set(a['features']);fb=set(b['features']);return {'coverage':[len(fa|fb),len(fa^fb)],'contrast':[int(bool(best)),best['count'] if best else 0,int(bool(cf))],'best_accepted_term_witness':best,'accepted_rejected_witness':cf[0] if cf else None}
def select(t):
    qs=[];des={}
    for n,row in enumerate(role_rows(t)['S'],1):
        role=f'S{n:02}';trace=raw(role,t);ed=events(trace)
        save(HERE/'support'/t/(role+'.json'),{'id':role,'events':ed})
        qs.append({'trajectory_id':role,'events':ed});des[role]=profile(role,trace)
    pairs=[dict(ids=[a,b],**comparison(des[a],des[b])) for a,b in combinations(sorted(des),2)]
    cover=max(pairs,key=lambda x:x['coverage'])
    contrast=max(pairs,key=lambda x:(x['contrast'],x['coverage']))
    rnd=choose('snorkel-airline-'+t,qs)['random']
    return {'task':t,'profiles':des,'pairs':pairs,'random':rnd,'coverage':cover['ids'],'contrast':contrast['ids'],'launch':cover['ids']!=contrast['ids'] and bool(contrast['best_accepted_term_witness']),'witness':contrast['best_accepted_term_witness'],'candidate_failure_contrast':contrast['accepted_rejected_witness']}
if __name__=='__main__':
    seq=('25','0','6','28','36','47');history=[]
    for t in seq:
        r=select(t);history.append(r);print(t,r['coverage'],r['contrast'],r['launch'],r['witness'])
        if r['launch']:break
    save(HERE/'selection.json',{'history':history,'selected_task':t if r['launch'] else None})
    lock('support.lock.json',[HERE/n for n in ('protocol.json','select_support.py','source_io.py','selection.json')]+list((HERE/'support').glob('*/*.json'))+[SRC/'delivery.lock.json',SRC/'pools.json',SRC/'verified_policy.md',SRC/'source.parquet'])
