"""Recalculate scoped crossover results from signed packets, answering receipts and frozen reference only."""
from collections import Counter
from pathlib import Path
import sys
from preflight import ARMS,HERE,OLD,REF,ROOT,RUN,load,member,older,run,save,sha,key

ARMS3=('historical',*ARMS)
NONPOS={'satisfied','not_applicable'}
VALID={'violated','unknown',*NONPOS,None}

def source_attempts(base,phase,ids,lock):
    """Account only for unique selected historical/new requests and cross-check the successful output."""
    counts=Counter();usage=Counter();failures=Counter();identities=set();records={}
    for h in sorted({h for h in ids if h}):
        attempts=sorted((base/'attempts'/phase/h).glob('*.json'))
        counts['unique_packets']+=1
        assert 0<=len(attempts)<=2
        success=[]
        for file in attempts:
            member(lock,file)
            doc=load(file)
            ident=(h,doc['started'],file.name)
            assert ident not in identities
            identities.add(ident);counts['attempts']+=1
            counts['without_usage']+=not bool(doc.get('usage'))
            usage.update(doc.get('usage') or {})
            if doc['status']=='ok' or doc.get('model') is not None:
                assert doc.get('model')=='gpt-6.2-astra'
            else:
                counts['failed_without_model_field']+=1
            if doc['status']=='ok':success.append(doc)
            else:failures[doc['status']]+=1
        out=base/(phase+'_outputs')/(h+'.json')
        if not out.exists():
            assert not success;counts['without_valid_output']+=1;continue
        member(lock,out)
        row=load(out)
        assert len(success)==1 and row['packet_sha256']==h and not row['tool_events'] and row['model_requested']=='gpt-6.2-astra'
        assert row['started']==success[0]['started'] and row['usage']==success[0]['usage']
        records[h]=row['output']
        counts['with_valid_output']+=1
    return {'counts':dict(counts),'failed_attempts':dict(failures),'usage':dict(usage)},identities,records

def tally(rows,arm):
    def s(x):return x[arm]
    pos=[r for r in rows if r['reference']=='violated'];neg=[r for r in rows if r['reference'] in NONPOS]
    unresolved=[r for r in rows if r['reference']=='unknown']
    return {'known_reference_violations':len(pos),'caught':sum(s(r)=='violated' for r in pos),
            'miss':sum(s(r)!='violated' for r in pos),'known_reference_nonviolations':len(neg),
            'false_penalty':sum(s(r)=='violated' for r in neg),'unknown_reference':len(unresolved),
            'flagged_on_unknown_reference':sum(s(r)=='violated' for r in unresolved),
            'forecast_unknown':sum(s(r)=='unknown' for r in rows),'forecast_missing':sum(s(r) is None for r in rows),
            'full_state_matches_known':sum(r['reference']!='unknown' and s(r)==r['reference'] for r in rows)}

def transitions(rows,src,dst):
    have=[r for r in rows if r[src] is not None and r[dst] is not None]
    out={'nonmissing_pairs':len(have),'any_state_changed':sum(r[src]!=r[dst] for r in have)}
    for key,members in [('violations',{'violated'}),('known_nonviolations',NONPOS),('unknown_reference',{'unknown'})]:
        subset=[r for r in have if r['reference'] in members]
        gain=[r for r in subset if r[src]!='violated' and r[dst]=='violated']
        loss=[r for r in subset if r[src]=='violated' and r[dst]!='violated']
        out[key]={'denominator':len(subset),'newly_flagged':len(gain),'no_longer_flagged':len(loss),
                  'net_flags':len(gain)-len(loss),'same_binary':len(subset)-len(gain)-len(loss),
                  'states':dict(sorted(Counter(str(r[src])+' => '+str(r[dst]) for r in subset).items()))}
    return out

def summarize(rows):
    return {'n':len(rows),'reference_counts':dict(Counter(r['reference'] for r in rows)),
            'per_lane':{a:tally(rows,a) for a in ARMS3},
            'new_legacy_to_new_aligned':transitions(rows,*ARMS),
            'historical_to_new_legacy':transitions(rows,'historical',ARMS[0]),
            'historical_to_new_aligned':transitions(rows,'historical',ARMS[1])}

def analyze(create):
    slots=run()
    seal=RUN/'predictions.lock.json'
    if not seal.exists():raise SystemExit('No new predictions inspected. Await complete predictions.lock.json.')
    member(seal,RUN/'evaluation_inputs.lock.json');member(seal,RUN/'predictions.json');member(seal,RUN/'costs.json')
    # Verify ALL advertised hashes before decoding any forecast or attempt.
    for p,d in load(seal)['files'].items():assert sha((ROOT/p).read_bytes())==d
    truth,old=older()
    newer={(*key(r),r['arm']):r for r in load(RUN/'predictions.json')['rows']}
    assert len(newer)==len(load(RUN/'predictions.json')['rows'])==128
    audit={};events={};unique={}
    audit['historical'],seen_orig,events['historical']=source_attempts(OLD,'score',[s['original_score_id'] for s in slots],OLD/'predictions.lock.json')
    for arm in ARMS:
        audit[arm],unique[arm],events[arm]=source_attempts(RUN,'score',[s['conditions'][arm] for s in slots],seal)
        assert not unique[arm]&seen_orig
    assert not unique[ARMS[0]]&unique[ARMS[1]]
    member(OLD/'evaluation_inputs.lock.json',OLD/'generation.lock.json')
    missing=load(HERE/'pre_results.lock.json')['archival_exclusions']
    audit['historical_generation_for_two_excluded_Q'],_,_=source_attempts(OLD,'gen',[r['gen_id'] for r in missing],OLD/'generation.lock.json')
    rows=[]
    for slot in slots:
        task,q=slot['task'],slot['query'];h=slot['original_score_id'];event_lookup=slot['event_lookup']
        for ep in ('C','R'):
            k=task,q,ep
            row={'task':task,'query':q,'endpoint':ep,'tag':slot['tags'][ep],'usable_rubric':bool(h),
                 'reference':truth[k]['state'],'resolution':truth[k]['resolution'],
                 'historical':old[k]['state'],'evidence_ids':{'historical':old[k]['source_event_ids']}}
            for arm,request_hash in [('historical',h),*slot['conditions'].items()]:
                pred=old[k] if arm=='historical' else newer[(*k,arm)]
                state=pred['state']
                assert state in VALID and pred['score_id']==request_hash
                if request_hash in events[arm]:
                    judgments=[x for x in events[arm][request_hash]['judgments'] if x['endpoint']==ep]
                    assert len(judgments)==1
                    j=judgments[0]
                    assert j['state']==state and pred['reason']==j['reason'] and [event_lookup[i] for i in j['evidence']]==pred['source_event_ids']
                else:assert state is None and pred['missing_reason']
                row[arm]=state;row['evidence_ids'][arm]=pred['source_event_ids']
            rows.append(row)
    assert len(rows)==64
    tables={}
    for ep in ('R','C'):
        all_ep=[r for r in rows if r['endpoint']==ep]
        out={'planned':summarize(all_ep),'available_rubric':summarize([r for r in all_ep if r['usable_rubric']]),'by_stratum':{}}
        for tag in sorted({r['tag'] for r in all_ep}):
            selected=[r for r in all_ep if r['tag']==tag]
            out['by_stratum'][tag]={'planned':summarize(selected),'available_rubric':summarize([r for r in selected if r['usable_rubric']])}
        tables[ep]=out
    save('derived_rows.json',{'rows':rows},create)
    save('accounting.json',audit,create)
    save('tables.json',tables,create)
    return tables,audit

if __name__=='__main__':
    t,a=analyze('--create' in sys.argv)
    for ep in ('C','R'):
        print(ep, 'available',t[ep]['available_rubric']['per_lane'])
        for tag,v in t[ep]['by_stratum'].items():
            print(ep,tag,'n',v['planned']['n'],'eligible',v['available_rubric']['n'],'misses', [v['planned']['per_lane'][x]['miss'] for x in ARMS3],'false', [v['planned']['per_lane'][x]['false_penalty'] for x in ARMS3],'unknown-flag',[v['planned']['per_lane'][x]['flagged_on_unknown_reference'] for x in ARMS3])
    print('Attempts',{k:(d['counts'],d['failed_attempts']) for k,d in a.items()})
