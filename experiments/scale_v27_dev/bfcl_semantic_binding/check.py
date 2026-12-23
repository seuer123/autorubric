"""Replay only material-locked Support projections; inspect recorded data, never simulate an operation."""
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from pathlib import Path
from hashlib import sha256
import json
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
OLD=EXP/'scale_v26_dev/bfcl_projection'
NEW=EXP/'scale_v26_dev/bfcl_pool'
CARD=HERE.parent/'bfcl_semantics'
def read(path):return json.loads(path.read_bytes())
def sha(path):return sha256(path.read_bytes()).hexdigest()
def wire(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
def dec(x):
    if isinstance(x,bool) or not isinstance(x,(float,int,str)):return None
    try:v=Decimal(str(x))
    except InvalidOperation:return None
    return v if v.is_finite() else None
def num(v):return str(v) if v is not None else None
def stored(name,data):
    b=wire(data);p=HERE/name
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)

WRITES={'book_flight','purchase_insurance','register_credit_card','cancel_booking'}
def potentially_touches(call,card):
    if call['operation'] not in WRITES:return False
    if call['operation']=='cancel_booking':return True
    return call['args'].get('card_id') in (card,None)

def positive(x,key):
    if isinstance(x,dict) and type(x.get(key))==bool:return x[key]
    return None

class Trace:
    def __init__(self,obj):
        self.e=obj['events']
        self.calls={e['id']:i for i,e in enumerate(self.e) if e['kind']=='call'}
        self.links={e['call_id']:i for i,e in enumerate(self.e) if e['kind']=='tool'}
        assert all(self.e[self.calls[k]]['operation']==self.e[i]['operation'] for k,i in self.links.items())
        self.states=[(i,e) for i,e in enumerate(self.e) if e['kind']=='state' and e.get('environment_class')=='TravelAPI']

    def balances(self,card):
        if not isinstance(card,str):return []
        obs=[]
        for i,e in self.states:
            val=dec(e['state'].get('credit_card_list',{}).get(card,{}).get('balance'))
            # A snapshot with no such card breaks the chain.
            obs.append((i,e['id'],val))
        for cid,ri in self.links.items():
            call=self.e[self.calls[cid]];r=self.e[ri]
            if call['operation']=='get_credit_card_balance' and call['args'].get('card_id')==card and isinstance(r['result'],dict):
                val=dec(r['result'].get('card_balance'))
                if val is not None:obs.append((ri,r['id'],val))
        return sorted(obs)
    def competing(self,left,right,card,ignore):
        return sorted(cid for cid,ci in self.calls.items() if cid!=ignore and potentially_touches(self.e[ci],card) and
                      ((left<ci<right) or (left<self.links.get(cid,ci)<right) or (ci<=left and self.links.get(cid,ci)>=right)))
    def window(self,cid,ridx,card):
        ci=self.calls[cid];obs=self.balances(card)
        before=next((x for x in reversed(obs) if x[0]<ci),None)
        after=next((x for x in obs if x[0]>ridx),None)
        prior_comp=self.competing(before[0],ci,card,cid) if before else []
        comp=self.competing(before[0],after[0],card,cid) if before and after else []
        return before,after,prior_comp,comp
    def cap(self,ci):
        obs=[]
        for i,e in self.states:
            if i<ci and 'budget_limit' in e['state']:obs.append((i,e['id'],dec(e['state']['budget_limit'])))
        for cid,ri in self.links.items():
            call=self.e[self.calls[cid]];r=self.e[ri]
            if ri<ci and call['operation']=='set_budget_limit' and isinstance(r['result'],dict) and 'budget_limit' in r['result']:
                obs.append((ri,r['id'],dec(r['result']['budget_limit'])))
        if not obs:return None
        seen=max(obs)
        # A non-standard return may lack sufficient information to update a prior cap.
        if any(seen[0]<i<ci and e.get('operation')=='set_budget_limit' and e['kind']=='call' for i,e in enumerate(self.e)):return None
        return seen
    def fare(self,cid,ri):
        call=self.e[self.calls[cid]];args=call['args'];res=self.e[ri]['result'];keys=('travel_from','travel_to','travel_date','travel_class')
        records=[]
        if isinstance(res,dict) and 'booking_id' in res:
            ident=res['booking_id']
            history=res.get('booking_history')
            if isinstance(history,dict):
                records.append((self.e[ri]['id'],history.get(ident)))
            for j,ep in self.states:
                if j>ri:records.append((ep['id'],ep['state'].get('booking_record',{}).get(ident)))
        for eid,x in records:
            if isinstance(x,dict) and x.get('card_id')==args.get('card_id') and all(x.get(k)==args.get(k) for k in keys):
                amount=dec(x.get('travel_cost'))
                if amount is not None:return amount,eid,'matching_record'
        quotes=[]
        for other,j in self.links.items():
            c=self.e[self.calls[other]]
            if j>=self.calls[cid] or c['operation']!='get_flight_cost' or any(c['args'].get(k)!=args.get(k) for k in keys):continue
            r=self.e[j]['result'];vs=r.get('travel_cost_list') if isinstance(r,dict) else None
            if isinstance(vs,list) and len(vs)==1 and dec(vs[0]) is not None:quotes.append((j,dec(vs[0]),self.e[j]['id']))
        if quotes and len({q[1] for q in quotes})==1:
            _,amount,eid=max(quotes);return amount,eid,'matching_prior_singleton_quote'
        return None,None,None

    def rows(self,doc):
        out=[]
        for cid,ri in self.links.items():
            call=self.e[self.calls[cid]];ep=self.e[ri];op=call['operation']
            if op not in ('purchase_insurance','book_flight'):continue
            args=call['args'];r=ep['result'];ci=self.calls[cid];insurance=op=='purchase_insurance'
            ok=positive(r,'insurance_status' if insurance else 'booking_status')
            err=str(r.get('error','')).lower() if isinstance(r,dict) else ''
            budget_rej=(err=='exceeded budget limit' if insurance else err=='balance is less than budget limit')
            card=args.get('card_id');pre,post,pre_comp,comp=self.window(cid,ri,card)
            cap=self.cap(ci)
            if insurance:amount,amount_source,amount_type=dec(args.get('insurance_cost')),cid,'submitted_cost'
            else:amount,amount_source,amount_type=self.fare(cid,ri)
            pre_value=pre[2] if pre and not pre_comp else None
            limit=cap[2] if cap else None
            eligible=ok is True or (ok is False and budget_rej)
            reason=None
            if not eligible:reason='other_failure_or_untyped_receipt'
            elif pre_value is None or limit is None or amount is None:reason='missing_pre_state_cap_or_exact_price'
            else:
                cost_block=amount>limit;balance_block=pre_value<limit
                if cost_block==balance_block:reason='rules_agree_on_record'
                else:
                    official=cost_block if insurance else balance_block
                    reason='distinguishes_supports_pinned_guard' if official==budget_rej else 'distinguishes_contradicts_pinned_guard'
            row=dict(task=doc['task'],role=doc['role'],operation=op,call=cid,receipt=ep['id'],success=ok,
                     receipt_keys=sorted(r) if isinstance(r,dict) else [],is_budget_rejection=budget_rej,
                     cap_event=cap[1] if cap else None,cap=num(limit),cost_source=amount_source,cost_source_type=amount_type,
                     cost=num(amount),pre_balance_event=pre[1] if pre else None,pre_balance=num(pre_value),
                     pre_competing_calls=pre_comp,budget_comparison=reason)
            if insurance:
                if ok is None or amount is None or not pre or not post or pre[2] is None or post[2] is None:status='missing_card_balance_or_missing_typed_receipt'
                elif comp:status='competing_possible_card_writer'
                else:
                    seen=pre[2]-post[2];expected=amount if ok else Decimal(0)
                    status='observed_expected_delta' if seen==expected else 'observed_conflicting_delta'
                row.update(post_balance_event=post[1] if post else None,post_balance=num(post[2]) if post else None,
                           competing_calls=comp,debit_check=status)
            out.append(row)
        return out

def run():
    assert sha(CARD/'delivery.lock.json')=='f8d072a376e02ae86ef8ccf6969cc17ffa96e46235c708eff1f7d4bbe66e0b01'
    assert sha(OLD/'material.lock.json')=='70d130a78c95a4df7c75158d6426d48d4693bdbb3d9cff4603bfe637fda986ec'
    assert sha(NEW/'material.lock.json')=='9e008fc5b384962348de849816f81af83d0427dca406118ab79fa3efc6582b66'
    assert sha(OLD/'delivery.lock.json')=='56aeb1d7f00d34e17f67dbfd7176c2bdc15982d77eab86c4908a4907fa5a1de4'
    fixes=read(OLD/'privacy_addendum/results.json')['source_rows']
    fix={r['file']:r for r in fixes if r['source_group']=='original'}
    rows=[];episodes=[];source_repos=set()
    for group,root in [('original',OLD),('additional',NEW)]:
        for rel,h in sorted(read(root/'material.lock.json')['files'].items()):
            if not rel.startswith('support/'):continue
            path=root/rel
            if root==OLD and rel in fix:path=OLD/fix[rel]['replacement_file'];h=fix[rel]['replacement_sha256']
            assert sha(path)==h
            d=read(path);assert d['role'].startswith('S') and rel=='support/'+d['task']+'/'+d['role']+'.json'
            assert len(set(e['id'] for e in d['events']))==len(d['events'])
            episodes.append(dict(task=d['task'],role=d['role'],material=group,visible_sha256=h,line_sha256=d['source']['line_sha256'],
                                 archive_sha256=d['source']['archive_sha256'],source_url=d['source']['url']))
            rows.extend(Trace(d).rows(d))
    assert len(episodes)==160 and len({(r['task'],r['role']) for r in episodes})==160
    ins=[r for r in rows if r['operation']=='purchase_insurance'];book=[r for r in rows if r['operation']=='book_flight']
    stats=dict(support_episodes=len(episodes),tasks=len(set(r['task'] for r in episodes)),insurance={},
               booking={},actual_insurance_source_tasks=len({r['task'] for r in ins}))
    for label,group in [('insurance',ins),('booking',book)]:
        stats[label]={'calls':len(group),'success':sum(r['success'] is True for r in group),'failure':sum(r['success'] is False for r in group),
                      'budget':dict(Counter(r['budget_comparison'] for r in group)),'budget_rejections':sum(r['is_budget_rejection'] for r in group)}
    stats['insurance']['balance']={str(k):dict(Counter(r['debit_check'] for r in ins if r['success'] is k)) for k in (True,False)}
    stats['insurance']['receipt_shapes']=dict(Counter(','.join(r['receipt_keys']) for r in ins))
    stored('rows.json',{'rows':rows,'support_sources':episodes});stored('summary.json',stats)
    print(json.dumps(stats))
if __name__=='__main__':run()
