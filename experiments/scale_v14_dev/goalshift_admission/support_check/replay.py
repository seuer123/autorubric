"""Census of declared Supports only, matching native call IDs and visible receipt fields."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
P=HERE.parent
EXP=P.parents[1]
sys.path[:0]=[str(P),str(EXP/'scale_v2_dev/source_expansion'),str(EXP/'scale_v1')]
from project_json import Document
from catalog import visible,digest
from fetch import sha,save
from select_pairs import choose
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v14-goalshift-public')
WRITES={'update_reservation_flights','update_reservation_baggages','update_reservation_passengers','cancel_reservation'}
def parsed(v):
    try:return json.loads(v)
    except (ValueError,TypeError):return None
def aligned(n,a,r):
    if n=='update_reservation_baggages':return all(k in a and k in r and a[k]==r[k] for k in ['total_baggages','nonfree_baggages'])
    if n=='update_reservation_passengers':return 'passengers' in a and a['passengers']==r.get('passengers')
    if n=='cancel_reservation':return r.get('status') in ('canceled','cancelled')
    return r.get('cabin')==a.get('cabin') and bool(a.get('flights')) and [(x.get('flight_number'),x.get('date')) for x in a['flights']]==[(x.get('flight_number'),x.get('date')) for x in r.get('flights',[])]
def project(doc,span,ident,task):
    d=doc;raw=d.raw;row=d.fields(span[0]);assert d.scalar(row['id'])==ident['record_id'] and d.scalar(row['task_id'])==task and d.scalar(row['trial'])==ident['trial']
    pending={};snap={};turns=[];events=[];evidence=[];count=Counter();seq=0
    for m in d.array(row['messages']):
        z=d.fields(m[0]);role=d.scalar(z['role']);item={'role':role}
        if role=='tool':
            cid=d.scalar(z['id']);n,a,seq,prior,rivals=pending.pop(cid);item['id']=cid
            if n=='think':item['content']='';turns.append(item);continue
            value=d.scalar(z['content']);error=d.scalar(z['error']) if 'error' in z else None
            item.update(content=value,error=error);events.append({'role':'tool','tool':n,'result':value})
            rr=parsed(value);oid=a.get('reservation_id');p=len(events)
            if n in WRITES:
                count['covered_calls']+=1
                if prior is not None:
                    kind=None
                    if error is True and isinstance(value,str) and value.strip():kind='rejected'
                    if error is not True and isinstance(rr,dict) and rr.get('reservation_id')==oid and aligned(n,a,rr):kind='accepted'
                    if kind:
                        obs={'op':n,'scope':digest(oid),'kind':kind,'call_e':seq,'receipt_e':p,'prior_e':prior[0],
                             'argument_hash':digest(a),'receipt_hash':digest(value)}
                        evidence.append(obs)
                        if kind=='accepted' and n=='update_reservation_flights' and not rivals:
                            b=prior[1].get('payment_history');v=rr.get('payment_history')
                            if isinstance(b,list) and isinstance(v,list) and len(v)==len(b)+1 and v[:-1]==b:
                                amt=v[-1].get('amount')
                                if type(amt) in (int,float) and amt!=0:evidence.append({**obs,'kind':('charge' if amt>0 else 'refund'),'signed_append':amt})
            if isinstance(rr,dict) and rr.get('reservation_id')==oid and oid and not error:snap[oid]=(p,rr)
        else:
            assert role in ('user','assistant')
            for k in ('content','display_content'):
                if k in z:item[k]=d.scalar(z[k])
            speech=item.get('display_content') or item.get('content')
            if isinstance(speech,str) and speech.strip() and not speech.strip().startswith('###STOP###'):events.append({'role':role,'text':speech.strip()})
            if 'tool_calls' in z and raw[z['tool_calls'][0]]==91:
                item['tool_calls']=[]
                for c in d.array(z['tool_calls']):
                    f=d.fields(c[0]);n=d.scalar(f['name']);cid=d.scalar(f['id']);x,y=f['arguments'];a={} if n=='think' else json.loads(raw[x:y])
                    assert cid not in pending
                    item['tool_calls'].append({'id':cid,'name':n,'arguments':a});oid=a.get('reservation_id')
                    if n!='think':events.append({'role':'assistant','tool':n,'arguments':a})
                    rivals=[k for k,(op,aa,_,__,___) in pending.items() if op in WRITES and aa.get('reservation_id')==oid and n in WRITES]
                    for rid in rivals:pending[rid]=(*pending[rid][:-1],True)
                    pending[cid]=(n,a,len(events),snap.get(oid),bool(rivals))
        turns.append(item)
    pub,errors=visible(turns);assert not errors and not pending and digest(pub)==ident['visible_sha256'] and len(events)==len(pub)
    return events,evidence,dict(count)
def match(a,b):
    out=set()
    for left in a:
        for right in b:
            if (left['op'],left['scope'])!=(right['op'],right['scope']):continue
            kinds={left['kind'],right['kind']}
            feature='accepted_rejected' if kinds=={'accepted','rejected'} else ('charge_refund' if kinds=={'charge','refund'} else None)
            if feature:out.add((left['op'],left['scope'],feature))
    return out
def main():
    sl=(P/'shortlist.json').read_bytes();assert sha(sl)==json.loads((HERE/'protocol.json').read_bytes())['shortlist_sha256']
    tasks=json.loads(sl)['tasks'];sources={r['path']:r for r in json.loads((P/'source_manifest.json').read_bytes())['files']}
    allowed=defaultdict(dict);materials={t['task']:{} for t in tasks}
    for t in tasks:
        roles=t['model_heldout_pool'];assert len(roles)==3
        for i,m in enumerate(roles,1):allowed[m['file']][m['position']]=(t['task'],f'S{i}',m)
    for name,index in allowed.items():
        raw=(CACHE/name).read_bytes();assert sha(raw)==sources[name]['sha256'];d=Document(raw);root=d.fields()
        for pos,span in enumerate(d.array(root['simulations'])):
            if pos not in index:continue
            task,s,m=index[pos];ev,receipts,counts=project(d,span,m,task)
            materials[task][s]=({'trajectory_id':s,'events':ev},receipts,counts,m['visible_sha256'])
    result=[]
    for task,roster in materials.items():
        sids=sorted(roster);assert len(sids)==3
        sel=choose(task,[roster[s][0] for s in sids]);coverage=sel['coverage']
        obs={s:roster[s][1] for s in sids};singles={s:match(v,v) for s,v in obs.items()}
        pool_solo=set.union(*singles.values())
        def row(pair):
            a,b=pair;targets=match(obs[a],obs[b]);ex=targets-singles[a]-singles[b];pool_ex=targets-pool_solo
            return {'pair':list(pair),'matched':sorted(targets),'pair_exclusive':sorted(ex),'exclusive_vs_any_pool_singleton':sorted(pool_ex),'rank':[len(targets),len(ex)]}
        options=[row(x) for x in combinations(sids,2)];base=row(coverage);best=max(options,key=lambda r:r['rank'])
        candidate=best if best['rank']>base['rank'] else base
        result.append({'task':task,'random':sel['random'],'coverage':base,'candidate':candidate,'changed':candidate['pair']!=coverage,
                       'pairs':options,'singleton_contrasts':{s:sorted(v) for s,v in singles.items()},'receipts':obs,
                       'source':{s:{'visible_sha256':roster[s][3],'counts':roster[s][2]} for s in sids}})
    output={'rows':result,'counts':{'tasks':len(tasks),'support_roles':len(tasks)*3,'queries_opened':0,'pairs':len(tasks)*3,
             'tasks_with_matching_pair':sum(any(r['rank'][0] for r in t['pairs']) for t in result),'tasks_changed':sum(t['changed'] for t in result),
             'matched_targets_in_coverage':sum(len(t['coverage']['matched']) for t in result),'matched_targets_in_candidate':sum(len(t['candidate']['matched']) for t in result),
             'candidate_pair_exclusive_targets':sum(len(t['candidate']['pair_exclusive']) for t in result),
             'candidate_targets_absent_from_every_singleton':sum(len(t['candidate']['exclusive_vs_any_pool_singleton']) for t in result)},
             'limits':'A matched call and receipt certifies an observed operation result under those arguments. Different cabin, flights, passenger, fees, or prior state may explain a difference; the matched receipts do not establish why or prove a policy violation. Does not count requests unattempted by a support, ambiguous/nonmatching responses, new booking, or unknown opening state.'}
    save(HERE/'result.json',output);save(HERE/'result.lock.json',{'files':{name:sha((HERE/name).read_bytes()) for name in ('protocol.json','replay.py','result.json')},'shortlist_sha256':sha(sl),'source_projection_sha256':sha((P/'catalog.py').read_bytes()),'selector_sha256':sha((EXP/'scale_v1/select_pairs.py').read_bytes())})
    print(output['counts']);print([(r['task'],r['coverage']['pair'],r['candidate']['pair'],r['coverage']['rank'],r['candidate']['rank']) for r in result])
if __name__=='__main__':main()
