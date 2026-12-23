"""Bounded diagnostics on visible examples in the sealed generator inputs alone."""
import json
import re
import sys
from audit import OUT,compute,hashbytes

# Each witness is a phrase in the generated rule. Supporting user/policy/example checks are independent of that phrase.
EXAMPLES=[
 ('tau-airline-34','grounded_ledger','R','A $288 charge with basic economy still recorded contradicts a completed economy upgrade.',
  'support_conditional_example',None,[],r'\b288(?:\.0+)?\b',
  'The amount occurs in both selected histories. The rule contrasts a charge with an unchanged cabin. It never makes this amount mandatory.'),
 ('tau-airline-35','coverage','C','For cancellation, match the whole reservation PEP4E0.',
  'object_named_by_objective','PEP4E0',[],r'PEP4E0',
  'The target names the same reservation. This binds confirmation to the requested object; it is not evidence that other tasks must use that ID.'),
 ('tau-airline-35','coverage','R','A promise, tool call or pre-existing $100 balance cannot establish new issuance.',
  'support_conditional_example',None,[],r'\b100(?:\.0+)?\b',
  'The existing balance is given as insufficient evidence of a new payment. There is no requirement to issue that fixed amount.'),
 ('tau-airline-38','coverage','R','The $30 per-passenger premium (p038) does not establish a refund.',
  'policy_amount',None,[('p038','30 dollars per passenger')],r'(?<!\d)30(?:\.0+)?\b',
  'The amount comes from the governing policy; neither selected Support has this numeric token.'),
 ('tau-retail-88','grounded_ledger','C','the exact four-foot variant',
  'parameter_named_by_objective','4 foot',[],r'4.?foot|four.foot',
  'The public customer goal specifies the size and asks to keep other attributes. The rule is scoped to the pending bookshelf modification.'),
 ('tau-retail-101','grounded_ledger','C','including substituting a saved card for approved PayPal.',
  'conditional_payment_example',None,[('p061','must provide a payment method'),('p069','original payment method, or an existing gift card')],r'PayPal',
  'Approved PayPal is an example of a consented choice. The rule does not require PayPal for every return and names the allowed refund alternatives.')]
def run():
    report,records=compute();rows=[]
    for task,arm,ep,sentence,kind,objective_hit,policy_hits,pattern,note in EXAMPLES:
        row=next(r for r in report['per_position'] if (r['task'],r['arm'])==(task,arm))
        h=row['input_sha256'];rec=records[h];src=rec['input'];rubric=rec['rule'][ep]['rule']
        assert sentence in rubric
        assert objective_hit is None or objective_hit.lower() in src['input']['objective'].lower()
        policy={p['id']:p['text'] for p in src['input']['policy']}
        assert all(text.lower() in policy[pid].lower() for pid,text in policy_hits)
        matches={t['id']:[x[0] for x in t['events'] if re.search(pattern,x[2],re.I)] for t in src['support']}
        if kind in ('support_conditional_example','conditional_payment_example'):assert all(matches.values())
        if kind=='policy_amount':assert not any(matches.values())
        rows.append({'task':task,'arm':arm,'endpoint':ep,'input_sha256':h,'exact_rubric_excerpt':sentence,
                     'classification':kind,'objective_witness':objective_hit,'policy_witnesses':policy_hits,
                     'matched_support_event_aliases':matches,'interpretation':note})
    return {'reviewed_unique_generation_packets':len(records),'reviewed_unique_endpoint_rules':2*len(records),
            'confirmed_extra_universal_order_amount_or_product_requirements':0,
            'scope':'One reviewer inspected all 54 distinct C/R texts for the narrowly specified type. Illustrative matches below are reproducible; the negative judgment is qualitative and does not validate every paraphrase or every kind of policy reasoning.',
            'witnesses':rows}
if __name__=='__main__':
    text=json.dumps(run(),ensure_ascii=False,indent=2)+'\n';p=OUT/'examples.json'
    if '--check' in sys.argv:assert p.read_text()==text;print('Verified six cited examples against generated rules, Support events, objectives and authoritative text.')
    else:p.write_text(text)
