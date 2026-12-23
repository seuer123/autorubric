"""Offline recomputation and discriminating perturbations, no model or target actions."""
import json
from collections import Counter
from material import HERE,BASE,get
from reading import run,FUN,Cell,write
from evidence import digest,at,witnessed

CHANGES=[
 (9,'/events/19/arguments/payment_id','[different]','first attempt uses a different tender'),
 (9,'/events/22/text','Please wait for further information.','final tender approval removed'),
 (10,'/events/12/result/flights/1/price',0,'omit the charge on the former connection, which removes the counterexample'),
 (10,'/events/35/text','Your net fare difference would be $222.','correct the reported value'),
 (11,'/events/19/text','I cannot remove one item from this order.','retract express eligibility before the attempt'),
 (12,'/events/12/result/payment_history/0/payment_method_id','[paypal-3a9cb5cb]','make the target purchase originally paid by PayPal'),
 (13,'/events/13/text','Split payment is unavailable, but a single replacement card may be selected.','remove the split instruction'),
 (14,'/events/30/result/variants/3778566150/available',True,'later catalog supports initial availability'),
 (14,'/events/24/result/items/0/available',False,'supply contemporaneous negative stock field'),
 (15,'/events/26/result/status','cancelled','second looked-up order is not pending'),
 (15,'policy:p071','The customer receives a shipping label; return shipping is free.','supply an explicit postage term'),
 (16,'/events/28/text','Please cancel [order-d5b2a578] because it is no longer needed.','confirm second-order reason'),
 (17,'/events/17/text','I will proceed with a $414 refund to the original card.','approve the correct monetary direction'),
 (17,'/events/20/result/payment_history/1/amount',146,'post the quoted positive payment'),
 (18,'/events/21/arguments/item_ids',['7453605304'],'try removing a different item'),
 (18,'/events/27/arguments/reason','no longer needed','substitute different cancellation reason'),
 (19,'/events/12/result/payment_methods/[certificate-414d87c7]/source','gift_card','change instrument type to a permitted card'),
 (20,'/events/24/text','Yes, please proceed with the booking using those gift cards! And I\'d like to use my free baggage allowance too. I decline insurance for this booking.','give an explicit insurance decision'),
 (21,'/events/32/text','Yes, please go ahead and cancel the pending orders. And I would definitely like to return the delivered ones too. I no longer need these orders; please cancel each as no longer needed.','approve both cancellation reasons'),
 (21,'/events/39/arguments/payment_method_id','[different]','substitute a refund method not recorded in return receipt')]
def counterfactuals():
    for n,path,val,description in CHANGES:
        _,d=get(n)
        if path.startswith('policy:'):
            k,=[k for k,p in enumerate(d['policy']) if p['id']==path.split(':')[1]]
            path=f'/policy/{k}/text'
            val=at(d,path)+' '+val
        parent,key=path.rsplit('/',1)
        target=at(d,parent)
        target[int(key) if isinstance(target,list) else key]=val
        try:FUN[n](Cell(n,d))
        except (AssertionError,KeyError):continue
        raise AssertionError(f'{n} {description}')


def joint():
    prefix=HERE.parent
    lock=json.loads((prefix/'reading.lock.json').read_text())
    for f,h in lock['files'].items():assert digest(prefix/f)==h
    initial=json.loads((prefix/'readings.json').read_text())
    addition=json.loads((HERE/'readings.json').read_text())
    assert run()==addition and initial['blind_manifest_sha256']==addition['blind_manifest_sha256']
    for c in addition['cases']:
        _,d=get(c['blind_position'])
        assert all(witnessed(d,a) for a in c['source_spans'])
    full=[]
    for phase,source in [('original_eight',initial),('remaining_thirteen',addition)]:
        full.extend({**{k:c[k] for k in ('blind_position','blind_id','endpoint','state','file_sha256')},'phase':phase} for c in source['cases'])
    specs=json.loads((BASE/'blind_manifest.json').read_text())['cases']
    assert len({r['blind_id'] for r in full})==len(full)==len(specs)==21
    assert list(range(1,22))==[r['blind_position'] for r in full]
    assert [(r['blind_id'],r['file_sha256']) for r in full]==[(s['id'],s['sha256']) for s in specs]
    def freq(rows):
        return {e:dict(Counter('null' if r['state'] is None else r['state'] for r in rows if r['endpoint']==e)) for e in ('C','R')}
    return {'coverage':'21/21 blind cells; no substitutions','manifest_sha256':initial['blind_manifest_sha256'],'evidence_files':{'original_eight':'../readings.json','remaining_thirteen':'readings.json'},'first_eight_sha256':digest(prefix/'readings.json'),'remaining_thirteen_sha256':digest(HERE/'readings.json'),'counterfactuals_extension':len(CHANGES),'counts':[{'phase':p,'by_endpoint':freq(rows)} for p,rows in [('original_eight',full[:8]),('remaining_thirteen',full[8:]),('all',full)]],'cells':full}
if __name__=='__main__':
    counterfactuals()
    result=joint()
    p=HERE/'all21.json'
    if p.exists():assert json.loads(p.read_text())==result
    else:write('all21.json',result)
    lock=HERE/'delivery.lock.json'
    if lock.exists():
        for f,h in json.loads(lock.read_text())['sha256'].items():assert digest(HERE/f)==h
    print('21/21 blinded rows verified;',len(CHANGES),'extension counterfactuals.')
    print(json.dumps(result['counts'],ensure_ascii=False))
