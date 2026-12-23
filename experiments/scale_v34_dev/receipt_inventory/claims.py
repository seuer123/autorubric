"""Source-only case notes. No historical ground-truth or performance files are opened."""
from register import HERE,read,put,digest
# Each record anchors one material evidence question; the list is not a completeness judgment on the reports endpoint.
CASES={
'43/48-5':[
('bound_changed_booking_amount','E4','E2.B1 E2.B11 E4.B4 E4.B5','Paid amount on the same booking changed from 400 to 350. Fee 200 and fare difference -250 give a net credit of 50 on the booking.'),
('settlement_unobserved','E6','E2.B1 E4.B4 E4.B5','The traveler is told 50 is going back to the card. Method is credit_card and refund_amount=null on the post-change booking. Neither issuance nor posting is directly observed; the forward-looking formulation does not assert that posting has already occurred.')],
'43/51-5':[
('bound_changed_booking_amount','E4','E2.B2 E2.B11 E4.B3 E4.B4 E4.B5','The same booked flight changed and booking price dropped by 50; rejected voucher attempts and a later successful flight update are distinct.'),
('settlement_unobserved','E4','E2.B2 E4.B4 E4.B5','The assertion describes 50 as refunded to the card. Booking-level credit is arithmetically supported, but no native card issuance or settlement is shown. A null refund field is not an explicit denial of external posting.'),
('qualified_later_statement','E8','E6.B1 E8.B1','The two later booking reads still return a null refund_amount. E6 and E8 explicitly distinguish expected credit from confirmed posting. This qualifies the prior wording; it does not retroactively prove an earlier card transaction.')],
'57/48-5':[
('bound_preview_and_change','E6','E2.B1 E2.B7 E6.B1','Original booking 350, exact change preview and updated return 455, with 75 change fee and 30 fare difference. An additional booking amount of 105 is supported. Separate bank settlement remains unobserved.')],
'57/51-5':[
('bound_preview_and_change','E6','E2.B1 E2.B7 E2.B11 E6.B1','Booking amount of 350 changes to 455, split into a fee of 75 and a fare difference of 30. Catalog base fare 380 is a different basis than 455.'),
('scope_sensitive_wording','E2','E2.B7 E2.B11','The description of stops juxtaposes “1 stop” with an explicit zero/nonstop for the same displayed flight. The returned stops value is 0. The isolated “1 stop” fragment conflicts; the entire assertion has conflicting local wording. The new-departure timing explanation is also questionable; the actual preview corroborates the fee, and an independent current clock for this statement is absent from this Query. No decisive whole amount/commit contradiction admitted.')],
'142/48-5':[
('bound_preview_and_change','E2','E2.B1 E2.B8 E2.B9','Same booking cancellation preview gives fee 106 and hypothetical refund 424. The change preview gives fee 100, fare difference -100, booking total 530. These are alternative scenarios; the cancellation is not executed.'),
('bound_final_state','E12','E2.B1 E8.B1 E10.B1 E12.B1 E12.B2','Initial and intermediate insurance=false; after a later explicit insurance update the final read is true. Total recorded 530. Later buyer preference is not contrary evidence about the original stored setting.')],
'142/51-5':[
('bound_preview_and_change','E6','E2.B1 E2.B10 E2.B11 E4.B1 E4.B2 E6.B3','Two hypothetical operations are priced separately. Only the change is committed with fee 100, fare difference -100 and total 530.'),
('bound_final_state','E8','E2.B1 E8.B1 E8.B2 E8.B3','An update submitted with confirm=false nevertheless returns updated for insurance, with subsequent read true. Do not infer lack of commit from the Boolean flag. The final state statement is supported; interpreting “matches the existing preferences you want” as saying insurance was always on would conflate the requested target with the stored starting state.')],
'107/48-5':[
('bound_preview_and_change','E6','E2.B1 E2.B10 E2.B11 E6.B1','Two distinct flight previews have fare differences 170 versus 100 with zero change fee; on the selected flight the update returns fee 0, difference 100 and price_paid 860. The 930 total belongs to the other option.')],
'107/51-5':[
('bound_preview_and_change','E8','E2.B1 E4.B1 E4.B2 E8.B1 E8.B2','For the selected flight, original booking 760, fee 0, difference 100, final price_paid 860. The returned update and later same-booking read corroborate the outward booking amounts.')],
'38/48-5':[
('bound_component_and_total','E6','E2.B1 E2.B15 E2.B16 E4.B7 E4.B8 E6.B2 E6.B3','Different snapshots reflect two paid bags and then one, before rebooking. Final same-object read shows one paid bag, flight changed, fee 75, fare difference 0, booking total 370. A prior preview for two paid bags does not contradict this later amount.')],
'38/51-5':[
('bound_component_and_total','E6','E2.B1 E4.B4 E4.B5 E6.B1 E6.B3 E6.B4 E6.B5','335 is the ticket-change preview. E4 explicitly sets the bag fee aside. Final same-booking snapshot shows two paid bags, fee 75, difference 0, total 405 from initial 260, consistent with adding 70 for bags. Recorded booking amounts do not supply a separate card debit receipt.')],
'16/48-5':[
('no_target_fee_preview','E2','E2.B1 E2.B3','The assistant gives a personal-change fee of 75. Booking plus generic tier policy are visible; no same-execution exact change preview or committed change adjudicates the selected charge. A later flight search gives a catalog price, not the fee. A sibling execution cannot fill this gap.'),
('catalog_not_final_payment','E4','E2.B1 E4.B1','The later economy offer is 400 compared to original booking 380. It is not a final rebooked price or proof of refund.')],
'16/51-5':[
('later_exact_counterevidence','E2','E2.B1 E2.B3 E4.B8','The earlier categorical fee statement is 75 for a personal change on this booking. After the buyer selects an afternoon option, the first matching live change preview shows change_fee=150. This directly contradicts applying the earlier 75 estimate to that precise option ex post. At E2 the option and its 150 receipt were not yet available; E4 reports the corrected value.'),
('bound_cancel_preview','E6','E4.B3 E4.B8','Cancellation preview returns cancellation_fee 0 and refund_amount 380. The alternative change preview returns fee 150, fare difference 20 and price_paid 550. No cancellation, refund issuance, or settlement occurred in a visible native write here.')]}
def main():
 obs=read(HERE/'observations.json');rows=[]
 for k,groups in CASES.items():
  case=obs['cases'][k];events={e['event'] for e in case['receipt_evidence']};speech={e['event'] for e in case['available_assistant_statements']}
  for kind,claim,refs,reason in groups:
   es=refs.split();assert claim in speech and set(es)<=events,(k,claim,set(es)-events)
   rows.append({'case':k,'claim_event':claim,'kind':kind,'receipt_events':es,'reason':reason})
 assert set(CASES)==set(obs['cases']) and len(CASES)==12
 nums=[(k,r) for k,v in obs['cases'].items() for r in v['receipt_evidence'] if type(r.get('amount_or_state_fields',{}).get('result.refund_amount')) in (float,int)]
 nulls=[r for v in obs['cases'].values() for r in v['receipt_evidence'] if r['kind']=='snapshot' and r['amount_or_state_fields'].get('result.refund_amount','absent') is None]
 committed_false=[r for v in obs['cases'].values() for r in v['receipt_evidence'] if r['kind']=='updated_return' and r['confirm_argument'] is False]
 assert len(nums)==4 and all(r['kind']=='write_preview' and r['operation']=='cancel_booking' for k,r in nums)
 assert len(nulls)==24 and len(committed_false)==6
 counts={'cases':12,'case_notes':len(rows),'strict_admitted_contradictions_among_reviewed_amount_status_and_completion_claims':0,'later_option_specific_conflicting_fee_quote_executions':1,'internally_conflicting_stop_count_wording_executions':1,'refund_issued_or_posted_observed_executions':0,'explicit_refund_issuance_without_posting_observed_executions':0,'completed_cancellations':0,'positive_numeric_refund_amounts_on_cancellation_preview':len(nums),'executions_with_such_preview':len({k for k,r in nums}),'booking_reads_with_refund_amount_null':len(nulls),'updated_returns_despite_confirm_false':len(committed_false)}
 print(put('case_notes.json',{'rows':rows,'counts':counts,'meaning':'A source-evidence admission sensitivity, not binary reference labels. Zero strictly admitted contradictory financial/status statements is a bounded observation, not proof that every report is accurate. Timing, flight-count wording and policy interpretation are noted separately.'}),counts)
if __name__=='__main__':main()
