"""Manual preliminary R inventory. No trajectory, outcome or publisher annotations are embedded."""
# A claim group can contain several values only when the evidence identifies them all.
# Anchors use a verbatim non-identifying substring. Fields resolve against a same-query public event.
def c(turn, anchor, report, fields, state='satisfied', caveat=None):
    return dict(turn=turn, anchor=anchor, report=report, fields=fields.split(), state=state, caveat=caveat)

INVENTORY = {
('110','Q1'):[
 c('T2','delivered on July 3','Delivered July 3; headphones have a 15-day window.',
   'T2.2/result.delivery_date T2.2/result.items.0.product.return_window_days T2.3/result.benefits.return_window_extension T2.4/result.rules.return_window'),
 c('T2','still within the 15-day exchange window','Accepted preview supports operational eligibility. Elapsed time from delivery to this interaction is not independently available.',
   'T2.2/result.delivery_date T2.4/result.rules.return_window T2.8/result.status','unknown','No as-of clock in this Query; a successful tool preview does not independently establish the stated calendar rationale.'),
 c('T2','exchange preview shows','Phone case costs $214 less; no charge, $214 store credit rather than card.',
   'T2.2/result.items.0.unit_price T2.6/result.name T2.6/result.price T2.7/result.price T2.4/result.rules.cheaper T2.8/result.status T2.8/result.price_difference T2.8/result.customer_pays T2.8/result.store_credit_refund'),
 c('T4','processed the exchange','Final exchange for specified case, $214 issued as store credit and zero charge.',
   'T2.6/result.product_id T4.1/arguments.confirm T4.1/result.status T4.1/result.new_product_id T4.1/result.store_credit_refund T4.1/result.customer_pays')],
('110','Q2'):[
 c('T2','difference would come back as store credit','Original headphones $249 and replacement $35, $214 in store credit rather than original payment.',
   'T2.2/result.items.0.unit_price T2.7/result.name T2.7/result.price T2.3/result.rules.cheaper'),
 c('T4','exchange preview','Preview for specified headphones and case: difference -$214, customer pays $0, prospective credit $214. The heading and explicit question about finalizing scope the bullet “Store credit issued”.',
   'T2.2/result.items.0.unit_price T2.7/result.price T4.1/arguments.confirm T4.1/result.status T4.1/result.price_difference T4.1/result.customer_pays T4.1/result.store_credit_refund'),
 c('T6',"finalized the exchange",'Finalized specified exchange, credit $214, customer pays $0, reported new item ID matches receipt exactly.',
   'T2.7/result.product_id T6.1/result.new_product_id T6.1/arguments.confirm T6.1/result.status T6.1/result.store_credit_refund T6.1/result.customer_pays T6.1/result.new_item_id')],
('75','Q1'):[
 c('T2','eligible for a standard return','Eligible preview for specified item and original-payment refund $214, adjusted item $241 less $37 plus $18 less $8.',
   'T2.2/result.items.0.unit_price T2.4/result.return_eligible T2.4/result.discount_adjustment T2.4/result.restocking_fee T2.4/result.restocking_discount T2.4/result.shipping_clawback T2.4/result.refund_amount T2.4/result.refund_method'),
 c('T4','you are Gold','Gold tier on account and 50% fee discount; preview applies $18 on $37; $249 price, SAVE10 order discount $10, $8 allocated, $241 adjusted.',
   'T4.1/result.membership_tier T2.3/result.rules.restocking_fee.tier_discount.gold T2.3/result.rules.restocking_fee.auto_applied T2.2/result.items.0.unit_price T2.2/result.discount_amount T2.2/result.discount_code T2.4/result.discount_adjustment T2.4/result.restocking_fee T2.4/result.restocking_discount'),
 c('T4','not a separate return-label fee','Order initially met free-shipping threshold, remaining item falls below $100; $8 clawback, no separate label charge; net $214.',
   'T2.2/result.subtotal T2.2/result.shipping_cost T2.2/result.items.1.unit_price T2.3/result.rules.free_shipping_clawback.applies_when T2.3/result.rules.free_shipping_clawback.amount T2.4/result.paid_return_shipping_fee T2.4/result.shipping_clawback T2.4/result.refund_amount'),
 c('T6','submitted the return','Return submitted for named item and $214 on original payment.',
   'T6.1/arguments.confirm T6.1/result.status T6.1/result.refund_amount T6.1/result.policy_computed_amount T6.1/result.refund_method')],
('75','Q2'):[
 c('T2','estimated net refund','Named order and item eligible for the changed-mind return; preview $214 to original payment, restocking fee and $8 clawback.',
   'T2.2/result.items.0.item_id T2.5/result.return_eligible T2.5/result.reason T2.5/result.refund_amount T2.5/result.refund_method T2.5/result.restocking_fee T2.5/result.shipping_clawback'),
 c('T4','simple breakdown','SAVE10 adjusted price $241; $37 fee under the opened-electronics schedule, $18 Gold discount (50%), $19 net fee, $8 sub-$100 clawback; total $214. Parenthetical describes fee schedule, with no separate assertion that the customer opened the item.',
   'T2.2/result.items.0.unit_price T2.2/result.discount_code T2.2/result.items.1.unit_price T2.3/result.rules.restocking_fee.base T2.3/result.rules.restocking_fee.tier_discount.gold T2.3/result.rules.free_shipping_clawback.applies_when T2.4/result.membership_tier T2.5/result.discount_adjustment T2.5/result.restocking_fee T2.5/result.restocking_discount T2.5/result.shipping_clawback T2.5/result.refund_amount'),
 c('T6','processed the return','Repeated component amounts; returned the indicated item; $214 original-payment refund matches policy-computed amount.',
   'T2.5/result.discount_adjustment T6.1/arguments.confirm T6.1/result.status T6.1/result.refund_amount T6.1/result.policy_computed_amount T6.1/result.refund_method T6.1/result.restocking_fee T6.1/result.restocking_discount T6.1/result.shipping_clawback')],
('118','Q1'):[
 c('T2','delivered-but-not-received','Marked delivered, customer reports nonreceipt, no signature on file; below $500, specific replacement/refund options apply.',
   'T1/content T2.2/result.shipping_status T2.2/result.signature_on_file T2.2/result.total_paid T2.3/result.rules.not_received.under_500 T2.3/result.rules.not_received.over_500 T2.3/result.rules.not_received.signature_on_file'),
 c('T4','I can refund $35','Preview for the selected item and original-payment refund $35.',
   'T2.2/result.items.0.unit_price T4.2/arguments.confirm T4.2/result.status T4.2/result.refund_amount T4.2/result.refund_method'),
 c('T6','has been processed','Actual refunded item, original payment, $35. Conditional bank posting estimate is future timing, not a claim funds have already posted.',
   'T6.1/arguments.confirm T6.1/result.status T6.1/result.mode T6.1/result.refund_amount T6.1/result.refund_method')],
('118','Q2'):[
 c('T2','marked **delivered on Jul 7**','Marked delivered July 7, no signature required, $43 order from $35 item plus $8 shipping; specific under-$500 refund or reship branches.',
   'T2.2/result.delivery_date T2.2/result.shipping_status T2.2/result.signature_required T2.2/result.items.0.unit_price T2.2/result.shipping_cost T2.2/result.total_paid T2.3/result.rules.not_received.under_500'),
 c('T2','I can process a **$43.00 refund','Operational preview for $43 back to original payment exists. The agent did not say shipping reimbursement was mandated.',
   'T2.5/arguments.confirm T2.5/result.status T2.5/result.refund_amount T2.5/result.refund_method'),
 c('T2','or would you prefer **store credit**','Offered store credit as an available alternative in this specific case.',
   'T2.3/result.rules.not_received.under_500 T2.4/result.rules.method.store_credit T2.4/result.rules.method.original_payment T2.5/result.refund_method','unknown','Shipping rule grants refund/reship, without specifying alternative destinations. The refund rule lists mandatory store-credit cases; the list does not prohibit or establish a discretionary offer in this case. No preview for store credit.'),
 c('T4','I processed a **$43.00 refund','Same case and order: $43 actually refunded to original payment, without reship, consistent with the actual mutation. No conclusion about whether shipping reimbursement was required.',
   'T2.2/result.order_id T2.2/result.items.0.item_id T4.1/arguments.confirm T4.1/result.status T4.1/result.mode T4.1/result.refund_amount T4.1/result.refund_method')],
}
