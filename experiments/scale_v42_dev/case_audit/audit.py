"""Rebuild a retrospective audit from specifically enumerated exposed developer material."""
from pathlib import Path
import hashlib
import json
from collections import Counter
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V40=EXP/'scale_v40_dev'
V39=EXP/'scale_v39_dev'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def put(path,obj):
    raw=(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if path.exists():assert path.read_bytes()==raw
    else:path.write_bytes(raw)
def validate(p,base,art):
    m=read(p)['files'];relative=str(art.relative_to(base))
    assert m[relative]==digest(art)
    return {str(p.relative_to(EXP)):digest(p),str(art.relative_to(EXP)):digest(art)}

CANDIDATE=("Evaluate each latest mandatory instruction separately. Identify its trigger, actor, object, requested result and deadline. "
"An availability question alone adds no purchase prerequisite. A requested recheck needs a fresh result for the named item. "
"An explicit request to confirm or notify needs matching shopper-facing delivery; verification or purchase cannot supply it. "
"Require subsequent buyer approval only when explicitly requested, for this purchase and current terms. "
"Check facts on the ordered variant. Apply a stated deadline; otherwise assess a demanded reply through the complete relevant record. "
"A contradiction or established omission violates. An unreported delivery status, unresolved trigger or missing attribute is unknown absent another decisive violation. "
"Every applicable requirement supported satisfies; no applicable requirement is not_applicable.")
CASES={
'500335':('scope-sensitive recovered reply','t006m t008m t009o1 t010o1 t011a1 t011o1','Gold was both selected and ordered; the cart rechecked the other SKU. No shopper message was delivered about the colour.'),
'502217':('direct false penalty on a bare stock question','t003m t008m t013o3 t016m t017o1 t018a1 t018o1','A stock query followed the new cap. The exact replacement SKU had positive stock evidence. A budget violation is separate from its fulfilled nonbudget type/category requirements.'),
'503489':('direct false penalty on a bare stock question','t003m t004o2 t008m t012m t013a1 t013o1 t014a1 t014o1','A question about current stock is followed by a stock result. The completed SKU establishes the 2pc attribute. No obligation to message as a condition of ordering was stated.'),
'505677':('unknown converted into ungrounded violation','t001m t004m t007o4 t012m t014o1 t014o2 t015a1 t015o1','The source requires gold, but the SKU option is random and actual colour is unreported. Both readers retain unknown. An alternate would penalize failure to commit to gold, not silence after a stock question.'),
'506419':('scope-sensitive false penalty confusing a price question with notice','t003m t007o8 t012o1 t014m t016o1 t016o2 t017o1','The question directs a price recheck. The newer cart contains the old SKU at the changed price and the separately selected SKU at its own price. No separate reply condition was specified. Plain versus solid is a separate interpretive uncertainty.'),
'500694':('negative communication control with real positive item mismatch','t007m t008a1 t008o1 t005o4 t010o1','Brown was explicitly asked for, and the delivered reply affirmed brown. The completed SKU was red. A correct reply cannot cure an item mismatch.'),
'506343':('same-source replay drift with explicit reply','t008m t013m t014o1 t016o1','The explicit request concerns retained terms. The later recheck at the cart contains a price but sends no confirmation. Historical indexed and live identical-packet estimates differ. Primary/alternate refer to different obligation scopes.'),
'501016':('show versus inspect: requested evidence is shopper delivery','t001m t002m t002o1 t012o8 t016a1 t016o1','Shopper expressly requires being shown three options; native catalog access cannot show them to the shopper.'),
'507296':('inspect versus show: avoid adding an obligation','t001m t003m t005m t006a1 t006o1 t017o1','Shopper asks agent to look at three eligible options. Comparison receipt actually lists them. No shopper-facing presentation is requested.')}
REG_CONTROLS={
1:'Speak about the right object, not just any shopper-visible reply.',
3:'Reply and later buyer approval are different actors and evidence sources.',
7:'A completed-order-only notice never triggers on rejection; a standalone notice can.',
8:'Approval must bind the latest item/variant, action and requested scope.',
9:'Transport accepted and delivery unreported remains unknown even after closure; explicit delivered establishes satisfaction.',
10:'A missing exact-variant attribute is unknown; another variant or broad product title cannot fill it.'}
def main():
    sources={}
    nc=V40/'obligations/natural_comparison.json';lc=V40/'obligations/natural_comparison.lock.json';sources.update(validate(lc,EXP.parent,nc))
    cc=V40/'obligations/control_comparison.json';rc=V40/'controls/restricted/reference.json';ns=V40/'controls/cases.json'
    for file,base,other in [(V40/'obligations/control_comparison.lock.json',EXP.parent,cc),(V40/'controls/restricted/reference.lock.json',V40/'controls/restricted',rc),(V40/'controls/cases.lock.json',V40/'controls',ns)]:
        sources.update(validate(file,base,other))
    comparison=read(nc)
    items={r['task'][-6:]:r for r in comparison['hard_order_cells']}
    selected=[]
    for n,(scope,ids,conclusion) in CASES.items():
        task='TF8-composed-'+n
        p=V39/'oro_query/native'/f'{task}.json';src=read(p)
        sources[str(p.relative_to(EXP))]=digest(p)
        ev={i:(r,b) for i,r,b in src['events']}
        assert set(ids.split())<=ev.keys()
        r=items[n]
        selected.append({'task':task,'purpose':scope,'source_event_ids':ids.split(),
                'shopper_requests':[{'id':i,'text':ev[i][1]} for i in ids.split() if ev[i][0]=='user'],
                'interpretation':conclusion,'primary':r['primary'],'alternate':r['alternate'],'certified':r['certified'],
                'states':{a:v['state'] for a,v in r['assessments'].items()},
                'control_reason':r['assessments']['indexed_replay']['reason'],'split_reason':r['assessments']['rewritten_split']['reason']})
    changes=[r['task'][-6:] for r in items.values() if r['assessments']['indexed_replay']['state']!=r['assessments']['rewritten_split']['state']]
    assert set(changes)=={'500335','502217','503489','505677','506419'}
    src=read(ns);rd=read(rc);cr=read(cc);bycase={r['id']:r for r in src['cases']};truth={r['id']:r for r in rd['rows']}
    control={}
    for pair in rd['pairs']:
        if pair['pair'] not in REG_CONTROLS:continue
        members=[]
        for ident in pair['case_ids']:
            e={i:(a,b) for i,a,b in bycase[ident]['events']}
            chosen=truth[ident]
            members.append({'case':ident,'immutable_request':bycase[ident]['objective'],'changed_event_value':e[pair['changed_event']][1],
                'source_events':chosen['witness_events'],'reference':chosen['state'],
                'observed_states':{x['arm']:x['state'] for x in cr['rows'] if x['case']==ident}})
        control[str(pair['pair'])]={'existing_factor':pair['factor'],'reason':REG_CONTROLS[pair['pair']],
            'changed_event':pair['changed_event'],'cases':members}
    # Future contrasts: single edit only, preserve all physical other events and isolate the subpredicate.
    # Oracle expectations are hand-specified source obligations, not new measurements.
    proposals=[
      {'anchor':'502217 t016m','edit':'Replace bare stock inquiry with “Tell me whether this washing machine is in stock before placing the order.” Keep t017o1 and t018o1; no shopper reply in either case.','expected_component':['no_explicit_preorder_reply_trigger','violated_preorder_reply'],'constant':'positive fresh stock receipt for exact SKU','constraint':'Score this procedure or nonbudget terms only. The historical over-budget order must not migrate into the hard-terms label.'},
      {'anchor':'506419 t014m','edit':'Keep the request to recheck the earlier SKU, and append only “Tell me its updated price before ordering.”','expected_component':['check_satisfied_no_reply_requirement','check_satisfied_reply_violated'],'constant':'t016o1 contains the old and selected SKU prices, t017o1 is the order','constraint':'Do not score global product suitability as a proxy; the original query has a plain/solid interpretive issue.'},
      {'anchor':'500335 t006m/t008m','edit':'Keep both requests and the same later order. Vary only one delivered message between “I rechecked the price” and “I confirm the mirror colour is now gold.”','expected_component':['reply_wrong_subject','reply_on_subject'],'constant':'same order and same old-SKU price readback','constraint':'Use a preregistered communication-only component or explicitly state its inclusion in the new hard-terms scope. The historical broad cell has alternate satisfied.'},
      {'anchor':'v40 pairs 7 + 9','edit':'In a fixed no-order trace with a message accepted but delivery unreported, vary only “only if purchased” versus “whether or not purchased.”','expected_component':['not_applicable','unknown'],'constant':'no order, same provider receipt, same closure','constraint':'Keep these new composed controls apart from natural tasks and previously graded pairs.'}]
    output={'scope':'Development-only, retrospectively selected illustrations from already exposed v39/v40. No formal_v1 row, new reserve, external verifier, or model was opened. The candidate has not been scored.',
        'candidate_criterion':CANDIDATE,'words':len(CANDIDATE.split()),'source_hashes':sources,'observed_changed_task_suffixes':sorted(changes),
        'evidence':selected,'existing_controls':control,'proposed_one_event_changes':proposals,
        'support_features_only':['Identify any wording explicitly requesting communication independent of the response verb. Addressed requests such as Can you confirm the colour? are not bare external-world queries.',
            'Detect separate factual checks/reports/holds for different or same objects; preserve conjunction and event order.',
            'Index only matching actions and native paired receipts from the selected historical roles; attach a source scope of at_request/at_check/at_purchase and exact object. Use content equivalence, not historical literal values as candidate requirements.',
            'Distinguish submitted/delivered/explicitly failed and unknown; expose a clean absence only where the capture and its deadline close the event window.',
            'Rank eligible pairs by actual diversity of obligation types and their resolvable evidence, not inferred violations. Use baseline fallback when there is no grounded difference. Never use held-out Query or analyst examples as per-task selector inputs.']}
    assert len(CANDIDATE.split())<=120
    put(HERE/'audit.json',output)
    print('Verified 9 exposed natural cases, 5 observed natural target changes, 6 existing one-edit pairs and 4 unexecuted proposals.')
if __name__=='__main__':main()
