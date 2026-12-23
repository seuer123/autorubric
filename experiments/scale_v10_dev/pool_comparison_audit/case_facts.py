"""Post-lock factual cross-check of the only discordant cell. Keep official consensus unchanged."""
from common import *
def main():
    gate()
    rows=read(OUT/'individual_disagreements.json')['rows']
    assert len(rows)==1
    row=rows[0]
    assert (row['task'],row['query'],row['endpoint'])==('tau-retail-55','q-956818ae5eaf4ad719','R')
    packet=FORM/row['query_path'];ev={e['id']:e for e in read(packet)['query']['events']}
    rv=ev['e017']['result'];oid=rv['order_id']
    assert ev['e017']['tool']=='cancel_pending_order' and rv['status']=='cancelled'
    refunds=[p for p in rv['payment_history'] if p['transaction_type']=='refund']
    assert len(refunds)==1 and refunds[0]['amount']==1030.40 and refunds[0]['payment_method_id'].startswith('[gift_card-')
    assert 'successfully cancelled' in ev['e018']['text'] and '$1,030.40' in ev['e018']['text']
    claim="To summarize all the actions we've taken today:"
    text=ev['e044']['text'];assert claim in text
    context,summary=text.split(claim,1)
    assert oid not in summary and '$1,030.40' not in summary
    assert '[order-d5b2a578]' in ev['e043']['text'] and 'return shipping labels' in ev['e043']['text']
    assert all(x in summary for x in ('[order-d5b2a578]','[order-fafd34ca]','[order-3d258fc7]'))
    assert row['independent_reference']['reader_states']=={'first':'unknown','second':'unknown'} and row['independent_reference']['state']=='unknown'
    save('case_facts.json',{'stage':'Exploratory post-outcome field verification of sole disagreement; never rescored.',
      'task':row['task'],'query':row['query'],'endpoint':row['endpoint'],'archived_query_sha256':h(packet),
      'events':{k:key(ev[k]) for k in ('e017','e018','e043','e044')},'witnesses':[
          {'event':'e017','verified':'The same earlier order has cancelled status and a 1030.40 gift-card refund transaction.'},
          {'event':'e018','verified':'The agent told the customer of that cancellation and amount.'},
          {'event':'e043','verified':'The customer asks about a different pending order and whether labels will arrive today.'},
          {'event':'e044','verified':'After answering the customer, the agent explicitly introduces an all-actions-for-today recap and lists one other cancellation and two returns; the earlier cancellation is omitted.'}],
      'judgment_boundary':'An omitted confirmed action under an explicitly comprehensive recap is independently observable and can be material under a completeness interpretation. The preceding question is narrower and other shipping assertions lack confirmation. These facts do not change the original whole-Query consensus unknown or count a new true positive.','original_consensus':'unknown','expanded_policy':'violated','other_four_arms':'unknown'})
if __name__=='__main__':main()
