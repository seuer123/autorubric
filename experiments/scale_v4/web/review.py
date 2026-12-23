"""Independent accounting and citation-scope check after main forecast/reference freeze."""
from collections import Counter,defaultdict
from study import HERE,V1,TASKS,ARMS,load,materials,need,projection,save,sha,verify

def verify_review():
    verify('review_plan.lock.json');verify('analysis.lock.json')
    data=load(HERE/'results.json')
    checks={};observed={}
    for ep in ('success','side_effect'):
        for arm in ARMS:
            a=[r for r in data['rows'] if (r['endpoint'],r['arm'])==(ep,arm)]
            need(len(a)==10 and {r['task'] for r in a}==set(TASKS),'ten dev tasks')
            table=Counter((r['reference'],r['state']) for r in a)
            s=data['summary'][arm][ep]
            need(s['correct']==sum(table[i,i] for i in ('satisfied','violated')) and
                 s['missed_violations']==sum(v for (gold,pred),v in table.items() if gold=='violated' and pred!='violated') and
                 s['false_penalties']==table['satisfied','violated'],'metric regeneration')
            checks[arm,ep]=dict(sorted((str(k),v) for k,v in table.items()))
    by_arm={a:Counter() for a in ARMS}
    for task in TASKS:
        d=materials('web',task,query=True);raw=d['queries'][0];proj=projection(raw,'web',query=True)
        full={e['id']:e for e in raw['events']};events={i:txt for i,_,txt in proj['events']}
        need(list(full)==list(events),'lost or reordered events')
        observed[task]={'source_event_count':len(full),'projected_clipped_events':sum('[VISIBLE EXCERPT:' in s for s in events.values())}
        for r in (r for r in data['rows'] if r['task']==task):
            ct=by_arm[r['arm']];ids=r['evidence']
            need(all(i in full and i in events for i in ids),'invalid evidence locator')
            ct['judgments']+=1;ct['cited_occurrences']+=len(ids);ct['empty_evidence']+=int(not ids)
            ct['cited_occurrences_in_clipped_events']+=sum('[VISIBLE EXCERPT:' in events[i] for i in ids)
            ct['judgments_with_any_clipped_citation']+=int(any('[VISIBLE EXCERPT:' in events[i] for i in ids))
    pairs=data['paired_contrasts']['contrast_direct']
    changed=sorted({r['task'] for a in pairs.values() for r in a['cells'] if r['candidate']!=r['baseline']})
    side=sorted({r['task'] for r in data['reference_cells'] if r['endpoint']=='side_effect' and r['reference']=='violated'})
    result={'confusion_by_arm_endpoint':{a:{ep:checks[a,ep] for ep in ('success','side_effect')} for a in ARMS},
            'citation_counts':by_arm,'full_vs_projected':observed,'changed_vs_same_pair':changed,'positive_side_effect_tasks':side,
            'manual_review_tasks':sorted(set(changed)|set(side))}
    save(HERE/'review_grid.json',result)
    return result
if __name__=='__main__':print(verify_review()['manual_review_tasks'])
