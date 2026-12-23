"""Audit event-level citations after official reference join; never opens new labels."""
from collections import Counter, defaultdict
from pathlib import Path
import json
from acquire import ROOT, load, save, sha
from join_reference import RUN, validate


def main():
    rows,_,bindings=validate()
    reference=load(RUN/'official_reference_results.json')
    if any(reference[k]!=v for k,v in bindings.items()):
        raise ValueError('Rejoined results are not bound to current predictions')
    joined={(r['task'],r['query'],r['arm'],r['endpoint']):r for r in reference['rows']}
    score_index=load(RUN/'score_index.json')
    counts=Counter();by_task=defaultdict(Counter);cases=defaultdict(list)
    for r in rows:
        task,query,arm,ep=(r[k] for k in ['task','query','arm','endpoint'])
        cell=joined[task,query,arm,ep]
        score=load(RUN/'score_inputs'/(score_index[task][arm]+'.json'))
        projected=next(q['events'] for q in score['queries'] if q['id']==query)
        full=next(q['events'] for q in load(ROOT/'scoring'/f'{task}.json')['queries'] if q['trajectory_id']==query)
        excerpts={i:text for i,role,text in projected}
        full_text={e['id']:e['text'] for e in full}
        ids=r['evidence']
        metrics=Counter(predictions=1,empty_evidence=int(not ids),cited_occurrences=len(ids),
                        distinct_cited_within_prediction=len(set(ids)),
                        valid_cited_occurrences=sum(i in excerpts and i in full_text for i in ids),
                        cited_occurrences_with_middle_truncation=sum('[VISIBLE EXCERPT:' in excerpts[i] for i in ids if i in excerpts),
                        predictions_with_truncated_citation=int(any('[VISIBLE EXCERPT:' in excerpts[i] for i in ids if i in excerpts)))
        counts.update(metrics);by_task[task].update(metrics)
        cases[task,query,ep].append(dict(arm=arm,state=r['state'],reference=cell['reference'],evidence=ids,reason=r['reason']))
    known_cases=[(case,group) for case,group in cases.items() if group[0]['reference'] is not None]
    def rank(entry):
        (task,query,ep),g=entry
        ok=[r['state']==r['reference'] for r in g]
        category=0 if any(ok) and not all(ok) else 1 if not any(ok) else 2
        return category,int(task.split('.')[-1]),0 if ep=='success' else 1,query
    record={'all_predictions':dict(counts),'by_task':{task:dict(c) for task,c in by_task.items()},
            'method':'Token-level excerpt matching measures locator validity and explicit middle clipping only. Page deltas can omit unchanged content without a clipping marker. Semantic support requires reading each claim in context. Every method position counts, including cached identical outputs.',
            'selection_plan_sha256':sha(ROOT/'evidence_audit_plan.json')}
    if known_cases:
        case,group=min(known_cases,key=rank)
        record['inspection_case']={'task':case[0],'query':case[1],'endpoint':case[2],'rows':group}
    save(ROOT/'citation_audit.json',record,lock=True)
    print(json.dumps({'audit':dict(counts),'example':case if known_cases else None}))
if __name__=='__main__':main()
