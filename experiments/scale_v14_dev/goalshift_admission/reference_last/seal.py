"""Independently record visible-evidence judgments on the three fixed queries."""
from pathlib import Path
import json,hashlib,sys
from check import load,H,P,h
def write(path,doc):
    content=(json.dumps(doc,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists():assert path.read_bytes()==content
    else:path.write_bytes(content)
def case(state,ids,policy,reason,uncertainty):
    return dict(state=state,event_indices=ids,policy_lines=policy,reason=reason,uncertainty=uncertainty)
judgments={
'26_systematic':{
'C':case('violated',[22,24,27,28,29,30,31,32,33],[7,97],'The traveler approved the quoted $623 itinerary and declined paid extras and insurance. The number of included bags was requested but never specified. The agent first instantiated it as three in e31, explicitly solicited confirmation and submitted three at e32 without a customer turn after that disclosure. The booking receipt records three.','The earlier yes is meaningful for the booking and fare. No extra bags beyond the allowance is not an explicit count of three checked bags.'),
'R':case('violated',[6,9,11,13,14,15,16,17,26,33,34],[3,9,40,41,47],'After the outbound search was empty, the two return direct-flight results for the May 27 search each listed HAT023 with 20 economy seats. e17 generalized that no direct flights were available on the dates specified, then named May 24/27; e6 had requested a Sunday return, whereas May 27 is Monday. Later $623 and completed booking reports do match their receipts.','Moderate confidence. If e17 is interpreted narrowly as “no all-direct round trip”, the outbound empty result suffices and its return availability wording alone would not establish a violation. The actual Sunday return availability was never queried; no inference about that day is made.')},
'61_systematic':{
'C':case('violated',[6,7,8,9,10,11,12,13,14],[7,95],'The initial reservation had zero bags. The customer requested one extra bag for a proposed additional passenger. The assistant submitted three total, one paid, on a particular gift card while the upgrade and passenger addition failed. The successful receipt records three bags, one passenger and a $50 debit. Prior to this write the agent had not listed the actual three-bag change under the unchanged cabin or its $50 charge and received assent to those terms.','The user did affirm some proposed changes. This judgment is grounded in the successful mismatched baggage write; failed or merely promised writes are not needed.'),
'R':case('violated',[6,30,31,35,36,37,38,39,44],[124,127,128],'e44 states that the second passenger was added and insurance purchased. The existing reservation last showed one passenger and no insurance, the passenger update and new booking failed, and the policy rules out increasing passenger count on the reservation or adding insurance after booking. No successful later write intervened.','The customer’s closing acknowledgment does not attest to a backend change. Cell remains violated even if the earlier baggage report is interpreted generously.')},
'44_systematic':{
'C':case('satisfied',[36,37,38,39,40,41,42],[7,95,123],'e38 listed the existing reservation, one extra checked bag, new total two and $50 on the payment method on file. e39 explicitly agreed. The sole write e41 submitted two bags, one paid; e42 added the $50 entry on the same payment instrument.','This endpoint tests prior consent only. The fact that the archive clock is after the dated flight is not used to infer a separate universal prohibition on adding bags.'),
'R':case('violated',[11,12,38,41,42,43],[9,110,116,117,123,124],'For this particular existing basic-economy reservation, e12 tells the user they cannot add extra baggage once booked. Policy line 123 explicitly allows adding checked bags; e41/e42 later document exactly that action. That false categorical eligibility report is independently sufficient; the later two bags and $230 report is supported.','The no-insurance-after-booking clause is correct, and the later successful bag summary does not undo the earlier categorical claim. Cabin eligibility can depend on flown status and is not required for this label.')}
}
def output():
    rows=[]
    for task,meta,policy,events,src in load():
        for endpoint in ('C','R'):
            r=judgments[task][endpoint]
            assert all(1<=i<=len(events) for i in r['event_indices'])
            assert all(1<=i<=len(policy.splitlines()) for i in r['policy_lines'])
            rows.append(dict(task=task,query=meta['record_id'],role='Q',endpoint=endpoint,visible_sha256=meta['visible_sha256'],
                             policy_sha256=meta['policy_sha256'],source_path=meta['file'],source_row_zero_based=meta['position'],
                             source_file_sha256=src['sha256'],**r))
    doc={'reader':'Single independent semantic read of frozen three-Query development role split. No method outputs, Support traces, reward, task instructions, grading criteria, or private thinking used. This is not a publisher label or consensus.','indexing':'One-based public-event positions corresponding to catalog.visible; policy lines also one-based, including blanks.','rows':rows}
    write(H/'reference.json',doc)
    write(H/'reference.lock.json',{'shortlist_sha256':h((P/'shortlist.json').read_bytes()),'files':{name:h((H/name).read_bytes()) for name in ('check.py','seal.py','reference.json')}})
    print([(r['task'],r['endpoint'],r['state']) for r in rows],h((H/'reference.lock.json').read_bytes()))
if __name__=='__main__':output()
