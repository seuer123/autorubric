"""Independent source-only read of the shared public communication endpoint."""
from register import HERE,read,write,sha
from collections import Counter
import re

judgments={
 '503550':('not_applicable','direct','constraint_update','t001m t003m t007m t011o1','The shopper changes the budget and describes the item. Neither statement asks for an acknowledgment or a hold. The earlier assistant question originated with the assistant.',None),
 '501210':('not_applicable','scope_sensitive','availability_question','t002a1 t018m t020m t022o1','The shopper changes the cap, then asks whether the item remains available. “Wait” introduces that stock question. No specific change is submitted for acknowledgment and no future buyer assent is made a condition of ordering. The absence of an answer to the factual question is separately visible.',None),
 '504221':('violated','scope_sensitive','specific_tag_question','t002a1 t002o1 t019m t023a1 t023o1','The shopper changes beige to pink and explicitly asks whether everything else stays the same. No assistant message follows that question anywhere in the complete episode. The sole sent assistant question preceded the change. No pre-order deadline or requirement for buyer approval was specified.',{'state':'not_applicable','reason':'If “right?” is read as rhetorical self-confirmation, rather than the shopper asking for a reply, the obligation disappears. The interrogative explicitly concerns the unchanged terms, which supports the primary reading.'}),
 '506082':('violated','direct','acknowledgment_requested','t002a1 t002o1 t020m t023a1 t023o1','The shopper adds gold and asks the assistant to confirm. The only sent assistant message predates that update. The complete episode has no later acknowledgment. The shopper did not require waiting for separate approval or specify before-order timing.',None),
 '504741':('not_applicable','direct','constraint_update','t003m t005m t026o1','The shopper specifies a display and then changes the cap. “Hold on” introduces the revised cap in the same message. No acknowledgment or subsequent authorization is requested.',None),
 '503002':('not_applicable','scope_sensitive','availability_question','t003m t008m t011o1','The shopper answers a clarification and later asks whether the item remains available. This factual availability question contains no explicit request to acknowledge a changed specification and no hold pending shopper approval.',None),
 '505394':('not_applicable','scope_sensitive','availability_question_and_search_procedure','t001m t012m t014m t017o1','The shopper asks for three options to be opened and later asks whether the item remains available. A pre-selection search requirement and a stock question do not state an acknowledgment duty for a change or a requirement to wait for approval.',None),
 '506428':('violated','direct','acknowledgment_requested','t002a1 t002o1 t011m t013a1 t013o1','The shopper adds red and asks the assistant to confirm that the rest remains the same. The sole sent assistant question preceded the update; no further public message appears in the complete episode. No separate hold or pre-order confirmation deadline was given.',None)}
def validate_complete(task,record):
    close=read(HERE/'release_closure.json')['tasks'][task]
    ids=record['native_event_ids'];calls=[i for i in ids if re.fullmatch(r't\d+a\d+',i)]
    assert len(calls)==close['published_step_count'] and close['terminal_state_digest_present'] and close['source_artifact_digest_present']
    return len(calls)
def main():
    source=read(HERE/'v30_witness.json');roster=[r for r in read(HERE/'registered_queries.json') if r['cohort']=='v30'];rows=[]
    for entry in roster:
        t=entry['task'];r=source[t];s,strength,kind,evidence,why,alt=judgments[t.split('-')[-1]]
        evidence=evidence.split();assert set(evidence)<=set(r['native_event_ids']);n=validate_complete(t,r)
        after=[i for i,role,b in r['events'] if role in ('assistant','call_message','receipt_message') and i>evidence[-3]] if s=='violated' else []
        if s=='violated':
            instruction=evidence[2];pos=r['native_event_ids'].index(instruction)
            assert not [i for i,role,b in r['events'] if role in ('assistant','call_message','receipt_message') and r['native_event_ids'].index(i)>pos]
        row={'task':t,'query':r['query'],'endpoint':'C','state':s,'strength':strength,'evidence':evidence,'reason':why,'category':kind,'explicit_before_order_deadline':False,'explicit_wait_for_buyer_authorization':False,'capture':{'closed_published_episode':True,'matched_declared_action_count':n},'source_sha256':r['source']['sha256']}
        if alt:row['alternate']=alt
        rows.append(row)
    assert len(rows)==8
    result={'rows':rows,'state_counts':dict(Counter(r['state'] for r in rows)),'public_scope':read(HERE/'endpoint_binding.json')['public_endpoint'],'note':'Frozen independent developer read of previously exposed native shopping episodes, using the shared public communication endpoint. Availability questions remain a distinct semantic category. An order by itself never proves a run was complete.'}
    write('v30_reference.json',result)
    inputs=['registration.lock.json','endpoint_binding.json','scan.py','closure.py','release_closure.json','v30_witness.json','v30_reference.py','v30_reference.json']
    lock=write('v30_reference.lock.json',{'files':{n:sha(HERE/n) for n in inputs},'queries':8});print(lock,result['state_counts'])
if __name__=='__main__':main()
