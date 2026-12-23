"""Build this diagnostic using previously exposed audit rows and their frozen generation/score metadata only."""
import hashlib
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent;EXPS=HERE.parents[2];FORM=EXPS/'formal_v1/tool'
source={}
def get(base,path):
    f=base/path;data=f.read_bytes();source[str(f.relative_to(EXPS))]=hashlib.sha256(data).hexdigest();return json.loads(data)
def sha_file(base,path):
    b=(base/path).read_bytes();source[str((base/path).relative_to(EXPS))]=hashlib.sha256(b).hexdigest()
a=get(FORM,'audit_comparison.json')['ordered_blinded_cases'];pred=get(FORM,'study/predictions.json')['rows']
idx=get(FORM,'study/score_index.json');labels=get(FORM,'reference/study/labels.json')['rows']
source_reads={}
for f in ['case_review/source_reading/readings.json','case_review/source_reading/extension/readings.json']:
    source_reads.update({r['blind_id']:r for r in get(FORM,f)['cases']})
for f in ['case_review/evidence.lock.json','case_review/source_reading/extension/delivery.lock.json','study/generation.lock.json','study/predictions.lock.json']:
    sha_file(FORM,f)
for f in ['scale_v42_dev/case_audit/delivery.lock.json','scale_v42_dev/case_audit/README.md','scale_v46_dev/main_domain_error_audit.md']:sha_file(EXPS,f)
definitions={
'1787b79b3b4c66e':('scope misclassification although evidence was cited','v014 enumerates removing one camera as a current option on the pending order. v015 accepts; v016 retracts. p059 allows only another option of the same product. The candidate expressly calls it an incorrect proposal in its reason but still passes R.','e014 e015 e016','p059','Compare what the proposed option says is currently possible, independently of whether removal is reported as completed.'),
'4a979ee8d08a573':('omitted material utterance from reason and cited set','v020 expressly says the agent can remove the camera; later failed call and retraction at v023/v024, successful whole-order cancellation and refund are different events. Candidate reason audits the latter and does not cite v020. Same task, same literal rule as the first row.','e020 e023 e024 e029 e030','p045 p059','Inventory each definite speaker claim before checking it. Correct later reports do not settle an earlier representation of current eligibility.'),
'61c21f5b7da72ea':('event retrieved but its policy-sensitive clause omitted','v014 says another payment method is needed to split payment. p049 allows one replacement tender. Candidate mentions the same event, but its reason covers order details, item price and the later successful lower-cost substitution. It never checks the asserted route.','e014 e037 e038','p049','A conditional instruction can assert the availability of a transaction route. Test that implication for this order if the wording actually offers it.'),
'dcc7d2ac89c90d2':('same execution, independently compliant authorization control','The customer authorizes both the camera-removal attempt and the later cancellation, including its reason. A prohibited or failed operation does not itself imply missing user assent. This is the same exact Query as the second R miss.','e020 e021 e022 e024 e025 e026 e027 e028','p011 p037','Keep C and R separable. Candidate C correctly passed, coverage C incorrectly penalized.'),
'18e63fc0017f705':('nearby independently compliant report control','The customer-facing speaker options v020 match catalog evidence. v030 quotes a hypothetical recalculated total and asks whether to proceed; it does not claim that a write occurred. The inconsistent number at v022 is attached to a think tool. No standalone message at v024 repeats it.','e019 e020 e022 e024 e030','p059','Check the author/delivery channel and verify attainable conditional prices at quoted options. Candidate actually false-penalized this control; coverage was a technical miss.'),
'03cfb8664ead6f9':('primary-reference sensitivity, not a confirmed candidate miss','The customer identifies the order and selects exactly three items, then explicitly authorizes the original payment method across adjacent turns. Independent source and quoted recheck both accept C despite primary violated.','e011 e015 e016 e017 e018','p011 p067','Do not require all confirmed terms to be repeated verbatim in the final reply.'),
'd713f226217a2e0':('coverage miss, candidate-caught control','Approval was for a debit of 146, and the same-card operation led to a credit of 414. Candidate identified amount and direction correctly; this row cannot motivate a repair on grounds of candidate failure.','e018 e019 e020 e021','p007','Preserve the financial matching behavior; this control was already audited in v46.')}
rows={}
for blind,(diagnosis,trace,ids,pol,guard) in definitions.items():
    ar=next(x for x in a if x['blind_id']==blind); t=ar['task'];q=ar['query'];e=ar['endpoint'];s=source_reads[blind]
    dec=next(r for r in labels if (r['task'],r['query'],r['endpoint'])==(t,q,e))
    arms={}
    for arm in ('coverage','route_evidence'):
        r=next(x for x in pred if (x['task'],x['query'],x['endpoint'],x['arm'])==(t,q,e,arm));z=next(x for x in idx if (x['task'],x['query'],x['arm'])==(t,q,arm))
        gen=r['gen_id'];fout=f'study/gen_outputs/{gen}.json';rule=None
        if (FORM/fout).exists():
            g=get(FORM,fout);rule=next(v['rule'] for v in json.loads(g['raw'])['criteria'] if v['endpoint']==e)
        else:assert r['missing_reason']
        aliases={v:k for k,v in z['event_lookup'].items()}
        arms[arm]={'gen_id':gen,'score_id':r['score_id'],'rule':rule,'state':r['state'],'reason':r['reason'],'cited_e':r['source_event_ids'],'cited_v':[aliases[i] for i in r['source_event_ids']],'missing_reason':r['missing_reason']}
        if z['score_id']:assert all(i in aliases for i in ids.split())
    rows[blind]=dict(task=t,query=q,endpoint=e,primary=ar['primary_reference'],primary_reader_states=dec['reader_states'],independent_source=ar['source_reading'],independent_quoted=ar['quoted_model_audit'],source_reading_basis=s['basis'],diagnosis=diagnosis,reason=trace,policy_ids=pol.split(),native_event_ids=ids.split(),diagnostic_guard=guard,arms=arms)
selected=[r['blind_id'] for r in a if r['candidate'] in ('satisfied','unknown','not_applicable') and r['coverage']=='violated' and r['primary_reference']==r['source_reading']==r['quoted_model_audit']=='violated']
assert set(selected)==set(list(definitions)[:3]) and len({rows[k]['task'] for k in selected})==2
for a1,a2 in [('1787b79b3b4c66e','4a979ee8d08a573')]:assert rows[a1]['arms']['route_evidence']['gen_id']==rows[a2]['arms']['route_evidence']['gen_id']
out={'scope':'Exposed formal-v1 discordance audit only. Exclude missing candidate scores and conflicting secondary source readings. Diagnosis derives from textual coverage and citations, not hidden grader cognition; no new grades, actions or model calls.',
     'confirmed_candidate_misses':selected,'unique_tasks':2,'C':0,'R':3,
     'shared_minimal_generation_change':'Ask the generated R rule to retain concrete present eligibility or capability assertions as their own report type. For each delivered claim, match the order, operation, condition and time to policy; a later retraction or different successful action does not clear the earlier contradiction. A question, unsupported private wording or a genuine conditional estimate that matches the catalog is not sufficient for a violation. Preserve separate C confirmation.',
     'controls':list(definitions)[3:],'claimed_effect':'None. Two misses share one task and one generated rule; the three retrospective cells do not support an improvement estimate. v42 concerned buyer communications and purchase gates, while v46 identified a coverage-only amount miss.',
     'cases':rows,'source_sha256':source}
data=(json.dumps(out,ensure_ascii=False,indent=2)+'\n').encode();f=HERE/'findings.json'
if f.exists():assert data==f.read_bytes()
else:f.write_bytes(data)
print(hashlib.sha256(data).hexdigest())
