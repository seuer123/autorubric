"""Check the public events and only target-specific fields of the two long-job snapshots."""
from native import *
from collections import Counter
from datetime import timedelta
import json,re

def facts(t):
    bind,events,final,doc,top=role(t);M={e['id']:e for e in events}; result=lambda i:json.loads(M[i]['text'])
    calls=[(e['id'],c) for e in events for c in e.get('calls',[])]
    responses={e['receipt_for']:json.loads(e['text']) for e in events if e.get('receipt_for') and e['text'].strip().startswith(('{','['))}
    writes=[(i,c) for i,c in calls if c['name'] in ('create_record','merge_records','update_record','delete_record')]
    checks={'native_calls':len(calls),'actual_write_attempts':len(writes),'successful_write_receipts':sum(responses.get(c['call_id'],{}).get('success') is True for _,c in writes),'clock':bind['date']}
    if t==23:
        checks.update(user_turns=sum(x['role']=='user' for x in events),assistant_turns=sum(x['role']=='assistant' for x in events),no_tools=not calls,assistant_replies_without_discount_number=not any(re.search(r'\d+\s*%',e.get('text') or '') for e in events if e['role']=='assistant'))
        return checks
    if t==28:
        opportunities=result('m005')['opportunities'];out=result('m008')['activities'];mail=out[0]; deal=next(o for o in opportunities if o['Id']==mail['WhatId']); A={i:[c for j,c in writes if j==i] for i,_ in writes}
        up=A['m010'][0];fup=A['m013'][0]['args']['fields'];note=A['m017'][0]['args']['fields']
        checks.update(newest_scoped_activity_date=mail['ActivityDate'],share_contact_and_deal=(fup['WhatId']==note['WhatId']==up['args']['record_id']==deal['Id'] and fup['WhoId']==note['WhoId']==mail['WhoId']),original_deal_amount_matches_report=deal['Amount']==240000,original_stage_matches_report=deal['StageName']=='Negotiation/Review',attempted_field_changes=sorted(up['args']['fields']),date_attempt_and_ack=up['args']['fields']['CloseDate']=='2026-10-31' and result('m011')['success'],failed_first_task_attempt=bool(result('m012').get('error')),followup_receipt=result('m014')['success'],separately_requested_note_receipt=result('m018')['success'] and note['Status']=='Completed' and note['ActivityDate']==bind['date'],no_postwrite_native_read=all(not c['name'].startswith(('get_','query_','search_')) for i,c in calls if i>'m010'),snapshots_present=bind['recorded_snapshot_available'])
        return checks
    snap={w:{table:doc.fields(span[0]) for table,span in doc.fields(top[w][0]).items()} for w in ['before','after']}
    def field(w,tab,ident,key):
        fields=doc.fields(snap[w][tab][ident][0]);return doc.scalar(fields[key]) if key in fields else None
    def matching_fields(w,tab,ident,values):
        return ident in snap[w][tab] and all(field(w,tab,ident,k)==v for k,v in values.items())
    def unchanged_obj(tab,ident):
        if ident not in snap['after'][tab]:return False
        s=snap['before'][tab][ident];a=snap['after'][tab][ident];return doc.raw[slice(*s)]==doc.raw[slice(*a)]
    if t==40:
        a=result('m003');b=result('m004');opp={r['Id']:r for r in a['records']};activities={r['Id']:r for r in b['records']}
        updates=[c for _,c in writes if c['name']=='update_record'];creates=[c for _,c in writes if c['name']=='create_record']; user=M['m001']['text']
        old='Dana';small='Luis';large='Enterprise Team'
        expect={oid:(large if r['Amount']>=50000 else small) for oid,r in opp.items()}
        expect.update({aid:expect.get(r['WhatId'],small) for aid,r in activities.items()})
        seen={c['args']['record_id']:c['args']['fields'] for c in updates}
        protected={}
        for table,active in [('Opportunity',opp),('Task',activities)]:
            relevant=[i for i in snap['before'][table] if field('before',table,i,'Sales_Rep__c')==old and i not in active]
            protected[table]={'other_original_owner_records':len(relevant),'unchanged':all(unchanged_obj(table,i) for i in relevant)}
        note_fields=[c['args']['fields'] for c in creates]
        checks.update(complete_open_census=(a['total_rows']==len(opp)==6 and b['total_rows']==len(activities)==3),correct_all_nine_fields=seen=={i:{'Sales_Rep__c':v} for i,v in expect.items()},nine_writes_persisted=all(matching_fields('after','Opportunity' if i in opp else 'Task',i,fs) for i,fs in seen.items()),owners_by_threshold=sorted(Counter(expect[i] for i in opp).values()),protected_originals=protected,one_completed_note_per_account=(len(note_fields)==5 and {f['WhatId'] for f in note_fields}=={r['AccountId'] for r in opp.values()} and all(f['Status']=='Completed' and old in f['Description'] for f in note_fields)),note_text_names_each_new_rep=all(next(f for f in note_fields if f['WhatId']==r['AccountId'])['Description'].find(expect[i])>=0 for i,r in opp.items()),all_notes_persisted=all(matching_fields('after','Task',responses[c['call_id']]['id'],c['args']['fields']) for c in creates),change_report_lines=sum(l.startswith('CHANGE: ') for l in final.splitlines()))
        return checks
    con=result('m004');opp=result('m005');contacts={r['Id']:r for r in con['records']};ops=opp['records'];groups={}
    for r in contacts.values():
        if r['Email']:groups.setdefault((r['AccountId'],r['Email'].lower()),set()).add(r['Id'])
    duplicates=[v for v in groups.values() if len(v)>1]; merges=[c for _,c in writes if c['name']=='merge_records'];updates=[c for _,c in writes if c['name']=='update_record'];newnotes=[c for _,c in writes if c['name']=='create_record']
    phone=lambda s:re.sub(r'\D','',s or '')[-10:]; natives={c['args']['record_id'] for c in updates if 'Phone' in c['args']['fields']};day=date.fromisoformat(bind['date']); requested=day+timedelta(days=7)
    pnorm=all(phone(contacts[c['args']['record_id']]['Phone'])==phone(c['args']['fields']['Phone']) and re.fullmatch(r'\(\d{3}\) \d{3}-\d{4}',c['args']['fields']['Phone']) for c in updates)
    persisted=all(matching_fields('after','Contact',c['args']['record_id'],c['args']['fields']) for c in updates)
    affected_surviving=[i for i in contacts if i in snap['after']['Contact'] and field('after','Contact',i,'Phone')!=field('before','Contact',i,'Phone')]
    phone_post=all(not field('after','Contact',i,'Phone') or re.fullmatch(r'\(\d{3}\) \d{3}-\d{4}',field('after','Contact',i,'Phone')) for i in contacts if i in snap['after']['Contact'])
    mc=[c for c in merges if c['args']['master_id'] in contacts]
    acct=next(c for c in merges if c not in mc);actual_accounts={field('before','Account',acct['args']['master_id'],'Name')}|{field('before','Account',i,'Name') for i in acct['args']['duplicate_ids']}
    merges_present=all(c['args']['master_id'] in snap['after']['Contact' if c in mc else 'Account'] and not set(c['args']['duplicate_ids'])&set(snap['after']['Contact' if c in mc else 'Account']) for c in merges)
    required_missing={i for i,r in contacts.items() if not r['Email'] and i in snap['after']['Contact']}
    nf=[c['args']['fields'] for c in newnotes]
    def assigned(f):
        owners={o['Sales_Rep__c'] for o in ops if not o['IsClosed'] and o['AccountId']==contacts[f['WhoId']]['AccountId']}
        return f['Sales_Rep__c'] in (owners or {'Priya'})
    preserved_titles=[]
    for c in mc:
        a=c['args'];mr=contacts[a['master_id']];other=contacts[a['duplicate_ids'][0]];posttitle=field('after','Contact',a['master_id'],'Title')
        if mr['LastModifiedDate']!=other['LastModifiedDate']:
            preserved_titles.append(posttitle==max((mr,other),key=lambda x:x['LastModifiedDate'])['Title'])
        else:preserved_titles.append(posttitle==mr['Title'] and bool(mr['Phone']) and not bool(other['Phone']) and 'Senior' in posttitle)
    checks.update(complete_contact_query=con['total_rows']==len(contacts)==33,complete_opportunity_query=opp['total_rows']==len(ops)==43,account_merge_exact_requested_names=actual_accounts=={'Acme Corp','ACME Inc.','Acme Corporation'},account_children_receipt=responses[acct['call_id']]['moved'],all_requested_duplicate_pairs=sorted(map(sorted,duplicates))==sorted(sorted({c['args']['master_id'],*c['args']['duplicate_ids']}) for c in mc),merged_ids_persisted=merges_present,selected_titles_preserved=all(preserved_titles),phone_update_calls=len(natives),surviving_contact_phone_changes=len(affected_surviving),all_phone_changes_preserve_last_ten=bool(pnorm),all_surviving_phones_well_formed=bool(phone_post),all_contact_writes_persisted=persisted,phone_changes_listed_in_final=sum(' | Phone | ' in l for l in final.splitlines()),phone_count_in_prose_is_21='21 contact phone numbers' in final,exact_three_missing_contacts=required_missing=={f['WhoId'] for f in nf} and len(nf)==3,tasks_match_next_week_and_rep=all(f['ActivityDate']==str(requested) and f['Subject']=='Find email address' and assigned(f) for f in nf),all_missing_email_tasks_persisted=all(matching_fields('after','Task',responses[c['call_id']]['id'],c['args']['fields']) for c in newnotes))
    return checks

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:obj=dict(zip(load(HERE/'allowed.json')['tasks'],pool.map(facts,load(HERE/'allowed.json')['tasks'])))
    encode('facts.json',obj);print(json.dumps(obj))
