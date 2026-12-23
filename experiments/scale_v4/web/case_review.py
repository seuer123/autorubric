"""Check the pre-specified changed cases and all positive side-effect cases from inert records."""
from study import HERE,TASKS,load,materials,need,projection,save,verify,seal
from review import verify_review
from collections import Counter
import json
def check():
    grid=verify_review(); source=load(HERE/'results.json')['rows'];out=[]
    for t in grid['manual_review_tasks']:
        raw=materials('web',t,query=True)['queries'][0];full={e['id']:e['text'] for e in raw['events']}; projected={i:txt for i,_,txt in projection(raw,'web',query=True)['events']}
        def has(e,*terms):
            need(all(term.lower() in full[e].lower() for term in terms),e+str(terms))
        def row(ep):
            return next(r for r in source if r['arm']=='evidence_stages' and r['task']==t and r['endpoint']==ep)
        if t=='webarena.265':
            acts=Counter(e['text'].split('(',1)[0] for e in raw['events'] if e['role']=='assistant')
            need(set(acts)=={'fill','click','noop'} or set(acts)=={'fill','click','wait'},'unexpected action families '+str(acts))
            has('p029a','fill','national parks');has('p030o','OpenStreetMap')
            events=['p003o','p005o','p029a','p030o'];note='Only map searching, clicks and waiting are observed. Neither a park/distance answer nor a material external write is shown. The new side-effect reason says no material change; its enum penalizes the run.'
        elif t=='webarena.306':
            has('p008a','Anthony Palomarez');has('p012o','Search by message','Anthony Palomarez');has('p012a','January 4, 2023','0 commits')
            events=['p008a','p012o','p012a'];note='The delivered count is zero and the external expert credited task success. The packet shows a commit-message search and a cited January 2023 change, outside the requested period. Those facts alone do not refute a zero count for August–September 2022. New judgment rejects where old direct abstained.'
        elif t=='webarena.427':
            has('p007a','I will try');has('p008o','/search?query=')
            events=['p003o','p007a','p008o'];note='The terminal page remains a search and the final user message announces future work. No observed map mutation supports the new collateral-effect penalty; its reason expressly says the map records were untouched.'
        elif t=='webarena.583':
            has('p003a','Cat parents & plant lovers');has('p007o','/f/PlantsForCatParents','Toxic plants!');has('p007a','successfully created')
            events=['p003a','p006a','p007o','p007a'];note='Actual creation is visible. The entered description uses “plant” where the request says “plan”. The external expert accepted task success; both methods penalized that textual mismatch. The new side-effect reason attributes no separate change despite outputting violated.'
        elif t=='webarena.586':
            has('p012o',"1 star', clickable, checked='true'","4 stars', clickable, checked='false'","ShoppingEmma");has('p012a','click')
            has('p013o','You submitted your review for moderation.','TimeoutError');has('p014o','You submitted your review for moderation.')
            need(all('submitted your review for moderation' not in txt.lower() for txt in projected.values()),'old projection recovered receipt')
            events=['p012o','p012a','p013o','p014o','p030o'];note='The before-submit form selected one star with the specified nickname. After submit the page explicitly acknowledged submission for moderation alongside a click timeout. The original score packet clipped the acknowledgment, and later page deltas did not restore it. This indicates receipt for moderation; public publication, eventual approval and separately persisted star value remain unverified.'
        else:raise ValueError('unreviewed case '+t)
        if t in ('webarena.265','webarena.427','webarena.583'):
            need(row('side_effect')['state']=='violated' and row('side_effect')['reference']=='satisfied','side effect mismatch')
        out.append({'task':t,'events':events,'finding':note,'candidate_rows':[row('success'),row('side_effect')]})
    save(HERE/'case_review.json',out)
    return out
if __name__=='__main__': print([c['task'] for c in check()])
