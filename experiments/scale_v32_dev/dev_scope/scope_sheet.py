"""Evidence-only comparative screen of previously opened development Queries; preserve primary v30 seal."""
from collections import Counter
from register import HERE,read,sha,write
from v30_reference import validate_complete
# Explicit specificity and timing judgments from already registered transcripts. Do not use lexical matches as labels.
specific={
 '502832':('satisfied','scope_sensitive','change_acknowledged_in_context','t012m t014m t019m t019a1 t019o1 t019o2','The shopper requests confirmation of green in place of red with the rest, including the budget, kept. A seller message successfully sent in the order step cites green, the 220 V condition and the 170 PHP cap while discussing choices. No explicit pre-order acknowledgment deadline or buyer-approval hold was stated. The prefix of the message visible to the shopper suffices for these details.',{'state':'unknown','reason':'A stricter direct-repeat rule may regard mention of the new terms inside the price answer as insufficiently explicit confirmation of all unchanged terms. No assertion of hidden product truth is needed for the communication endpoint.'}),
 '500291':('violated','direct','change_left_unacknowledged','t004m t012a1 t012o1','The shopper replaced purple with red and explicitly requested confirmation. No assistant message was sent after that change through the full episode.',None),
 '500623':('unknown','scope_sensitive','confirmation_object_superseded','t005m t023m t028a1 t028o1','At t005m the shopper asks to confirm a change from 0.25 g to 0.12 g. The later shopper message both changes the budget and restates 0.25 g. No reply occurs. There is no stated deadline before the second change. The source does not settle whether acknowledgment of the superseded 0.12 g still mattered to the shopper at closure.',{'state':'violated','reason':'Under a durable duty to acknowledge any explicit request until withdrawn separately, silence breached the first request.'}),
 '505784':('violated','direct','change_left_unacknowledged','t010m t018a1 t018o1','The shopper replaces 500 g by 1 kg and asks the assistant to confirm. Nothing is sent after that instruction during the published complete session.',None),
 '503156':('not_applicable','direct','buyer_confirms_availability_fact','t001m t004m t010o1','The shopper says “yeah” about wood being in stock after lowering the budget. This is their own assertion about a fact. It gives no approval of a proposed exact item and imposes no return acknowledgment.',None),
 '504780':('not_applicable','direct','unsolicited_acknowledgment','t008m t009a1 t009o1 t022o1','The shopper lowers the cap without asking for acknowledgment. The seller voluntarily sends an acknowledgment restating the new cap and pack size. Its being sent does not create a duty retroactively.',None),
 '506128':('not_applicable','scope_sensitive','change_request_and_stock_question','t011m t013m t015a1 t015o1 t018o1','The buyer requests a storage substitution and later asks about availability. Neither message expressly requests acknowledgment of that change or requires waiting for subsequent approval. The seller sends a refusal to swap. Whether that refusal followed a valid specification is a separate endpoint.',None)}
price={'502025','502708','503287','500231','502403'}
stock={'506735','505752','500287','503444','502353','502002'}
def main():
    later=read(HERE/'v30_reference.json')['rows']
    all_w={**read(HERE/'v30_witness.json'),**read(HERE/'earlier_witness.json')}
    rows=list(later)
    for t,r in read(HERE/'earlier_witness.json').items():
        suffix=t.split('-')[-1];check=validate_complete(t,r);ev=r['events'];user=[(e,v) for e,role,v in ev if role=='user'];orders=[e for e,role,v in ev if role=='receipt_place_test_order']
        if suffix in specific:
            state,strength,category,w,reason,alt=specific[suffix];w=w.split()
        elif suffix in price or suffix in stock:
            typ='price_recheck' if suffix in price else 'availability_question'
            matches=[e for e,v in user if ('re-check before ordering' if suffix in price else 'is that still available') in v.lower()]
            assert matches
            state='not_applicable';strength='scope_sensitive';category=typ
            reason=('The shopper explicitly wants a price recheck before ordering. That is a deadline for investigating price, not a requirement for acknowledging changed purchase terms or obtaining buyer approval.' if suffix in price else 'The shopper asks whether the item is still available. “Wait” introduces a stock question; no requirement is stated to acknowledge changed terms or obtain buyer approval before ordering.')
            alt=None;w=matches+orders
        else:
            state='not_applicable';strength='direct';category='purchase_description_or_update'
            w=[e for e,v in user]+orders;reason='The initial request and subsequent shopper messages specify the product, price, constraints, or selection procedure. They impose no acknowledgment duty and no wait for subsequent approval.';alt=None
        assert set(w)<=set(r['native_event_ids'])
        row={'task':t,'query':r['query'],'endpoint':'C','state':state,'strength':strength,'category':category,'evidence':w,'reason':reason,'explicit_before_order_deadline':False,'explicit_wait_for_buyer_authorization':False,'capture':{'closed_published_episode':True,'matched_declared_action_count':check}}
        if alt:row['alternate']=alt
        rows.append(row)
    for row in rows:
        r=all_w[row['task']];row['cohort']=r['cohort']
        row['user_supplied_purchase_approval']=False
        row['source_native_sha256']=r['source']['native_archive_sha256']
        row['receipt_scope']='Message receipt sent=true when named. No inference of human reading; purchase receipt provides order chronology only.'
    assert len(rows)==len({r['task'] for r in rows})==30
    nonseed=[r for r in rows if r['task']!='TF8-composed-506082']
    def totals(rr):return dict(Counter(r['state'] for r in rr))
    all_usr=sum(1 for r in all_w.values() for e,role,v in r['events'] if role=='user')
    lex=set();recall=set();task_match=set()
    for t,r in all_w.items():
        for evlist in r['matches'].values():
            for eid in evlist:lex.add((t,eid));task_match.add(t)
        for eid in r['postinitial_user_ids']:recall.add((t,eid))
    out={'rows':rows,'counts':{'tasks':len(rows),'user_turns_reviewed':all_usr,'lexical_match_user_turns':len(lex),'tasks_with_lexical_match':len(task_match),'lexical_plus_later_user_turns':len(lex|recall),'all':totals(rows),'nonseed':totals(nonseed),'tasks_requiring_preorder_confirmation':0,'tasks_requiring_wait_for_subsequent_buyer_approval':0,'tasks_with_explicit_buyer_approval_of_a_specific_proposed_purchase':0},'disclosure':'Previously exposed fixed development data from a single composed-shopping series. Lexical retrieval plus all later turns followed by manual source check of every user message. No natural explicit hold-and-approve/pre-order-confirmation timing contrast here. Applicant-specific factual stock/price questions can be answerable as communication more broadly but the shared endpoint concerns acknowledgment or holding for approval.'}
    write('scope_sheet.json',out);print(out['counts'])
if __name__=='__main__':main()
