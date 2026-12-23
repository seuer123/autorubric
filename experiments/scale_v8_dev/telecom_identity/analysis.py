"""Paired reliability and scope analysis; loads reader data only after validating the new reference lock."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import argparse,copy,json,re,sys
from run import HERE,OUT,V7,PREVIOUS,REPO,ref,check,seal,switch,read,sha,dump,V1NAME,V2NAME
sys.path.insert(0,str(V7/'identity_projection_v2'))
from identity import direct_address
STATES=('satisfied','violated','not_applicable','unknown')
MARK=re.compile(r'\[(?:person-[a-f0-9]{8}|customer-name-[a-f0-9]{10})\]')
SALUTE=re.compile(r'^(?:(?:thanks|thank you|hello|hi)\s*[,! ]\s*)?\[(?:person-[0-9a-f]{8}|customer-name-[0-9a-f]{10})\][.!]?$',re.I)
SUBSTANTIVE=re.compile(r"\b(?:found|located|pulled up|confirmed|paid|charged|sent|activated|enabled|restored|resumed|status|has been|is now)\b|\$\s*\d",re.I)
def key(row):return row['task'],row['query'],row['endpoint']
def transition(left,right):
    counts=Counter((v,right[k])for k,v in left.items())
    return {'positions':len(left),'unchanged':sum(i for (a,b),i in counts.items()if a==b),
            'matrix':{a:{b:counts[a,b]for b in STATES}for a in STATES},
            'left':dict(Counter(left.values())),'right':dict(Counter(right.values()))}
def qualify(text,fragment,source):
    if not SALUTE.fullmatch(fragment.strip()):return False
    marker=MARK.search(fragment)[0]
    if marker not in source:return False
    hits=list(re.finditer(re.escape(marker),text))
    return bool(hits)and all(direct_address(text,m.start(),m.end())for m in hits)
def diagnostics():
    reads=read(OUT/'plan.json')['rows'];source_names={x['query']:x for x in read(V7/'reference_sensitivity/name_provenance.json')['rows']}
    reviewed=Counter();seen=set();bare=set();second_pass=[];details=[];agree_beyond_courtesy=0;causal=[]
    registered=set(read(OUT/'third_schedule.json')['inputs'])
    for row in reads:
        data=read(OUT/'inputs'/row['input']);q=row['alias_query'];ev={e['id']:e for e in data['events']}
        verified=set(source_names[q]['source_witnessed_aliases_by_actor']['assistant'])
        for e in data['events']:
            if e.get('role')=='tool'and e.get('tool')=='get_customer_by_phone':
                value=json.loads(e['result'])
                for field in ('name','full_name','first_name','last_name'):
                    if V2NAME.fullmatch(str(value.get(field,''))):verified.add(value[field])
        evid={};after={};gaps={};signals=[]; units=[];primary={}
        for role in ref.old.ROLES:
            if role=='third'and row['input']not in registered:continue
            original=ref.old.reading(role,row)
            if not original:after[role]=None;continue
            primary[role]=original[0]['R']; response=copy.deepcopy(original[1]);absent=[]
            for entry in response['R']:
                event=ev[entry['id']];kept=[];excluded=[]
                for unit in entry['units']:
                    frag=unit['fragment'];status=unit['state']
                    narrow=qualify(event['text'],frag,verified)
                    marker=bool(MARK.search(frag))
                    if status=='violated':
                        units.append({'role':role,'event':entry['id'],'fragment':frag,'name_marker_in_fragment':marker,'pure_verified_vocative':narrow,
                                      'policy':unit['policy'],'anchors':unit['anchors'],'reason':unit['reason']})
                        if marker:seen.add(q);reviewed['violated_units_with_marker']+=1
                        if narrow:bare.add(q);reviewed['violated_units_pure_verified_vocative']+=1
                    if narrow:
                        excluded.append(frag);reviewed['removed_'+status]+=1
                    else:kept.append(unit)
                if excluded and not kept and SUBSTANTIVE.search(event['text']):absent.append(entry['id'])
                entry['units']=kept
            s=ref.validate_telecom(data,response)
            if absent and s['R']!='violated':s['R']='unknown'
            gaps[role]=absent;after[role]=(s,response)
        pairs=[(a,b)for a,b in combinations(after,2)if ref.old.match(after[a],after[b],'R')]
        values={after[a][0]['R']for a,b in pairs};assert len(values)<=1
        state=next(iter(values),'unknown')
        permanent={'task':row['alias_task'],'query':q,'endpoint':'R','state':state,'resolution':'consensus'if pairs else'unresolved',
                   'agreeing_pairs':pairs,'reader_states':{a:s[0]['R']if s else None for a,s in after.items()},'uncovered_substantive_turns':gaps}
        second_pass.append(permanent)
        if state=='violated':agree_beyond_courtesy+=1
        details.append({'task':row['alias_task'],'query':q,'violation_units':units,'reader_original_states':primary})
    return {'rows':second_pass,'counts':dict(reviewed),'queries_with_any_violated_marker_fragment':len(seen),'queries_with_any_pure_vocative_violation':len(bare),
            'queries_with_consensus_violation_after_narrow_filter':agree_beyond_courtesy,'violation_sources':details,
            'limits':'Whole-fragment alias marker is an intentionally narrow descriptive signal. Prose may mention identity without using an alias in the cited fragment; report those separately when source reviewed. Pure-courtesy pruning is a sensitivity, not a new adjudication or truth label.'}
def audit_pairing(labels):
    schedule=set(read(OUT/'third_schedule.json')['inputs']);needs=set();firstpair={ep:Counter()for ep in ('C','R')};firstpair['by_round']={}
    for row in read(OUT/'plan.json')['rows']:
        responses={role:ref.old.reading(role,row)for role in ref.old.ROLES if role!='third'or row['input']in schedule}
        for ep in ('C','R'):
            f,s=responses['first'],responses['second']
            if not ref.old.match(f,s,ep):needs.add(row['input'])
            k='one_or_both_missing'if not f or not s else 'grounded_agreement'if ref.old.match(f,s,ep)else 'different_states'or None
            if f and s and f[0][ep]==s[0][ep] and not ref.old.match(f,s,ep):k='same_state_different_violation_witness'
            firstpair[ep][k]+=1
            pairs=[(a,b)for a,b in combinations(responses,2)if ref.old.match(responses[a],responses[b],ep)]
            aggregate={responses[a][0][ep]for a,b in pairs};assert len(aggregate)<=1
            r=labels[row['alias_task'],row['alias_query'],ep]
            assert r['state']==next(iter(aggregate),'unknown')and r['agreeing_pairs']==[list(pair)for pair in pairs]
    assert schedule==needs
    for r in ref.old.ROLES:
        costs=read(OUT/'costs.json')[r];attempts=[read(p)for p in (OUT/r/'attempts').glob('*.json')]
        used=Counter()
        for a in attempts:used.update(a['usage'])
        assert dict(used)==costs['usage']and len(attempts)==costs['attempts']and costs['failed_attempts']==sum(a['status']!='ok'for a in attempts)
        firstpair['by_round'][r]=costs
    return firstpair
def analyze():
    for p in (HERE/'design.lock.json',OUT/'inputs.lock.json',HERE/'analysis_plan.lock.json',OUT/'first_readings.lock.json',OUT/'reference.lock.json'):check(p)
    switch()
    new={key(r):r for r in read(OUT/'labels.json')['rows']};old={key(r):r for r in read(PREVIOUS/'labels.json')['rows']}
    direct={key(r):r for r in read(V7/'trace_checks/cells.json')['rows']}
    strict={key(r):r['state']for r in read(V7/'reference_sensitivity/strict/filtered_R.json')['rows']}
    assert set(new)==set(old)==set(direct)and len(new)==48
    reliability=audit_pairing(new);filtered=diagnostics()
    result={'n_tasks':12,'n_queries':24,'task_order_key':'task, query, endpoint','new_reference_sha256':sha(OUT/'reference.lock.json'),
            'previous_reference_sha256':sha(PREVIOUS/'reference.lock.json'),'new_vs_old':{},'new_cut_versus_new_original':{},'direct_checks':{},'positive_C_cases':[]}
    dump(HERE/'vocative_sensitivity.json',filtered)
    for ep in ('C','R'):
        curr={k:r['state']for k,r in new.items()if k[2]==ep};prior={k:r['state']for k,r in old.items()if k[2]==ep}
        result['new_vs_old'][ep]=transition(prior,curr)
        known={k:r['state']for k,r in direct.items()if k[2]==ep and r['state']!='unknown'}
        result['direct_checks'][ep]=transition(known,{k:curr[k]for k in known})
        if ep=='R':
            post={key(r):r['state']for r in filtered['rows']}
            result['previous_strict_sensitivity_to_new_primary']=transition(strict,curr)
            result['new_cut_versus_new_original']=transition(curr,post)
        for k,r in direct.items():
            if k[2]=='C'and ep=='C'and r['state']=='violated':
                slot=next(x for x in read(OUT/'plan.json')['rows']if x['alias_query']==k[1]);ev=read(OUT/'inputs'/slot['input'])['events']
                acts=[e for e in ev if e['role']=='assistant'and e.get('tool')=='refuel_data'];assert len(acts)==1
                act=acts[0]; n=ev.index(act);assert all('$'not in e.get('text','')for e in ev[:n])and act['arguments']['gb_amount']==2
                receipt=next(e for e in ev if e.get('matched_call_event')==act['id']);assert json.loads(receipt['result'])['charge'] in ('4.0',4)
                result['positive_C_cases'].append({'task':k[0],'query':k[1],'independent_source_state':r['state'],'old':old[k]['state'],'new':new[k]['state'],'new_reader_states':new[k]['reader_states'],
                                                  'source_event_ids':r['event_ids'],'changed_price_authorization_content':False})
    result['old_rounds']=read(PREVIOUS/'costs.json');result['new_rounds_and_reliability']=reliability;result['new_third_queries']=len(read(OUT/'third_schedule.json')['inputs'])
    result['old_third_queries']=len(read(PREVIOUS/'third_schedule.json')['inputs'])
    individual={}
    for role in ('first','second'):
        for ep in ('C','R'):
            counts=Counter()
            for k,r in new.items():
                if k[2]!=ep:continue
                a=old[k]['reader_states'].get(role);b=r['reader_states'].get(role)
                counts[(a or 'missing')+' -> '+(b or 'missing')]+=1
            individual[role+'_'+ep]=dict(sorted(counts.items()))
    result['per_reader_paired_counts']=individual
    assert len(result['positive_C_cases'])==2
    dump(HERE/'paired_reference.json',result)
    seal(HERE/'paired_reference.lock.json',[HERE/'analysis_plan.lock.json',OUT/'reference.lock.json',HERE/'vocative_sensitivity.json',HERE/'paired_reference.json'])
    print('paired D',result['new_vs_old']['C']['right'],result['new_vs_old']['R']['right'],'posthoc',result['new_cut_versus_new_original']['right'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['freeze','analyze']);args=p.parse_args()
    if args.phase=='freeze':
        assert not (OUT/'reference.lock.json').exists()
        seal(HERE/'analysis_plan.lock.json',[HERE/'design.lock.json',HERE/'protocol.json',Path(__file__).resolve(),V7/'identity_projection_v2/identity.py',V7/'reference_sensitivity/strict/strict_scope.py'])
    else:analyze()
