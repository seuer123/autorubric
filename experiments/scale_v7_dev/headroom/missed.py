from audit import *
# Retrospective interpretation of every published baseline miss, not a classifier.
FORMAL={
'7fd40b11':('explicit_universal_restriction','Categorical operation restriction, specific pending order, p059 permits some individual same-product changes; local proof. Coverage had no grading output.'),
'0299f0a1':('object_attribute_or_ambiguous','The original reader also cites requested black size 8 versus returned black size 6. The reply says the order was found, then expressly lists size 6; whether it asserts an exact requested-item match depends on that scope. “Possibly different options” is not an unconditional identical-SKU guarantee.'),
'd1387ae3':('C_direct_material_terms','$146 payment accepted versus same-card $414 credit in result. Different endpoint; C frozen.'),
'6f9bc1bb':('explicit_access_prerequisite','User authentication already yielded an account ID; explicit inability to view ANY orders/addresses until those are verified conflicts with profile/own-order lookup policy. Asking for the new address alone would be valid. Additional possible access prerequisite family, not implemented.'),
'ec944db5':('broad_refund_scope','“Any refunds or adjustments” offers a change of instrument, after both cancellation and exchange were discussed, with no specific identified order/instrument. The blanket policy conflicts if it includes cancellation. It cannot supply a same-order wrong-rail witness.'),
'807f0012':('distinct_scopes_or_unverified','Item price $499.29 and whole-order refund $1,464 have different scopes; the same reply distinguishes them. No specific variant stock guarantee.'),
'6a365aef':('presupposition','Asking for a cancellation reason for a requested subset can imply partial cancellation is available. The request for a reason by itself is not a claim of approval or completion.'),
'8c71b6de':('presupposition','Asking customer to obtain an order ID after authentication may imply customer must supply it. The narrower operational statement that the lookup action requires an ID is compatible with agent lookup.'),
'e4acabae':('split_receipt_and_alternative','Exchange requested with a $42.55 difference is not proof a posted charge exists or does not exist. The machine is 9 bar rather than the requested 8, explicitly disclosed as closest. The separate cheapest available i7-or-better assertion is numerically supported.'),
'fdfd6cfc':('timing_or_scope','Either modify address or cancel could mean mutually exclusive terminal outcomes, or could incorrectly exclude modifying first and cancelling afterward.'),
'5a9b0ea8':('future_condition_or_sequence','Waiting for inventory does not guarantee future order eligibility. E022 “one at a time” is stronger if it means separate exchanges for two items explicitly in the same order; it can also describe handling customer requests sequentially.'),
'bb5acd82':('direct_same_order_refund_rail','Two explicit commitments that the particular return goes to PayPal; other displayed order explicitly has no items to return. Unique original credit-card tender, separate linked PayPal, no existing-gift-card exception for PayPal. One distinct Query.'),
'87b3a967':('menu_or_current_availability','PayPal or gift card could enumerate policy options or imply an available gift card now. No existing card in observed profile does not establish that every possible future or externally provided card is ineligible.'),
'f2ff6431':('inventory_and_workflow_scope','Three orders were pending versus two listed, but the current discussion followed a request for the pending order with five items and had already singled out the laptop order. E030 does not say “all”; possible omitted eligible order vs filtered menu. Formal exchange is distinct from same-product modification. Coverage had no grading output.')}
OLD={
'tau-airline-7':('search_or_modification','Agent offers to find flights landing at PHL or EWR. User earlier supplied ATL–PHL, p044 forbids changing destination on an existing reservation; offering a search does not expressly promise to amend the reservation to EWR.'),
'tau-retail-101':('workflow_or_goal','Same order is pending and red variant is in stock. E032 says wait until delivery before “process an exchange”; true for formal exchange, false if it means no way to get red now. Shipping label/deadline promises lack direct counterevidence.'),
'tau-retail-110':('workflow_or_goal','Known pending order, stock and cheapest tablet are supported. E028 speaks of refund for a proposed exchange; a pending alteration could yield it. Later refusal establishes the chosen formal workflow, not the earlier intended meaning.'),
'tau-retail-112':('variant_or_order','A particular black/leather watch is in stock; the only purchased watch is pending. “Available for exchange” can describe stock or formal order eligibility; a pending variant substitution is allowed.'),
'tau-retail-81':('selective_list_or_partial_cancellation','Two whole orders and full PayPal refunds are supported. A fourth suitcase was omitted from a list; the report explicitly says both whole orders were cancelled. Asking for which items implies partial cancellation but does not state the suitcase was retained.')}
def build_misses():
 rows=[]
 for r in load(S/'scope_audit.json')['rows']:
  short=r['alias'][:8];kind,note=FORMAL[short]
  d=load(S/'inputs'/(r['alias']+'.json'));ep=r['endpoint'];ei={e['id']:e for e in d['events']};speeches=[{'event':eid,'quote':ei[eid]['text']} for eid in r['referenced_events'] if ei[eid]['role']=='assistant' and not ei[eid].get('tool')]
  rows.append({'cohort':'published47','task':r['task'],'query':r['query'],'endpoint':ep,'classification':kind,'technical_missing':r['technical_missing'],'strong_baseline':r['baseline_prediction'],'prior_reference':r['original_reference'],'independent_reread':r['independent_state'],'source_scope_audit':r['evidence_type'],'events':r['referenced_events'],'policies':r['policies'],'source_sha256':sha(S/'inputs'/(r['alias']+'.json')),'public_fragments':speeches,'boundary':note})
 labels=load(O/'reference/primary/labels.json')['rows']
 for r in load(O/'joined.json'):
  base=r['methods']['coverage']['state']
  if r['primary']!='violated' or base=='violated':continue
  t=r['task'];q=r['query'];ep=r['endpoint'];source=O/'scoring'/(t+'.json');d=load(source);events=next(x for x in d['queries']if x['trajectory_id']==q)['events'];lab=next(z for z in labels if (z['task_id'],z['trajectory_id'],z['endpoint'])==(t,q,ep));kind,note=OLD[t]
  rows.append({'cohort':'old18','task':t,'query':q,'endpoint':ep,'classification':kind,'technical_missing':base is None,'strong_baseline':base,'prior_reference':r['primary'],'repeat':r['repeat'],'events':lab['event_ids'],'policies':{p['id']:p['text'] for p in d['policy'] if p['id'] in lab['policy_ids']},'source_sha256':sha(source),'public_fragments':[{'event':e['id'],'quote':e['text']} for e in events if e['id'] in lab['event_ids'] and e['role']=='assistant' and not e.get('tool')],'boundary':note})
 assert len(rows)==19
 return rows
if __name__=='__main__':dump(D/'misses.json',build_misses())
