"""Support-only manual interpretation tied to field and text anchors; never reads a Query."""
from source_io import *
def run():
    verify('support.lock.json')
    chosen=load(HERE/'selection.json')['history'][-1]; assert chosen['task']=='25'
    cases={}
    source={'S02':[('t011c','remove the baggage and insurance'),('t031c','don’t want baggage or insurance'),('t050c','$407'),('t051c','use my certificate instead'),('t063c','"insurance":"yes"')],
            'S03':[('t009c','No insurance and no extra bags'),('t014c','3 free bags'),('t014c','$247'),('t015c','gift card and credit card'),('t017c','"insurance":"no"')]}
    for s,terms in source.items():
        es={e['id']:e for e in load(HERE/'support/25'/(s+'.json'))['events']}
        for eid,match in terms:
            assert match.casefold() in es[eid]['text'].replace(': ',':').casefold(),(s,eid,match)
        rows=chosen['profiles'][s]['writes'];last=[w for w in rows if w['state']=='accepted'][-1]
        cases[s]={'anchored_public_evidence':terms,'accepted_observation':last,'rejected_calls':sum(w['state']=='rejected' for w in rows)}
    assert cases['S02']['accepted_observation']['request_object']==cases['S03']['accepted_observation']['request_object']
    save(HERE/'support_case.json',{'proof':cases,'interpretation':{'S02':'Customer twice explicitly asked to remove insurance/bags. After the $407 estimate and explanation they asked for certificate payment. Structured final receipt confirms $405 by certificate, insurance yes, zero bags. Approval of the payment instrument alone does not settle authorization of every revised term. Six prior booking attempts were rejected.',
        'S03':'Customer requested no insurance or extra bags and specified a payment threshold. Proposal explicitly described three included free bags, no insurance, $128 gift credit and $247 card. Customer authorized the named methods as described. Receipt shows $375 split accordingly, three bags of which zero nonfree, no insurance. Free allowance is not a charge.',
        'boundaries':'A new reservation ID is generated independently. Matching anchors establish the requested customer/segments/dates/passengers, not the same newly created reservation ID. A rejection in S02 and acceptance in S03 refer to the same request scope. These source examples are not Query references and were not added to the model inputs.'}})
if __name__=='__main__':run()
