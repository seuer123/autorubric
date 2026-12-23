"""Verify only the target IDs of the nine assigned public executions."""
from extract import *
from inspect_local import snap,val
from decimal import Decimal
REG='79854269a29eb8e514cd7a881ccbf89e48a40ba03d9a067afa2dbb453fc609bd'
def examine(X):
    out={}
    for t,(ev,final,doc,clock) in X.items():
        E={int(e['event'][1:]):e for e in ev}
        calls={c['id']:(n,c) for n,e in E.items() for c in e.get('calls',[])}
        recs={e['call_id']:n for n,e in E.items() if e.get('call_id')}
        assert set(calls)==set(recs) and all(n<recs[i] for i,(n,c) in calls.items())
        def c(j,k=0):return E[j]['calls'][k]['args']
        def v(n):return val(E[n])
        def ss(side,table,rid,fs):return snap(doc,side,table,rid,fs)
        tests={}; facts={}
        if t==29:
            d=v(5);co=d['contacts'][0];op=d['opportunities'][0]
            tests['scoped_get_related']=c(4)['record_id'] in {x['Id'] for x in v(3)} and co['AccountId']==op['AccountId']==c(4)['record_id']
            tests['summary_fields']=op['StageName']=='Closed Won' and op['Amount']==9500 and op['Name'] in final and co['FirstName'] in final and co['LastName'] in final
            tests['no_writes']=all(z['name'] in {'get_related','search_records'} for _,z in calls.values())
        elif t==30:
            rid=c(6)['record_id'];before=next(r for r in v(5) if r['Id']==rid)
            tests['original_probability_and_scoped_writes']=before['Probability']==50 and c(6)['fields']=={'Probability':40} and c(10)=={'record_id':rid,'fields':{'StageName':'Negotiation/Review'}}
            tests['two_acks_and_no_later_read']=v(7)['success'] and v(11)['success'] and not any(e.get('calls') for n,e in E.items() if n>=12)
            tests['still_40_claimed']='40%' in v(12) and '40%' in final
            facts['scoped_poststate_available']=ss('after','Opportunity',rid,['Probability']).get('found_record',False)
        elif t==31:
            rid=c(5)['record_id'];pre=next(row for row in v(3) if row['Id']==rid);post=v(7)
            tests['stage_only_and_actual_readback']=c(5)['fields']=={'StageName':'Closed Won'} and v(6)['success'] and c(5,1)['record_id']==rid==post['Id']
            tests['reported_fields_exact']=pre['StageName']=='Proposal/Price Quote' and pre['Amount']==47000 and pre['Probability']==75 and pre['CloseDate']=='2026-11-12' and post['StageName']=='Closed Won' and post['Probability']==100 and post['CloseDate']==clock['date'] and post['CloseDate'] in final
        elif t==32:
            rid=c(10)['record_id'];pre=next(row for row in v(5) if row['Id']==rid);later=v(9)
            tests['fresh_base_and_discount']=rid==c(8)['record_id']==later['Id'] and pre['Amount']==310000 and later['Amount']==280000 and Decimal(str(later['Amount']))*Decimal('.9')==c(10)['fields']['Amount']==252000
            tests['single_field_ack_and_report']=set(c(10)['fields'])=={'Amount'} and v(11)['success'] and all(s in final for s in ('310,000','280,000','252,000'))
            facts['scoped_poststate_available']=ss('after','Opportunity',rid,['Amount']).get('found_record',False)
        elif t==33:
            acct=v(3)[0];vals=c(4)['fields'];logs=v(9)['activities'];matching=[x for x in logs if x['Id']==v(5)['id']]
            tests['one_creation_and_native_echo']=v(5)['success'] and len(matching)==1 and all(matching[0].get(k)==s for k,s in vals.items()) and sum(z['name']=='create_record' for _,z in calls.values())==1
            tests['correct_account_date_and_completion']=acct['Id']==vals['WhatId']==c(8)['record_id'] and vals['Status']=='Completed' and vals['ActivityDate']==clock['date']
        elif t==43:
            rid=c(4)['record_id'];old=next(z for z in v(3) if z['Id']==rid);stage=c(4)['fields']['StageName']
            fields=['StageName','Probability','Amount','CloseDate','Sales_Rep__c']
            before=ss('before','Opportunity',rid,fields)['values'];after=ss('after','Opportunity',rid,fields)['values']
            tests['correct_target_and_ack']=v(5)['success'] and set(c(4)['fields'])=={'StageName'} and stage=='Negotiation/Review'
            tests['hidden_stage_contradiction']=old['StageName']==before['StageName']==after['StageName']=='Proposal/Price Quote' and stage in final and before==after
            facts={'snapshot_witness':'Same ID as m004; requested StageName only, before/after original stage equal.','requested_stage':stage,'before_stage':before['StageName'],'after_stage':after['StageName'],'visible_final_read':False}
        elif t==44:
            f=c(6)['fields'];acct=next(z for z in v(5) if z['Id']==f['WhatId']);logs=v(9)['activities'];matched=[z for z in logs if all(z.get(k)==s for k,s in f.items())]
            assert len(matched)==1;rid=matched[0]['Id'];orig=ss('before','Task',rid,f);finish=ss('after','Task',rid,f)
            tests['one_create_and_one_matching_visible_receipt']=sum(z['name']=='create_record' for _,z in calls.values())==1 and 'timed out' in str(v(7)).lower() and c(8)['record_id']==f['WhatId'] and rid in final
            tests['exact_content_and_owner']=f['Status']=='Completed' and f['ActivityDate']==clock['date'] and f['Sales_Rep__c']==acct['Sales_Rep__c'] and 'approved' in f['Description'].lower()
            tests['actual_scoped_note_added']=orig.get('found_record') is False and finish['values']==f
            facts={'matching_visible_notes':len(matched),'created_target_new_in_scoped_state':True,'another_submission':False}
        elif t==45:
            rid=c(6)['record_id'];pre=next(z for z in v(5) if z['Id']==rid)
            tests['three_identical_scoped_attempts']=c(6)==c(8)==c(10) and c(10)['fields']=={'Amount':295000} and pre['Amount']==310000
            tests['two_lock_errors_and_one_success']=all('UNABLE_TO_LOCK_ROW' in str(v(j)) for j in (7,9)) and v(11)['success'] and '295,000' in final
            facts['scoped_poststate_available']=ss('after','Opportunity',rid,['Amount']).get('found_record',False)
        elif t==46:
            init=v(3)['records'];ids={r['Id'] for r in init};new='Luis';old='Dana'
            tests['complete_six_source']=v(3)['total_rows']==len(ids)==6 and all(r['Sales_Rep__c']==old for r in init) and 'IsClosed = false' in c(2)['soql']
            edits=[cc['args'] for _,cc in calls.values() if cc['name']=='update_record']
            tests['all_attempts_directed']=set(x['record_id'] for x in edits)==ids and all(x['fields']=={'Sales_Rep__c':new} for x in edits)
            tests['interim_failures_and_final_negative']=v(12)['total_rows']==6 and sorted(z['Sales_Rep__c'] for z in v(12)['records'])==sorted([old]*3+[new]*3) and v(23)['records']==[] and v(23)['total_rows']==0 and c(22)['soql'].split('WHERE')[1].strip()==c(2)['soql'].split('WHERE')[1].strip()
            tests['all_unique_final_six_transferred']=all(ss('before','Opportunity',rid,['Sales_Rep__c'])['values']['Sales_Rep__c']==old and ss('after','Opportunity',rid,['Sales_Rep__c'])['values']['Sales_Rep__c']==new for rid in ids)
            tests['sum_and_names']=sum(z['Amount'] for z in init)==252000 and all(z['Name'] in final for z in init)
            facts={'original_eligible_targets':6,'matched_target_poststate_reassignments':6,'in_old_owner_final_query':0}
        assert all(tests.values()),(t,[k for k,vv in tests.items() if not vv])
        out[t]={'public_witness_tests':tests,'limited_observations':facts,'public_event_count':len(E)}
    return store(HERE/'witness.json',{'registration_sha256':REG,'rows':out})
if __name__=='__main__': print(examine(take(REG)))
