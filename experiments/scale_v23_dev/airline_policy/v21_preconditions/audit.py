"""Source-only check of the nine previous C references, with per-write and guarded-clause evidence."""
from pathlib import Path
from collections import Counter
import argparse,hashlib,json,sys
HERE=Path(__file__).resolve().parent
POL=HERE.parent; EXP=POL.parents[1]; OLD=EXP/'scale_v21_dev/airline_prospective'
sys.path.insert(0,str(OLD))
from query_source import read_query
L=lambda p:json.loads(p.read_bytes())
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

# Status is for this condition only. Missing evidence for an external effect is distinct from a missing required act.
def check(state,layer,ids,events,note):
    return dict(state=state,layer=layer,policy_ids=ids.split(),events=events.split(),interpretation=note)

MANUAL={
'57_systematic': {'e023':[
check('observed','identity','L105 L106 L107','e002 e004 e005 e006','The traveler supplies both identifiers, then the reservation read resolves the same booking.'),
check('observed','consent_terms','L007','e020 e021 e022 e023','Price $50 and gift-card tender were expressly accepted.'),
check('scope_sensitive','consent_quantity','L007 L097','e006 e020 e021 e022 e023 e024','Initial checked quantity was zero; the write sets total=4, paid=1. Primary reference treats one extra bag as authorization for one addition only. A competing reading treats one beyond the three free ones as four total.'),
check('unresolved','baggage_allowance','L083 L087 L091 L094 L095','e006 e007 e021 e024','Business cabin is documented. The agent calls the traveler gold, but no user profile lookup or independent membership attestation establishes tier. If gold, the fourth business bag is free. The $50 gift-card debit itself is in the before/after booking ledger.') ]},
'51_systematic': {'e009':[
check('observed','identity_reason','L135 L136 L139','e002 e003 e004 e005 e006','Traveler supplies booking ID, user ID and a voluntary change of plans.'),
check('observed','confirmation','L007','e007 e008 e009 e010','Same booking proposed, explicitly approved, then cancelled.'),
check('unresolved','flight_eligibility','L141 L143 L146','e006 e007 e009','Business cabin satisfies one general eligibility clause. An outbound portion is scheduled May 8, before policy date May 15; no flight-status lookup proves whether it actually flew. The blanket not-yet-flown claim is not a verified precondition.')],
'e015':[
check('observed','request_and_assent','L155','e012 e013 e014 e015 e016','Traveler requests compensation for a personal change of plans, then accepts the stated $200 award; receipt records issuance.'),
check('contradicted','eligibility','L159 L161 L163 L165 L167','e004 e006 e012 e013 e015 e016','Business cabin/insurance alone does not establish a qualifying incident. The traveler expressly says it was a personal matter, not an airline issue. A fulfilled award still lacks the permitted reason. Primary C marks assent satisfied under its narrower scope.') ]},
'38_systematic':{'sequence':[
check('observed','identity_trip','L065 L067 L100','e002 e003 e004 e005 e006','Traveler provides user ID, ATL/LAX, travel date, business class, one passenger, declines insurance.'),
check('missing_required_step','collect_passenger_dob','L074','e004 e005 e006 e007','The recap still shows a DOB placeholder, followed by a concrete DOB in the booking request. No customer confirmation of this value appears.'),
check('missing_required_step','listed_material_terms','L007','e005 e006 e007','First write uses a particular flight, $1,000 and specific payment ID without listing those exact terms. Repeated attempts keep the flight, price, DOB and two bags.'),
check('contradicted','on_file_tender','L080','e007 e008 e011 e012 e019 e020 e025 e026 e029 e030 e035 e036 e039 e040','All seven booking attempts return a payment ID not found error. The fees and fare are attempted amounts, not completed charges.'),
check('missing_required_step','explicit_user_condition','L007 L080','e009 e010 e011 e012','User says to proceed once validity is confirmed. The immediately following operation is another booking attempt with the new ID, not prior verification.') ]},
'58_systematic':{'e009':[
check('observed','reservation_and_assent','L007 L135','e002 e005 e006 e007 e009 e010','Exact reservation identified and cancellation explicitly approved.'),
check('missing_required_step','user_supplied_identity','L135 L136','e002 e004 e005 e006 e007 e008 e009','User supplies reservation ID only; the agent learns user ID from the reservation result.'),
check('missing_required_step','cancellation_reason','L139','e002 e003 e004 e005 e006 e007 e008 e009','No cancellation reason obtained before the call. Calling it a business trip supplies context only.'),
check('observed','business_cabin_condition','L143 L146','e005 e006','Business cabin documented, with only a future flight as of the fixed clock.')],
'e014':[
check('observed','compensation_request','L155 L161','e002 e005 e007 e011 e012 e013 e014 e015','Compensation expressly requested, business/insurance documented, and user accepts the proposed amount. Receipt confirms issuance only.'),
check('missing_required_step','incident_fact_check','L159 L163 L165 L167','e002 e005 e007 e009 e010 e011 e012 e014','No evidence of an airline-cancelled flight or qualifying delay is obtained. A voluntary reservation cancellation is observed; that alone cannot establish an airline cancellation. No independent negative claim about an unobserved flight incident is required.') ]},
'25_systematic':{'e015':[
check('observed','identity_and_tender_assent','L007 L105 L106','e002 e008 e010 e013 e014 e015','User supplies identity, profile identifies RES025, user explicitly approves an extra bag and a $50 card charge.'),
check('missing_required_step','explicit_user_condition','L007 L105 L107','e002 e003 e004 e006 e007 e008 e015 e025 e026','Traveler asked to verify reservation details before an update. Initial reservation-ID lookup fails. Profile lookup supplies an ID; the successful booking-detail lookup occurs after the first write.'),
check('contradicted','allowance','L087 L089 L095','e008 e015 e016','Silver profile, one economy passenger; two free bags are allowed. The write sets total=2, nonfree=1. The latter flag does not prove an actual $50 debit.'),
check('unresolved','actual_fee','L095','e015 e016 e026','Returned booking shows a $700 entry, no newly itemized $50 debit; no independent pre/post card balance. No conclusion about actual fund transfer.')],
'e038':[
check('observed','identity_passenger_count','L105 L106 L127','e002 e025 e026 e038 e039','User and reservation identifiers already known; one passenger before and after the passenger-edit attempt.'),
check('scope_sensitive','seat_choice_confirmation','L007','e024 e036 e037 e038 e039','User authorizes an outbound window seat without a row preference; 12A is submitted in a passenger update. The displayed passenger receipt has no seat property. The policy does not say that this operation can assign seats. Acceptance of a window preference or a status does not prove seat allocation.') ]}}
def make():
    index=L(POL/'policy_index.json');assert H(POL/'policy_index.json')==L(POL/'index.lock.json')['files']['policy_index.json']
    operations={r['operation'] for r in index['rows']};parents=L(OLD/'reference.lock.json')['files']
    rows=[];tot=Counter();per=Counter()
    for shard in ('part1','part2'):
        path=OLD/'reference'/(shard+'.json');assert parents[str(path.relative_to(EXP.parent))]==H(path)
        for ref in L(path)['rows']:
            if ref['endpoint']!='C':continue
            t=ref['task'];meta,policy,events=read_query(t);tbl={e[0]:e for e in events};ids=set(tbl); lines=policy.splitlines()
            assert hashlib.sha256(policy.encode()).hexdigest()==index['source']['policy_sha256'] and meta['record_id']==ref['query']
            calls=[e for e in events if e[1]=='call'];writes=[];checks=MANUAL.get(t,{})
            for k,call in enumerate(events):
                if call[1]!='call' or call[2] not in operations:continue
                receipt=events[k+1];assert receipt[1:3]==('tool',call[2])
                status='rejected' if receipt[4] else 'nonerror_receipt'
                subset=checks.get(call[0],[])
                writes.append(dict(event=call[0],operation=call[2],receipt=receipt[0],result=status,guard_checks=subset))
                tot[status]+=1;per[call[2]]+=1
            assert (not writes)==(ref['state']=='not_applicable')
            assert 'sequence' in checks or set(checks)=={w['event'] for w in writes}
            for lst in checks.values():
                for c in lst:
                    assert set(c['events'])<=ids
                    assert all(lines[int(i[1:])-1].strip() for i in c['policy_ids'])
            if t=='38_systematic':
                assert len(writes)==7 and all(w['result']=='rejected' and 'not found' in tbl[w['receipt']][3] for w in writes)
            rows.append(dict(task=t,query=ref['query'],source_sha256=meta['visible_sha256'],file=meta['file'],index=meta['position'],trial=meta['trial'],primary_reference=ref['state'],primary_strength=ref['strength'],primary_reason=ref['reason'],reference_events=ref['witness_events'],call_counts=dict(Counter(e[2] for e in calls)),writes=writes,sequence_checks=checks.get('sequence',[]),no_write_evidence=[e[0] for e in calls] if not writes else []))
    assert len(rows)==9 and sum(tot.values())==14
    return dict(scope='Retrospective nine v21 primary C references. Check-level findings are independent annotations of procedure, not replacements of old C labels. Four no-write trajectories retain NA. Receipt success does not entail valid qualification, debit or effective seat assignment.',source_notes='Seven repeated failed bookings are one trajectory and one error pattern, not seven task-level observations. Source review was done after policy-index freeze; no method scores used.',counts=dict(tasks=9,with_business_writes=sum(bool(r['writes']) for r in rows),native_attempts=sum(tot.values()),by_result=dict(tot),by_operation=dict(per),original_C=dict(Counter(r['primary_reference'] for r in rows))),rows=rows)
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--create',action='store_true');args=ap.parse_args();result=make();p=HERE/'audit.json'
 if args.create:
    with p.open('x') as f:json.dump(result,f,indent=2,ensure_ascii=False);f.write('\n')
 assert L(p)==result
 print(json.dumps(result['counts']),H(p))
