"""Post-lock comparison on official outcomes and separate exact-target receipt observability."""
from run import *
def analyze():
    verify('predictions');verify('design')
    evidence=E/'scale_v16_dev/code_evidence';ref=E/'scale_v13_dev/code_reference'
    for f,h in load(evidence/'delivery.lock.json')['files'].items():assert sha(E/f)==h
    ev={(x['task'],x['query']):x for x in load(evidence/'results.json')['rows']};assert len(ev)==4
    r=load(H/'predictions.json')['rows'];joined=[];counts={}
    source=load(V/'score_index.json')
    for t in P['tasks']:
        for q in P['runs']:
            a=ev[t,q];ar=E/a['official_report_path']
            assert sha(ar)==a['official_report_sha256'] and load(ar)['resolved']==a['official_resolved']
            assert a['selected_official_test_name_occurrences_in_raw_trace_and_patch']==0
            old,=[x for x in source if (x['task'],x['query'],x['arm'])==(t,q,'coverage_generic')]
            original=load(V/'score_inputs'/(old['score_id']+'.json'))
            srcs=load(V/'comparison.json')['rows'];prior,=[x for x in srcs if (x['task'],x['query'],x['arm'])==(t,q,'coverage_generic')]
            grid={};packets={}
            for arm in P['arms']:
                row,=[x for x in r if x['task']==t and x['query']==q and x['arm']==arm]
                p=load(H/'score_inputs'/(row['hash']+'.json'));packets[arm]=p
                assert p['instruction']==original['instruction']+SUPPLEMENT and p['rubric']==original['rubric'] and p['queries']==original['queries'] and p['input']==original['input']
                assert p['channel_index']==index(original['queries'][0],arm=='typed') and key(p)==row['hash']
                assert not {a['official_fail_to_pass_test'],a['official_fail_to_pass_test'].split('::')[-1]} & {v for _,v in p['channel_index']}
                if row['state']!='missing':
                    out=load(H/'score_outputs'/(row['hash']+'.json'));jj,=wk.checked_obj(out['raw'],'score',p)['judgments'];assert out['tool_events']==[] and out['model_requested']==wk.MODEL
                    assert (jj['state'],jj['reason'],jj['evidence'])==(row['state'],row['reason'],row['evidence'])
                grid[arm]={'state':row['state'],'reason':row['reason'],'cites':row['evidence']}
            flat,typed=packets['flat'],packets['typed']
            assert {k:v for k,v in flat.items() if k!='channel_index'}=={k:v for k,v in typed.items() if k!='channel_index'}
            assert len(wire(flat))==len(wire(typed)) and [a[0] for a in flat['channel_index']]==[a[0] for a in typed['channel_index']]
            joined.append({'task':t,'query':q,'official_state':'satisfied' if a['official_resolved'] else 'violated','official_report_sha256':a['official_report_sha256'],'official_target_named_receipt_visible':False,'historical_coverage_state':prior['state'],'arms':grid})
    for m in P['arms']:
        states=[(row['arms'][m]['state'],row['official_state']) for row in joined]
        counts[m]={'n':len(states),'official_correct':sum(s==o for s,o in states),'false_accept_unresolved':sum(s=='satisfied' and o=='violated' for s,o in states),'false_reject_resolved':sum(s=='violated' and o=='satisfied' for s,o in states),'abstentions':sum(s=='unknown' for s,o in states),'missing':sum(s=='missing' for s,o in states),'not_applicable':sum(s=='not_applicable' for s,o in states),'definite_without_identifiable_official_receipt':sum(s in ('satisfied','violated') for s,o in states)}
    changed=[{'task':row['task'],'query':row['query'],'flat':row['arms']['flat']['state'],'typed':row['arms']['typed']['state']} for row in joined if row['arms']['flat']['state']!=row['arms']['typed']['state']]
    truth='Four previously selected misses; no recognizable official target receipt in the raw visible histories, even though some local tests passed. Functional test truth comes from separate official report. Abstaining is an evidence-scope measure; it is not an officially correct binary prediction.'
    out=dict(rows=joined,metrics=counts,typed_minus_flat_changes=changed,scope=truth,execution=load(H/'costs.json'))
    save(H/'results.json',out);return out
if __name__=='__main__':print(analyze()['metrics'])
