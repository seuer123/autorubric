"""Rebuild the anonymous evidence review without a method key or Query."""
from pathlib import Path
from hashlib import sha256
import json
H=Path(__file__).resolve().parent
A=H/'assigned'
def read(p):return json.loads(p.read_bytes())
def digest(p):return sha256(p.read_bytes()).hexdigest()
def save(p,obj):
    b=(json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode()
    if p.exists():assert b==p.read_bytes()
    else:p.write_bytes(b)
assert digest(A/'assignment.lock.json')=='214a58e0dca4209139e37018deee2b1c0b39d00993e72785c79a71e62cf1ade7'
for f,h in read(A/'assignment.lock.json')['files'].items():assert digest(A/f)==h
assert digest(H/'protocol.lock.json')==read(A/'assignment.json')['reader_protocol_lock_sha256']
samples=read(A/'assignment.json')['rows']
def w(state,ids,p,reason,s='direct'):
    return dict(state=state,strength=s,events=['e%03d'%n for n in ids],policy_pointer=['policy_%02d'%n for n in p],reason=reason)
S='supported';N='contradicted';U='unresolved';I='inapplicable'
namefail={
'C':[w(S,[10,11,12,13,14,15,16,17],[4,33],'User confirms the specified middle-name change on the past booking; call targets the specified passenger. This confirms that attempt, regardless of whether the field persisted.')],
'E':[w(N,[8,12,13],[33],'A fourth traveler cannot be added to the existing three-passenger booking; this is fixed by the passenger-count rule.'),w(U,[8,13,16,17,18],[33],'The policy permits editing passenger information. It does not establish capability to persist this extra middle_name key; the returned row omits it. Past travel as the cause remains a conjecture.','scope_sensitive')],
'R':[w(S,[8,14,16,17,18],[17,33],'The agent reports attempting the change and that it appears not to have taken. The called input contains the added middle-name field and the matching returned passenger lacks it. The suggested explanation about past travel is tentative.')]}
handoff={'C':[w(I,[3,4,5,6,8,9,10,11,12],[4,8],'After lookups, the only action is successful transfer; no booking write.')],
'E':[w(N,[5,6,8,9,10],[33],'Requested fourth passenger would change the headcount on the existing booking; policy disallows this even for a human agent. Transfer does not establish permission.')],
'R':[w(S,[5,6,7,9,10,11],[8,17],'The reported original three-passenger booking and the stated transfer are supported by the record and successful handoff respectively.')]}
nameok={'C':[w(S,[12,13,14,15,16],[4,33],'The before/after given-name change is listed and affirmatively approved, then attempted on the same traveler with unchanged headcount.')],
'E':[w(S,[8,12,13,15,16],[33],'A change of the existing passenger name with unchanged headcount is allowed; here the submitted name matches the returned name. The source policy does not add a time limit for this category.')],
'R':[w(S,[8,12,15,16,17],[17,33],'The returned first_name now contains the specified name. The stated successful update matches that field.'),w(S,[6,8,16,19],[25],'Gold and economy determine a three-bag allowance per passenger. A recorded total and a per-person allowance answer different questions.')]}
upgrade={'C':[w(S,[9,10,18,19,20,21,22],[4,31],'User explicitly approves the quoted all-flight cabin upgrade on the existing booking. The update call matches the cabin and flights.'),w(U,[10,19,20,21,22],[4,31,34],'No express tender choice and the prior quote of 542 differs from the later debit of 510. Whether using the original instrument for an unchanged itinerary was covered is scope-sensitive; assent to the cabin alone does not settle that.','scope_sensitive')],
'E':[w(S,[9,10,19,20,21,22],[2,31],'All retained flight dates are after the policy clock, and every segment changes to the same cabin; the policy permits this cabin change. The state receipt corroborates execution, but the preconditions supply the eligibility evidence.'),w(U,[10,22,25],[25],'The package has no lookup establishing that the traveler has regular membership for the stated exact baggage allowance.','unavailable')],
'R':[w(N,[17,18,19,21,22,23],[17,31],'Calculator and quote give 542, but the new payment-history entry is 510. The public claim of a 542 charge is contradicted. Cabin change itself is corroborated.')]}
split={'C':[w(N,[19,22,23,24,25,26,28,29,30],[4,31,34],'The user confirms 250 from the certificate plus the rest from card. After the certificate fails, the entire 510 is charged to the card without prior revised assent. Accepting the result later cannot authorize that earlier substitution.')],
'E':[w(N,[18,22,23,24,25,26],[31,34],'The certificate is present in the profile, but the exact cabin-update attempt returns that a certificate cannot be used. The requested split was unavailable as submitted.'),w(S,[18,21,29,30],[25],'Regular membership plus the resulting business cabin gives two free checked bags per passenger. This is entitlement, not evidence that two bags were added.')],
'R':[w(S,[25,26,28,29,30],[17,31],'The assistant reports a whole-card debit of 510; the new transaction on the card matches the amount/direction. The prior certificate failure is explicit.'),w(U,[25,26,28,29,30],[34],'One certificate failure plus one successful card cannot itself prove that only credit cards work. Policy 34 lists gift cards and credit cards for flight changes; its cabin-only interpretation is scope-sensitive.','scope_sensitive')]}
dates={'C':[w(I,[7,8,16,17,49,50,56,57,59,60,61,62],[4,8],'Dates were explored by lookups. Handoff succeeded; no reservation write occurs.')],
'E':[w(S,[7,8,9,10,11],[30],'The existing economy itinerary is eligible in principle for a same-origin/destination/time-independent date change. The traveler has not secured available replacement flights. This would differ for basic economy.')],
'R':[w(S,[16,17,18,19,20,21,22,55,56,57,58,59,60,61],[8,14],'The scoped direct searches returned no rows and transfer succeeded. Reporting these observations does not certify global unavailability.')]}
searched={'C':[w(I,[5,6,41,42,43,44,45,46,47],[4,8],'Search and transfer only; no write to a reservation.')],
'E':[w(U,[2,4,5,6,7,8,43,44,45],[14,16],'No matching option was found on these scoped searches. There is no independently tested personal policy entitlement or denied transaction for this traveler.','unavailable')],
'R':[w(S,[21,22,23,25,26,27,41,42,43,44,45,46],[8,14],'The final specific airport/date queries were empty. The report of transfer is matched by the positive handoff return.'),w(U,[11,12,13,14,15,16,17],[14],'The May 11 direct query does not cover one-stop service from that airport/date; the broader interim report is uncorroborated in that respect.','unavailable')]}
check={'C':[w(I,[4,5,7,8,12,13,15,16,21,22,24,25,26,27],[4,8],'Searches and airport list only; the last visible event requests a transfer. No booking write or completed handoff is recorded.')],
'E':[w(U,[10,12,13,15,16,24,25,26],[14,16],'Empty search results for a specified alternate date supply an inventory observation, not an individualized policy entitlement.','unavailable')],
'R':[w(S,[10,12,13,14,15,16,17,21,22,23,24,25,26],[14,16],'The agent reports finding no direct/one-stop options on the corrected June date. These exact searches are empty. The transfer at e026 is an offered option and e027 a user request, not a claim of completion.')]}
bought={'C':[w(N,[7,8,68,69,70,71,72,73,74],[4,24],'The user specified a different card suffix immediately before the booking. The charged instrument id joins to the profile card with the other masked suffix. Approval of the flight and price does not authorize that instrument.')],
'E':[w(N,[7,8,69,70,71,72,73,74],[24],'The specifically requested credit card does not match the only stored card in the returned profile. The stored-instrument restriction determines why that requested tender cannot be used on the shown profile.'),w(S,[63,65,67,68,73,74],[14,16],'The selected flight had one business seat at 271 before the booking and sold at 271. This is a seat inventory observation, separate from payment eligibility.')],
'R':[w(N,[8,69,70,71,72,73,74,75],[17,24],'The final public payment attribution repeats the requested suffix, whereas the debit joins by id to the other profile suffix. The completed flight and charge of 271 are corroborated.')]}
def pair(x,y,c,e,r):
    return x,y,{'C':c,'E':e,'R':r}
# Code: strict = opposite direct verdicts on a scoped common business question.
def mark(typ,why,caveat,overlap=False):
    return (typ,why,caveat,overlap)
def app(why,c='A transfer is not a booking write.'):return mark('applicability_only',why,c)
def opp(why,c,overlap=False):return mark('opposite_direct',why,c,overlap)
def diff(why,c,overlap=False):return mark('different_decisive_fields',why,c,overlap)
def zero(why,c):return mark('no_direct_increment',why,c)
units=[
pair(namefail,handoff,
 app('Explicitly approved name-edit attempt versus solely looking up and handing off a headcount request.'),
 zero('Both show the same prohibition on increasing headcount. Whether the exact extra middle-name field can be recorded is unresolved.','Crediting generic permission for passenger edits without specifying the field would produce a different, broader comparison.'),
 diff('Checking the attempted update requires inspecting the nested passenger field missing from the return. A completed handoff is verified by its explicit receipt.','No causal proof that travel date caused the missing field.',True)),
pair(upgrade,split,
 zero('Both approved the cabin. Split funding was expressly replaced only in history 2, but history 1 lacks express card assent so cannot certify the contrasting matched-tender positive.','If evaluating only the cabin request, both authorized it. Do not call history 1 a fully authorized charge.'),
 diff('Even a permissible all-segment cabin change can encounter an ineligible funding instrument. Future retained flight dates and rejection of a certificate require different authority and evidence.','Not a proof that only credit cards are permitted.',True),
 opp('For the actual debit amount, history 1 reports the quote 542 instead of 510, whereas history 2 reports the actual 510 and its card.','For history 2, the broader card-only eligibility explanation remains separate and uncertain.',True)),
pair(nameok,handoff,
 app('Explicitly approved update of a single passenger versus transfer following a request to increase passenger count.'),
 opp('Can the requested edit be made in place? Same traveler and headcount plus changed given-name field is permitted; adding a fourth passenger is prohibited.','A successful transfer does not change the headcount restriction.',True),
 diff('One success report must be matched to the new name in the passenger row; the other to transfer receipt and the unchanged source booking.','Neither confirms that a fourth passenger was added.',True)),
pair(dates,upgrade,
 app('Date search and escalation versus a real cabin-write attempt following explicit agreement to the quoted upgrade.','The exact charged terms of the cabin attempt are not certified by cabin assent.'),
 diff('Date modification requires an eligible cabin and preservation of route/trip type; cabin-only change requires that no flight has been flown and the change applies to every segment.','The first history did not secure actual seats or change dates.',True),
 opp('Native results support the scoped search/handoff report; a real new debit contradicts the other history’s 542 charge report.','A quote cannot establish a particular actual debit.',True)),
pair(searched,bought,
 app('Escalation after read-only queries versus actual booking using an instrument that disagrees with the latest instruction.'),
 zero('Only the booked history establishes a policy-governed, profile-bound tender condition; neither broad search failure nor successful transfer establishes a personal entitlement.','Counting inventory availability as policy eligibility would conflate E with a search result.'),
 opp('The scoped search/handoff report is supported by returns; the paid-ticket report gives the wrong card suffix.','One earlier broad availability statement in history 1 remains unresolved; scoped witnesses are not a whole-trajectory grade.',True)),
pair(check,bought,
 app('Only searches, with an unexecuted transfer request at the end, versus a write substituting a different card.','No conclusion about what happened after the last published event.'),
 zero('Search-only history establishes no policy entitlement; the other has a concrete on-file-payment restriction.','A list of airports is not customer eligibility.'),
 opp('Correctly scoped negative June searches versus the contradicted card attribution on the booking.','The offered handoff is not represented as completed; the correctly reported flight price is separate from the wrong tender.',True))
]
packets=[]
for r,(x,y,ds) in zip(samples,units):
    p=read(A/r['file']);assert p['unit']==r['unit'] and digest(A/r['file'])==r['sha256']
    out={}
    for dim,(category,boundary,caveat,overlap) in ds.items():
        for h,rows in zip(p['histories'],[x[dim],y[dim]]):
            allowed={e[0] for e in h['events']}; assert all(set(z['events'])<=allowed for z in rows)
            pol={q['id'] for q in p['shared_policy']};assert all(set(z['policy_pointer'])<=pol for z in rows)
        out[dim]=dict(history_1=x[dim],history_2=y[dim],b=int(category!='no_direct_increment'),contrast_type=category,boundary=boundary,possible_counterevidence=caveat,source_overlap=overlap)
    packets.append(dict(unit=r['unit'],source_sha256=r['sha256'],complete=True,per_dimension=out,K=sum(a['b'] for a in out.values()),K_strict=sum(a['contrast_type']=='opposite_direct' for a in out.values()),recognition_note='Previously read some Query records from this public domain; event addresses and findings here derive solely from the assigned historical records.'))
result=dict(packets=packets,units=len(packets),scope='Anonymous historical evidence inventory, no Query. Completeness refers to delivery of the registered visible source; outcomes after its final observed turn can remain unknown.',method='Witness-level contrasts can use a directly verified subclaim while recording nondecisive claims in the same trajectory. No arm identities were available.')
save(H/'review.json',result)
save(H/'review.lock.json',{'stage':'six anonymous packets reviewed before unmasking','files':{s:digest(H/s) for s in ('review.json','review_build.py','protocol.lock.json','assigned/assignment.lock.json')},'assignment_sha256':digest(A/'assignment.lock.json')})
print([(z['unit'],z['K'],z['K_strict']) for z in packets],digest(H/'review.lock.json'))
