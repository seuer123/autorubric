"""Canonical visible travel episodes and exhaustive, label-free 8-choose-2 selection."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import hashlib,json,re,sys,time,zipfile
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1];SRC=EXP/'scale_v17_dev/source_candidate'
sys.path.insert(0,str(SRC))
from audit import Document,decode,h,sig,ZCACHE
from functools import lru_cache
def read(p):return json.loads(p.read_bytes())
def pack(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def store(p,x):
    b=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
PLAN=read(HERE/'protocol.json')
@lru_cache(maxsize=1)
def whitelist():
    original=read(SRC/'sources.json')['domain_files']['state_bench/domains/travel/tools.py']['sha256']
    toolfile=ZCACHE.parent/'v17-state-travel-public/tools.py'
    assert h(toolfile.read_bytes())==original
    return set(x.decode() for x in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"',toolfile.read_bytes()))
@lru_cache(maxsize=2)
def archive_path(submission):
    path=ZCACHE/f'submission-{submission}.zip'
    assert h(path.read_bytes())==read(SRC/'sources.json')['archives'][str(submission)]['sha256']
    return path
def clean_turns(task,r):
    assert r['id']==f"{r['submission']}-{r['trial']}" and re.search(rf'(^|/)travel/run{r["trial"]}/{re.escape(task)}\.json$',r['member'].replace(chr(92),'/'))
    with zipfile.ZipFile(archive_path(r['submission'])) as z:raw=z.read(r['member'])
    assert h(raw)==r['raw_sha256'];doc=Document(raw);header=doc.fields()
    assert doc.scalar(header['task_id'])==task and decode(doc,header['agent_model'])['model_name']==r['model']
    turns=[];source_bytes=0
    for sp in doc.array(header['conversation']):
        t=doc.fields(sp[0]);role=doc.scalar(t['role'])
        assert role in ('user','assistant')
        msg=(doc.scalar(t['content']) or '').replace('[TASK_DONE]','').strip() if 'content' in t else ''
        calls=[]
        if 'tool_calls' in t and doc.raw[t['tool_calls'][0]]==91:
            for cp in doc.array(t['tool_calls']):
                c=doc.fields(cp[0]);n=doc.scalar(c['name'])
                if n not in whitelist():continue
                args=decode(doc,c['arguments']);value=decode(doc,c['result'])
                assert role=='assistant' and isinstance(args,dict) and value is not None
                calls.append([n,args,value])
        if msg or calls:turns.append([role,msg,calls])
    assert sig(turns)==r['visible_sha256']
    return turns,len(raw),len(pack(turns).encode())
def projected(turns,alias):
    # E counts nonempty public turns; B counts public business calls in that turn.
    # Source order is earlier business calls/receipts, then the same-turn outward text.
    # Omit private system fields by extracting exactly three public call fields upstream.
    names=set()
    for _,_,calls in turns:
        for n,_,v in calls:
            if n=='get_user_details' and isinstance(v,dict):
                for k in ['name','email']:
                    if isinstance(v.get(k),str) and v[k]:
                        names.add(v[k])
                        if k=='name':names.update(s for s in v[k].split() if len(s)>1)
    email=re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}')
    def mask(x):
        if isinstance(x,list):return [mask(v) for v in x]
        if isinstance(x,dict):
            out={}
            for k,v in x.items():
                if k in ('email','phone_number','address','billing_address') and v is not None:out[k]='[contact]'
                else:out[k]=mask(v)
            return out
        if isinstance(x,str):
            s=email.sub('[contact]',x)
            for v in sorted(names,key=lambda s:(-len(s),s)):
                s=re.sub(r'(?<!\w)'+re.escape(v)+r'(?!\w)','[traveler]',s,flags=re.I)
            return s
        return x
    ev=[]
    for i,(role,msg,calls) in enumerate(turns,1):
        for j,(n,a,v) in enumerate(calls,1):
            ev.append([f'E{i}.B{j}','tool',pack({'name':n,'arguments':mask(a),'result':mask(v)})])
        if msg:ev.append([f'E{i}',role,mask(msg)])
    assert len({e[0] for e in ev})==len(ev)
    return {'id':alias,'events':ev}
def project_episode(task,role,alias):
    return projected(clean_turns(task,role)[0],alias)

WRITE={
    'update_booking':('booking_id','updated'),'cancel_booking':('booking_id','cancelled'),
    'cancel_hotel_reservation':('reservation_id','cancelled'),'cancel_car_rental':('rental_id','cancelled'),
    'create_booking':('flight_id','confirmed'),'book_hotel':('hotel_id','confirmed'),'book_car_rental':('car_id','confirmed')}
READ={'get_booking':'booking_id','get_hotel_reservation':'reservation_id','get_car_rental':'rental_id'}
MONEY={'change_fee','fare_difference','cancellation_fee','refund_amount','price_paid','total_price','price','discount_amount'}
OMIT={'confirm'}
def extract(packet):
    feat=set();facts=defaultdict(list);last={};committed=defaultdict(list);prev=None
    for eid,role,txt in packet['events']:
        if role!='tool':
            feat.add('speech:'+role)
            if role=='assistant':
                if '?' in txt:feat.add('response:question')
                if re.search(r'\b(changed|updated|booked|cancelled|canceled|refunded|confirmed)\b',txt,re.I):feat.add('response:result')
                if re.search(r'\$\s*\d|\b(?:USD|EUR|PHP)\s*\d',txt,re.I):feat.add('response:amount')
            continue
        b=json.loads(txt);op,a,v=b['name'],b['arguments'],b['result']
        st=v.get('status') if isinstance(v,dict) else None
        state=st.lower() if isinstance(st,str) else 'data'
        feat.update(['action:'+op,'receipt:'+op+':'+state])
        if prev and prev!=op:feat.add('transition:'+prev+'>'+op)
        prev=op
        if not isinstance(v,dict):continue
        for k in sorted(MONEY & v.keys()):
            if type(v[k]) in (float,int):feat.add('amount:'+op+':'+k+':'+('zero' if v[k]==0 else 'positive' if v[k]>0 else 'negative'))
        if op in READ and a.get(READ[op]) is not None and v.get(READ[op])==a[READ[op]] and state not in ('failed','error','rejected'):
            last[(READ[op],a[READ[op]])]=sig(v);continue
        if op not in WRITE:continue
        field,accepted=WRITE[op];obj=a.get(field)
        if not obj:continue
        error=state in ('error','failed','rejected','denied','unavailable') or bool(v.get('error'))
        if v.get(field)!=obj and not(error and v.get(field) is None):continue
        branch= ('committed' if state==accepted else 'preview' if state=='preview' else 'rejected' if error else 'pending' if state=='pending' else None)
        if not branch:continue
        feat.add('act-status:'+op+':'+branch)
        terms={k:value for k,value in a.items() if k not in OMIT and value is not None}
        objkey=(op,field,str(obj));offer=sig(terms);snap=last.get((field,obj));currency=v.get('currency') or v.get('currency_code')
        amounts={k:v[k] for k in sorted(MONEY & v.keys()) if type(v[k]) in (float,int)}
        entry={'e':eid,'branch':branch,'option':offer,'before':snap,'prior_commits':sig(committed[(field,obj)]),'currency':currency if isinstance(currency,str) and re.fullmatch(r'[A-Z]{3}',currency) else None,'money':amounts}
        facts[objkey].append(entry)
        if branch=='committed':committed[(field,obj)].append((offer,sig(v)))
    return feat,facts
def compare(left,right):
    witness={}
    for obj in sorted(left.keys() & right.keys()):
        for i,(a,b) in enumerate([(left[obj],right[obj]),(right[obj],left[obj])]):
            bcommits={w['option'] for w in b if w['branch']=='committed'}
            for x in a:
                if x['branch']!='committed':continue
                for y in b:
                    if x['option']==y['option'] and y['branch'] in ('preview','pending','rejected') and y['option'] not in bcommits:
                        k=(obj[0],sig(obj),x['option'],'committed_vs_'+y['branch'])
                        loc={'left':x['e'] if i==0 else y['e'],'right':y['e'] if i==0 else x['e'],'matched_terms':True}
                        witness.setdefault(k,loc)
                    elif x['option']!=y['option'] and y['branch'] in ('preview','pending','rejected') and not bcommits:
                        # Both actually invoked the same operation on the same object, but
                        # one history has only an explicit partial receipt for a different offer.
                        # Never infer that an absent write failed, or that options are interchangeable.
                        k=(obj[0],sig(obj),sig([x['option'],y['option']]),'different_terms_committed_vs_'+y['branch'])
                        witness.setdefault(k,{'left':x['e'] if i==0 else y['e'],'right':y['e'] if i==0 else x['e'],
                                              'matched_terms':False,'claim':'same operation/object; different observed parameters, no causal inference'})
        for x in left[obj]:
            for y in right[obj]:
                if not (x['option']==y['option'] and x['branch']==y['branch'] and x['currency'] and x['currency']==y['currency'] and x['before'] and x['before']==y['before'] and x['prior_commits']==y['prior_commits']):continue
                for name in x['money'].keys()&y['money'].keys():
                    if x['money'][name]!=y['money'][name]:
                        k=(obj[0],sig(obj),x['option'],'different_'+name)
                        witness.setdefault(k,{'left':x['e'],'right':y['e'],'same_explicit_currency':x['currency'],'values':[x['money'][name],y['money'][name]],'matching_observed_state':True})
    return [{'op':k[0],'object_sha':k[1],'option_sha':k[2],'kind':k[3],**v} for k,v in sorted(witness.items())]

def selection_quality(witnesses):
    def group(z):return (z['op'],z['object_sha'],z['kind'])
    strong={group(z) for z in witnesses if not z['kind'].startswith('different_terms_')}
    all_targets={group(z) for z in witnesses}
    return [len(strong),len(all_targets)]
def run():
    for rel,checksum in read(HERE/'registration.lock.json').items(): assert h((EXP/rel).read_bytes())==checksum,rel
    roster=read(HERE/'roster.json')['tasks'];assert len(roster)==8
    results={};supports={};costs={}
    for row in roster:
        t=row['task'];buffer={};sizes={};source_bytes=visible_bytes=0;rolemap={}
        tick=time.process_time_ns()
        for r in row['roles']['support']:
            assert r['trial'] in (1,2,3,4) and r['id'] not in buffer
            raw,sb,vb=clean_turns(t,r);packet=projected(raw,r['id']);buffer[r['id']]=packet
            source_bytes+=sb;visible_bytes+=vb;sizes[r['id']]=len(pack(packet).encode())
            rolemap[r['id']]=r['model']
        assert len(buffer)==8
        proj_ns=time.process_time_ns()-tick
        tick=time.process_time_ns();feature={};observations={}
        for k,v in buffer.items():feature[k],observations[k]=extract(v)
        shared_ns=time.process_time_ns()-tick
        allowed=[p for p in combinations(sorted(buffer),2) if rolemap[p[0]]!=rolemap[p[1]]]
        assert len(allowed)==16
        tick=time.process_time_ns()
        rand=list(min(allowed,key=lambda pair:sig(['v19-travel-random',t,list(pair)])))
        random_ns=time.process_time_ns()-tick
        tick=time.process_time_ns()
        cover={pair:[len(feature[pair[0]]|feature[pair[1]]),len(feature[pair[0]]^feature[pair[1]])] for pair in allowed}
        base=max(allowed,key=lambda pair:cover[pair]);base_ns=time.process_time_ns()-tick
        tick=time.process_time_ns();rows={}
        for pair in allowed:
            witnesses=compare(observations[pair[0]],observations[pair[1]])
            rows[pair]={'pair':list(pair),'coverage':cover[pair],'quality':selection_quality(witnesses),'witnesses':witnesses}
        best=max(allowed,key=lambda pair:(rows[pair]['quality'],cover[pair]))
        selected=best if rows[best]['quality']>rows[base]['quality'] else base
        evidence_ns=time.process_time_ns()-tick
        picks={'random':rand,'coverage':list(base),'evidence':list(selected)}
        results[t]={**picks,'evidence_generic':list(selected),'evidence_boundary':list(selected),'fallback':selected==base,
                    'fallback_reason':('no qualifying comparison' if rows[selected]['quality']==[0,0] else 'coverage already attains maximum comparison rank') if selected==base else None,
                    'reference_role_overlap':'both models present, trials held out','eligible_pairs':len(allowed),
                    'coverage_quality':rows[base]['quality'],'evidence_quality':rows[selected]['quality'],'selected_evidence':rows[selected]['witnesses'],
                    'options':[rows[p] for p in allowed]}
        supports[t]=buffer
        costs[t]={'eligible_pairs':16,'source_member_bytes':source_bytes,'public_source_bytes':visible_bytes,'projection_bytes':sum(sizes.values()),'per_support_projection_bytes':sizes,
                  'source_decode_projection_cpu_ns':proj_ns,'feature_extraction_cpu_ns':shared_ns,'random_choice_cpu_ns':random_ns,'coverage_exhaustive_cpu_ns':base_ns,'evidence_exhaustive_cpu_ns':evidence_ns,
                  'selected_by_arm':{arm:{'pair':results[t][arm],'two_projected_episodes_bytes':len(pack([buffer[k] for k in results[t][arm]]).encode()),'selector_model_calls':0} for arm in PLAN['arms']}}
    store(HERE/'supports.json',supports);store(HERE/'selection.json',{'tasks':results,'summary':{'tasks':len(roster),'support_roles':64,'queries_read':0,'same_model_pairs_excluded':96,'eligible_pairs':128,'changed_tasks':sum(not r['fallback'] for r in results.values()),'tasks_with_evidence':sum(r['evidence_quality']!=[0,0] for r in results.values())},
           'methods':{'coverage':'exhaustive union of speech/action/receipt status, native monetary field sign and tool transitions; then symmetric difference. Deterministic lexicographic ties.',
                      'evidence':'Number of unique (operation,object,state-contrast) with exact option-linked realized vs preview, rejection or pending; same-currency money contrasts also require an exact prior read and committed sequence, same operation and same full option. Next include observed different-parameter preview-only vs commit on the same object when the comparison trace has no successful commit of that operation on the object. A receipt is required on both sides, a different offer never establishes the same option failed. Coverage and lexicographic tiebreak; choose coverage when candidate does not strictly improve. No data from Query or official scoring.',
                      'random':'smallest SHA256 of compact sorted-key JSON [seed,task,pair] among same sixteen source-model-distinct pairs.',
                      'events':'E is the nonempty public turn; E#.B# is the native public business call and receipt together. Calls/receipts precede same-turn final speech. Names and email masked; operational identifiers, business terms and prices preserved. Native visible SHA verified before projection, source grade, hidden state and memory tools skipped.'}})
    if not (HERE/'selection_costs.json').exists():store(HERE/'selection_costs.json',{'tasks':costs,'units':'Bytes before wrapping with objectives, system policy or example aliases. Each logged CPU clock is one offline process-time measurement. Common extraction serves all arms. Driver enforces the 160000-byte limit on the actual final request, without truncating these views.','selector_model_calls':0})
    names=['support.py','supports.json','selection.json','selection_costs.json','registration.lock.json']
    store(HERE/'support.lock.json',{'files':{str((HERE/k).relative_to(EXP)):h((HERE/k).read_bytes()) for k in names}})
    print('support',h((HERE/'support.lock.json').read_bytes()),[(t.split('-')[0],v['coverage_quality'],v['evidence_quality'],v['coverage'],v['evidence']) for t,v in results.items()])
if __name__=='__main__':run()
