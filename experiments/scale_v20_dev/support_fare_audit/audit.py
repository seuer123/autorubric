"""Exhaustive source-only capacity audit for closed, identity-linked native fare chains."""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import time
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
SRC=EXP/'scale_v19_dev/travel_prospective'
FIELDS=('booking_id','flight_id','departure_time','origin','destination','cabin_class','price_paid','change_fee')
def wire(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def sig(x):return sha256(wire(x)).hexdigest()
def num(x):return type(x) in (int,float)
def D(x):return Decimal(str(x))
def load(p):return json.loads(p.read_bytes())

def projection(packet):
    snaps={}; quotes=defaultdict(list); links=[]; last_commits={}; counts=Counter()
    for event,role,body in packet['events']:
        if role!='tool':continue
        row=json.loads(body);n=row['name'];a=row['arguments'];v=row['result']
        counts['native_calls']+=1
        if not isinstance(v,dict):continue
        b=a.get('booking_id')
        if n=='get_booking' and b and v.get('booking_id')==b:
            if v.get('status')!='confirmed' or not num(v.get('price_paid')):continue
            if b in last_commits:
                chain=links[last_commits[b]]
                if v.get('flight_id')==chain['proposal']['flight_id'] and v.get('cabin_class')==chain['proposal']['cabin_class'] and all(v.get(k)==val for k,val in chain['native_amounts'].items()):
                    chain['channels']['postcommit_read']=event
            snaps[b]=(event,{k:v.get(k) for k in FIELDS})
        elif n=='search_flights':
            for f in v.get('flights',[]):
                if not all(isinstance(f.get(k),str) and f[k] for k in ('flight_id','departure_time','origin','destination')):continue
                if f['departure_time'][:10]!=a.get('date') or (f['origin'],f['destination'])!=(a.get('origin'),a.get('destination')):continue
                for cabin,price in f.get('cabin_prices',{}).items():
                    if num(price):quotes[(f['flight_id'],cabin,f['origin'],f['destination'])].append((event,price,f['departure_time']))
        elif n=='update_booking':
            st=v.get('status'); commit=st=='updated' and a.get('confirm') is True and b and v.get('booking_id')==b
            preview=st=='preview' and a.get('confirm') is False and b and v.get('booking_id')==b and a.get('flight_id')==v.get('flight_id')
            counts['preview_receipts' if preview else 'commit_receipts' if commit else 'other_update_receipts']+=1
            snap=snaps.get(b)
            if commit:
                snaps.pop(b,None);last_commits.pop(b,None)
            if not snap or not (preview or commit):continue
            if commit and ('flight_id' not in v.get('changes_applied',[]) or ('flight_id' in v and v['flight_id']!=a.get('flight_id'))):continue
            before_id,before=snap
            if not all(before.get(k) for k in FIELDS[:6]):continue
            f=a.get('flight_id');c=a.get('cabin_class');route=(before['origin'],before['destination'])
            if not f or c!=before['cabin_class'] or f==before['flight_id']:continue
            q=quotes.get((f,c,*route),[])
            if not q or len({(z[1],z[2]) for z in q})!=1:continue
            if not all(num(v.get(k)) for k in ('fare_difference','change_fee','price_paid')):continue
            sq,price,departure=q[-1]
            proposal={k:y for k,y in a.items() if k!='confirm'}
            anchor={k:before[k] for k in FIELDS}
            key=sig([anchor,proposal,departure,price])
            amounts={k:v[k] for k in ('fare_difference','change_fee','price_paid')}
            base=D(price)-D(v['fare_difference']); naive=D(price)-D(before['price_paid'])
            ch={'preview' if preview else 'commit':event}
            olds=quotes.get((before['flight_id'],c,*route),[])
            oldq=[z for z in olds if z[2]==before['departure_time']]
            if oldq and len({z[1] for z in oldq})==1:ch['old_cabin_listing']=oldq[-1][0]
            row={'key':key,'start_key':sig(anchor),'before':anchor,'before_event':before_id,'proposal':proposal,'new_departure':departure,'quote_event':sq,'new_listed_fare':price,'native_amounts':amounts,
                 'historical_fee_explicit':num(before['change_fee']),'historical_fee_positive':num(before['change_fee']) and before['change_fee']>0,
                 'derived_comparable_fare':str(base),'naive_listed_minus_paid':str(naive),'native_difference_differs_from_naive':D(v['fare_difference'])!=naive,
                 'channels':ch,'old_cabin_listing_if_seen':oldq[-1][1] if 'old_cabin_listing' in ch else None}
            links.append(row)
            if commit:last_commits[b]=len(links)-1
        elif b and n.startswith(('cancel_','book_','create_')) and v.get('status') in ('cancelled','updated','booked','confirmed'):
            snaps.pop(b,None);last_commits.pop(b,None)
    return links,dict(counts)

def groups(links):
    g={}
    for x in links:
        key=(x['key'],sig(x['native_amounts']))
        row=g.setdefault(key,{'channels':set(),'representative':x})
        row['channels'].update(x['channels'])
    return g

def pair(a,b):
    ga=groups(a);gb=groups(b);same=[]
    for k in sorted(ga.keys()&gb.keys()):
        xa,xb=ga[k],gb[k];p=xa['representative'];ac=xa['channels'];bc=xb['channels']
        discr=p['historical_fee_positive'] and p['native_difference_differs_from_naive']
        same.append({'proposal_key':k[0],'native_money_key':k[1],'flight':p['proposal']['flight_id'],'channels_left':sorted(ac),'channels_right':sorted(bc),
                     'preview_commit_covered':{'preview','commit'}<=(ac|bc),'strict_complement':bool(ac-bc) and bool(bc-ac),'discriminating_old_paid_anchor':discr})
    def options(g):
        o=defaultdict(dict)
        for result in g.values():
            t=result['representative'];o[t['start_key']][t['proposal']['flight_id']]=t['native_amounts']['fare_difference']
        return o
    oa,ob=options(ga),options(gb);extra=[]
    for start in oa.keys()&ob.keys():
        for f1,d1 in oa[start].items():
            for f2,d2 in ob[start].items():
                if f1!=f2 and d1!=d2:extra.append((f1,f2,f1 not in ob[start] and f2 not in oa[start]))
    flags={'same_offer_corroboration':bool(same),'stage_pair':any(x['preview_commit_covered'] for x in same),
           'strict_complement':any(x['strict_complement'] for x in same),'strong_discriminator':any(x['discriminating_old_paid_anchor'] for x in same),
           'strong_increment':any(x['discriminating_old_paid_anchor'] and x['strict_complement'] for x in same),
           'two_different_offers':bool(extra),'symmetric_different_offer_increment':any(v[2] for v in extra)}
    return {'flags':flags,'matches':same,'different_offer_examples':sorted(set(extra))}

def run():
    chosen=('supports.json','selection.json','support.lock.json','roster.json','registration.lock.json')
    raws={n:(SRC/n).read_bytes() for n in chosen}
    docs={k:json.loads(v) for k,v in raws.items()}
    for name in ('supports.json','selection.json','registration.lock.json'):
        assert sha256(raws[name]).hexdigest()==docs['support.lock.json']['files']['scale_v19_dev/travel_prospective/'+name]
    assert sha256(raws['roster.json']).hexdigest()==docs['registration.lock.json']['scale_v19_dev/travel_prospective/roster.json']
    support=docs['supports.json'];select=docs['selection.json']['tasks'];meta={t['task']:t['roles']['support'] for t in docs['roster.json']['tasks']}
    tasks={};total=Counter();all_counts=Counter();episode_flags=Counter();pairs_by_property=Counter();tasks_by_property=Counter();coverage_by_property=Counter()
    for task,traces in support.items():
        rs=meta[task];source={r['id']:r['model'] for r in rs}
        assert len(rs)==8 and len(set(source.values()))==2 and all(r['trial'] in (1,2,3,4) for r in rs)
        ct=Counter();chains={}
        for role,packet in traces.items():
            assert role in source and role.endswith(('1','2','3','4'))
            chain,cnt=projection(packet);ct.update(cnt);chains[role]=chain
            for key,val in {'any_linked_chain':bool(chain),'explicit_prior_fee':any(c['historical_fee_explicit'] for c in chain),'positive_prior_fee':any(c['historical_fee_positive'] for c in chain),'strong_discriminator':any(c['historical_fee_positive'] and c['native_difference_differs_from_naive'] for c in chain)}.items():episode_flags[key]+=val
        all_counts.update(ct);result={}
        for a,b in product(sorted(traces),repeat=2):
            if a>=b or source[a]==source[b]:continue
            result[a+'|'+b]=pair(chains[a],chains[b])
        assert len(result)==16
        coverage='|'.join(sorted(select[task]['coverage']))
        for k in result[coverage]['flags']:
            n=sum(p['flags'][k] for p in result.values());pairs_by_property[k]+=n;tasks_by_property[k]+=bool(n);coverage_by_property[k]+=result[coverage]['flags'][k]
        total['pairs']+=len(result);total['supports']+=len(traces);total['tasks']+=1
        total['linked_proposal_receipts']+=sum(map(len,chains.values()))
        tasks[task]={'native_counts':dict(ct),'source_models':source,'coverage_pair':coverage,'coverage_flags':result[coverage]['flags'],'chains':chains,'pairs':result}
    files={k:sha256(v).hexdigest() for k,v in raws.items()}
    return {'design_sha256':sha256((HERE/'design.json').read_bytes()).hexdigest(),'sources':files,'counts':dict(total),'source_bytes':sum(map(len,raws.values())),'native_tally':dict(all_counts),'episode_counts':dict(episode_flags),'all_pair_counts':dict(pairs_by_property),'task_availability_counts':dict(tasks_by_property),'coverage_selected_task_counts':dict(coverage_by_property),'tasks':tasks}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seal',action='store_true');args=p.parse_args()
    started=time.process_time_ns();wall=time.perf_counter_ns();data=run();proc=time.process_time_ns()-started;elapsed=time.perf_counter_ns()-wall
    target=HERE/'capacity.json';b=(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if target.exists():assert target.read_bytes()==b
    elif args.seal:
        target.write_bytes(b);(HERE/'cost.json').write_text(json.dumps({'cpu_ns':proc,'wall_ns':elapsed,'model_calls':0,'billed_tokens':0,'source_bytes':data['source_bytes'],'pairs':data['counts']['pairs'],'native_calls_in_static_materials':data['native_tally']['native_calls'],'queries_read':0},indent=2)+'\n')
    else:raise SystemExit('Missing sealed capacity.json')
    print(json.dumps({k:v for k,v in data.items() if k not in ('tasks','sources')},indent=2))
