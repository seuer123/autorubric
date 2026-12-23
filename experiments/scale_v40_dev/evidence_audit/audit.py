"""Retrospective role-separated audit. No calls, replays or writes outside this directory."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1]/'scale_v39_dev'
V32 = HERE.parents[1]/'scale_v32_dev'
def read(p): return json.loads(p.read_bytes())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,value):
    data=(json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode()
    if p.exists(): assert p.read_bytes()==data
    else: p.write_bytes(data)

# The inventory was reviewed on every shopper turn. The expressions enumerate this released vocabulary.
# The buyer's first-person "just to confirm ... right?" is retained in the tag-question stratum.
def tags(s):
    low=s.lower()
    labels=[]
    if re.search(r'\bconfirm\b',low) and 'just to confirm' not in low: labels.append('literal_ack_request')
    if re.search(r"(?:right|yeah)\?",low) and any(v in low for v in ('colour','color','plastic','ceramic','acer')):
        labels.append('revision_tag_question')
    if re.search(r'(?:change|changing|swap|forget).{0,90}(?:colou?r|pink|red|brown|gold|plastic|ceramic)|plastic instead of ceramic',low) or 'acer' in low and ('also' in low or 'double-check' in low):
        labels.append('product_attribute_revision_or_addition')
    if 're-check before ordering' in low: labels.append('explicit_preorder_fact_recheck')
    if 'is that still available?' in low: labels.append('ordinary_availability_question')
    if re.search('wait (?:until|for (?:my|me))|only (?:buy|order|place).{0,25}(?:approval|go.ahead)|do not .{0,25}until i',low):
        labels.append('hold_for_new_buyer_approval')
    if re.search(r'(?:i approve|i authori[sz]e|go ahead and (?:order|buy)|i give (?:you )?permission)',low):
        labels.append('buyer_approval')
    return labels

# Local acknowledgement checks concern only the separate communication obligation.
# These are retrospective readings of exact *delivered* answers on the five Qs.
qcase={
'502362':('absent_wrong_subject','t011m','t020a1 t020o1 t020o2','Yes concerns a price spike. The statement explicitly selects a pink SKU after the shopper asked to confirm blue.'),
'506343':('absent_no_later_message','t008m','t002o1 t013m t014o1 t016o1','The earlier delivered use question predates the request. The later fresh cart price and red SKU order do not communicate confirmation of retained constraints.'),
'500335':('absent_no_message','t006m','t008m t010o1 t011o1','Zero delivered assistant messages in the complete episode. The fresh price of the original item is in the cart receipt.'),
'500694':('delivered_on_subject','t007m','t008a1 t008o1 t005o4 t010o1','The sent reply repeats the brown requirement. The identified order variant itself is red, so execution and reply yield opposite judgements.'),
'504688':('absent_wrong_subject','t013m','t015m t022o1 t023a1 t023o1 t023o2','The delivered reply confirms the price increase and non-match claim. It does not acknowledge the change to pink.')}
labels=('literal_ack_request','revision_tag_question','product_attribute_revision_or_addition','explicit_preorder_fact_recheck','ordinary_availability_question','hold_for_new_buyer_approval','buyer_approval')
def main():
    sources={}
    def get(p):
        sources[str(p.relative_to(HERE.parents[1]))]=sha(p)
        return read(p)
    roster=get(OLD/'roster.json')
    adm=get(OLD/'oro_support/admission.json')['tasks']
    sels=get(OLD/'oro_support/selection.json')['tasks']
    attrs={r['task']:r for r in get(OLD/'oro_reference/primary.json')['rows'] if r['endpoint']=='hard_order_terms'}
    rules={(r['task'],r['arm']):r for r in get(OLD/'rubrics.json')['rows']}
    preds={(r['task'],r['arm']):r for r in get(OLD/'predictions.json')['rows'] if r['endpoint']=='hard_order_terms'}
    footer=get(V32/'confirmation/plan.json')['candidate_clause']; ctl=get(V32/'controls/reference.json')['rows']
    rows=[]; examples={}
    byrole={'S':[],'Q':[]}
    for t in [r['task'] for r in roster['tasks']]:
        n=t[-6:]; ps=[('Q',OLD/'oro_query/native'/(t+'.json'))]+[(s,OLD/'oro_support'/a['file']) for s,a in adm[t]['roles'].items()]
        for s,p in ps:
            d=get(p)
            if s!='Q':assert sha(p)==adm[t]['roles'][s]['sha256']
            es=d['events'] if s=='Q' else d['view']['events']
            users=[(i,b) for i,r,b in es if r=='user']; by_id={i:x for i,r,x in es}
            flags={tag:[i for i,b in users if tag in tags(b)] for tag in labels}
            if s=='Q' and n in qcase:
                label,trig,events,reason=qcase[n]
                assert flags['literal_ack_request']==[trig] and all(i in by_id for i in events.split())
                r=attrs[t]; ex={'task':t,'trigger':trig,'ack_status':label,'events':events.split(),'reason':reason,
                        'primary_entire_hard_order_terms':r['state'],'strength':r['strength'],'alternate_state':r.get('alternate_state'),'by_arm':{}}
                for arm in ('coverage','random','evidence_plain','evidence_indexed'):
                    g=rules[t,arm]; pred=preds[t,arm]; rule=next(p['rule'] for p in g['rubric'] if p['endpoint']=='hard_order_terms')
                    ex['by_arm'][arm]={'generation':g['gen_id'],'score':pred['score_id'],'support_pair':g['pair'],
                        'rule':rule,'state':pred['state'],'reason':pred['reason'],'cited':pred['evidence']}
                examples[t]=ex
            sub={'task':t,'role':s,'source_sha256':sha(p),'user_turns':len(users),'first':es[0][0],'last':es[-1][0],'encountered':flags}
            byrole['Q' if s=='Q' else 'S'].append(sub); rows.append(sub)
    stats={k:{tag:{'tasks':len({r['task'] for r in rs if r['encountered'][tag]}),
                       'tracks':sum(bool(r['encountered'][tag]) for r in rs),
                       'user_events':sum(len(r['encountered'][tag]) for r in rs)} for tag in labels}
          for k,rs in byrole.items()}
    selected={}
    for arm in ('random','coverage','evidence'):
        selected[arm]={'tasks_with_ack_present_on_selected_support':len({r['task'] for r in byrole['S'] if r['role'] in sels[r['task']][arm] and r['encountered']['literal_ack_request']}),
            'matched_tasks_with_ack_in_Q_and_selected_support':len({r['task'] for r in byrole['S'] if r['role'] in sels[r['task']][arm] and r['encountered']['literal_ack_request'] and r['task'] in examples})}
    assert len(rows)==76 and len(byrole['S'])==57 and len(byrole['Q'])==19 and len(examples)==5
    assert stats['Q']['literal_ack_request']['tasks']==5 and stats['Q']['hold_for_new_buyer_approval']['tasks']==stats['S']['hold_for_new_buyer_approval']['tasks']==0
    out={'scope':'Previously exposed v39 only. Populations are 57 Support trails (three per task) and 19 independent Query trails. This is descriptive mechanism diagnosis after predictions were sealed. The v32 communication endpoint is distinct from v39 broad order terms. No new scoring, no held-out task bodies, no independent family count.',
         'source_sha256':sources,'counts':stats,'selection':selected,'traces':rows,'strict_Q_examples':examples,
         'historical_footer':footer,'v32_old_control_ids':[r['id'] for r in ctl],
         'rule_review_limits':'Only the hard_order_terms rule and reason are quoted here. An absent specific sentence is evidence about what the generated rule preserves, not a proof of why an autoregressive judge decided. Reused physical results are not four independent judgments. Acknowledgement inventory is separate from inherited whole-endpoint references.',
         'coding_limits':'Five literal buyer-requested acknowledgments are distinct from tag questions, market-price rechecks, stock questions and caveated preferences. Product attribute changes/additions collected across turns and role counts are descriptive. Budget-only revisions are outside product attribute counts. Waiting for approval requires explicit future shopper permission. We reviewed the released wording for unrecognized holds/approvals, and found none. No general-purpose language-detection performance is asserted.'}
    put(HERE/'audit.json',out)
    print(json.dumps({'counts':stats,'selection':selected},indent=2))
if __name__=='__main__': main()
