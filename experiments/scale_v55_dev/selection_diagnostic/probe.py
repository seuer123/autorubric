"""Offline candidate-pool diagnostic: adjudicate read-back strength structurally, never using a Query."""
from collections import defaultdict, Counter
from itertools import combinations
from pathlib import Path
import json, hashlib, runpy
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
SETS={'ordinary':EXP/'scale_v53_dev/crm_holdout','stress':EXP/'scale_v54_dev/stress_holdout'}
READS={'get_record','get_related','query_records','search_records'}
WRITES={'create_record','update_record','merge_records','delete_record'}
CHILD={'activities':'Task','contacts':'Contact','opportunities':'Opportunity'}
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def records(x,group=None):
    if isinstance(x,list):
        for obj in x:yield from records(obj,group)
    elif isinstance(x,dict):
        if 'Id' in x:yield group,x
        for k,v in x.items():
            if k in CHILD or k in ('records','record','data','result'):yield from records(v,CHILD.get(k,group))
def collect(view):
    ev=view['events'];pending={};ops=[]
    for pos,(eid,role,body) in enumerate(ev):
        if not isinstance(body,dict):continue
        if role=='assistant':
            for call in body.get('calls',[]):pending[call['id']]=(pos,call)
        if role!='tool' or body.get('call_id') not in pending:continue
        begin,call=pending.pop(body['call_id']);v=body.get('result')
        if isinstance(v,str):
            try:v=json.loads(v)
            except (ValueError,TypeError):pass
        ops.append(dict(begin=begin,end=pos,call=call['id'],e=eid,name=call['name'],args=call['args'],result=v))
    return ops
def features(view):
    ops=collect(view);features=[]
    for w in ops:
        if w['name'] not in ('create_record','update_record'):continue
        a=w['args'];f=a.get('fields') or {}
        if not f:continue
        created=w['name']=='create_record';rel=a.get('object') if created else None
        ret=w['result'];ret=ret if isinstance(ret,dict) else {}
        target=(ret.get('id') if created else a.get('record_id'))
        ack='ack' if ret.get('success') is True else 'error' if ret.get('error') or ret.get('success') is False else 'unresolved'
        sig=(w['name'],tuple(sorted(f)))
        status='only_'+ack;events=[w['call'],w['e']];method=None;full=False
        for o in sorted(ops,key=lambda x:x['begin']):
            if o['begin']<w['begin'] or o['end']<=w['end']:continue
            if o['name'] in WRITES:
                if (target and (o['args'].get('record_id')==target or target in (o['args'].get('duplicate_ids') or []) or o['args'].get('master_id')==target)) or (created and o['name']=='create_record' and o['args'].get('object')==rel):break
                continue
            if o['name'] not in READS: continue
            rows=[r for typ,r in records(o['result']) if not (created and typ and typ!=rel)]
            if target:
                matches=[r for r in rows if r['Id']==target];method0='same_id'
            elif created and 'WhatId' in f and 'Subject' in f and len(f)>=3 and o['name']=='get_related' and o['args'].get('record_id')==f['WhatId']:
                matches=[r for r in rows if all(k in r and r[k]==v for k,v in f.items())];method0='parent_exact_authored_fields_unique_in_return'
            else:continue
            if len(matches)!=1:continue
            row=matches[0];common=set(f)&set(row)
            if common!=set(f):continue
            full=True
            status='fields_match' if all(row[k]==f[k] for k in common) else 'fields_differ'
            events += [o['call'],o['e']];method=method0+('_post_ack_request' if o['begin']>w['end'] else '_same_batch_later_return');break
        features.append(dict(signature=sig,status=status,receipt=ack,events=events,read_binding=method,full=full,
                             cross_object=(a.get("record_id") if not created else [f["WhatId"],f["WhoId"],f["Subject"]] if all(f.get(k) for k in ("WhatId","WhoId","Subject")) else None)))
    return features
def pair_info(roles,features,same_object=False):
    a,b=roles;winners={}
    for x in features[a]:
        for y in features[b]:
            if x['signature']!=y['signature']:continue
            if same_object and (not x['cross_object'] or x['cross_object']!=y['cross_object']):continue
            states={x['status'],y['status']}
            if states=={'fields_match','fields_differ'}:kind=2
            elif ('fields_match' in states or 'fields_differ' in states) and bool(states & {'only_ack','only_error'}):kind=1
            else:continue
            sig=x['signature'];old=winners.get(sig)
            if old is None or old['level']<kind:
                winners[sig]=dict(level=kind,signature=sig,**{a:x,b:y})
    return [sum(v['level']==2 for v in winners.values()),sum(v['level']==1 for v in winners.values())],list(winners.values())
def inspect():
    out={}
    for scope,D in SETS.items():
        man=D/'support_material/manifest.json';sel=D/'selection.json'; roles=defaultdict(dict);cover=defaultdict(dict)
        history=runpy.run_path(str(D/'select_history.py'))['history']
        for r in read(man)['rows']:
            p=man.parent/r['packet'];assert sha(p)==r['packet_sha256']; v=read(p)['view'];roles[str(r['task'])][r['slot']]=features(v);cover[str(r['task'])][r['slot']]=history(v)[0]
        selection=read(sel);assert set(selection)==set(roles)
        units=[]
        for t,troles in roles.items():
            s=selection[t];pairs=[(r,*pair_info(r['pair'],troles)) for r in s['ranked_pairs']]
            base=s['coverage'];b=next(x for x in pairs if x[0]['pair']==base)
            # Preserve the source's entire coverage rank rather than sacrificing a broad baseline.
            safe=[x for x in pairs if x[0]['coverage_rank']==b[0]['coverage_rank'] and set(map(tuple,x[0]['write_shapes']))>=set(map(tuple,b[0]['write_shapes']))]
            guarded=[x for x in pairs if set(map(tuple,x[0]['write_shapes']))>=set(map(tuple,b[0]['write_shapes']))]
            pick=lambda xs:max(xs,key=lambda x:(x[1],x[0]['coverage_rank'],x[0]['pair']==base))
            opt=pick(safe);opt2=pick(guarded);opt3=pick(pairs)
            union=lambda x:cover[t][x[0]['pair'][0]]|cover[t][x[0]['pair'][1]]
            for x in pairs:
                a,c=x[0]['pair']
                assert x[0]['coverage_rank']==[len(union(x)),len(cover[t][a]^cover[t][c])]
            exact=[x for x in pairs if union(x)==union(b)]
            exact_pick=pick(exact)
            strict={tuple(x[0]['pair']):pair_info(x[0]['pair'],troles,True)[0] for x in pairs}
            cleaner=lambda y:{k:v for k,v in y.items() if k!='cross_object'}
            role_evidence={k:[cleaner(e) for e in l] for k,l in troles.items()}
            units.append({'task':t,'coverage_pair':base,'frozen_evidence_pair':s['evidence'],'base_coverage_rank':b[0]['coverage_rank'],
                          'baseline_score':b[1],'same_coverage_optimum':opt[1],'preserve_write_types_optimum':opt2[1],
                          'unrestricted_optimum':opt3[1],'same_union_best':{'pair':exact_pick[0]['pair'],'rank':exact_pick[0]['coverage_rank'],'score':exact_pick[1]},
                          'all_pairs':[{'pair':x[0]['pair'],'coverage_rank':x[0]['coverage_rank'],'same_full_union':union(x)==union(b),
                                        'score':x[1],'same_object_score':strict[tuple(x[0]['pair'])]} for x in pairs],'role_evidence':role_evidence})
        out[scope]={'manifest_sha256':sha(man),'selection_sha256':sha(sel),'selector_sha256':sha(D/'select_history.py'),'tasks':units}
    return out
if __name__=='__main__':
    result=inspect(); raw=(json.dumps(result,sort_keys=True,indent=2)+'\n').encode();p=HERE/'evidence_inventory.json'
    if p.exists():assert raw==p.read_bytes()
    else:p.write_bytes(raw)
    for s,v in result.items():
        ts=v['tasks'];print(s,len(ts),'different',sum(x['coverage_pair']!=x['frozen_evidence_pair'] for x in ts))
        for key in ['baseline_score','same_coverage_optimum','preserve_write_types_optimum','unrestricted_optimum']:
            print(key,len([x for x in ts if x[key]>[0,0]]),[(x['task'],x['baseline_score'],x[key]) for x in ts if x[key]>x['baseline_score']])
