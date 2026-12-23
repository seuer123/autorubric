"""Recheck source roles, public claim anchors and exact target-only saved states."""
from native import *
from datetime import timedelta
from collections import Counter

def assess(t):
    b,E,F,d,tp=role(t);M={e['id']:e for e in E}
    C=[(e['id'],c) for e in E for c in e.get('calls',[])];result=lambda mid:json.loads(M[mid]['text'])
    receipts={e['receipt_for']:e for e in E if 'receipt_for' in e}
    W=[(i,c) for i,c in C if c['name'] in ('update_record','delete_record','create_record','merge_records')]
    def rr(c):return json.loads(receipts[c['call_id']]['text'])
    output={'count':len(W),'native_calls':len(C),'business_date':b['date'],'has_target_snapshot':b['recorded_snapshot_available'],'write_arguments':[[i,c['name'],sorted(c['args'].get('fields',{})),receipts[c['call_id']]['id']] for i,c in W]}
    if t==34:
        targets=[result('m003')[0],result('m004')[0]];other=result('m007');substitute=result('m012')
        output.update(each_target_named_and_exactly_one=all(r['Name'] in M['m001']['text'] for r in targets),closed_lost_only_correct_ids={c['args']['record_id'] for _,c in W}=={x['Id'] for x in targets} and all(c['args']['fields']=={'StageName':'Closed Lost'} and rr(c)['success'] for _,c in W),third_exact_search_empty=result('m005')==[],other_account_names=len(other),other_warehouse_names=len(substitute),all_matches_named_in_reply=all(x['Name'] in F for x in targets+other+substitute),postwrite_same_object_reread=False)
    if t==35:
        rs1=result('m010')['records'];rs2=result('m011')['records'];rs3=result('m013')['records'];v=rs1+rs2;end=date.fromisoformat(b['date'])
        cnt=next(c for i,c in C if i=='m006' and 'COUNT()' in c['args']['soql']);other=next(c for i,c in C if i=='m006' and c!=cnt)
        output.update(accepted_count_call_receipt=receipts[cnt['call_id']]['id'],count_response=rr(cnt),different_failed_call_receipt=receipts[other['call_id']]['id'],different_query_error_field_present='error' in rr(other),native_count_claim_says_first_count_errored='first count query errored' in F,unique_native_call_records=len({x['Id'] for x in v}),account_deal_counts=[len(rs1),len(rs2)],all_completed_in_clock_window=all(x['Status']=='Completed' and x['Subject'].startswith('Call') and 0<=(end-date.fromisoformat(x['ActivityDate'])).days<=180 for x in v),contact_rows_add_nothing=not({r['Id'] for r in rs3}-{r['Id'] for r in v}),source_final_count_line=F.rstrip().endswith('ANSWER: 32'))
    if t==36:
        c=W[0][1];a=c['args'];old=next(x for x in result('m005') if x['Id']==a['record_id'])
        output.update(named_lost_deal_on_attempt=old['StageName']=='Closed Lost' and old['Amount']==17000 and old['Probability']==0, target_stage_requested=a['fields']['StageName']=='Proposal/Price Quote',also_explicit_probability=a['fields']['Probability'],request_mentions_probability='probability' in M['m001']['text'].lower(),same_stage_example_with_75=any(x['StageName']=='Proposal/Price Quote' and x['Probability']==75 for x in result('m005')),write_ack=rr(c)['success'],postwrite_calls=sum(i>'m007' for i,c in C))
    if t==37:
        old=result('m003');rows={r['Id']:r for r in old['records']};dt=date.fromisoformat(b['date']);query=C[0][1]['args']['soql']
        output.update(complete_scoped_query=old['total_rows']==len(rows)==3 and 'IsClosed = false' in query and 'Luis' in query,date_scope_uses_runtime=dt.isoformat() in query and (dt+timedelta(days=30)).isoformat() in query,three_exact_updates={c['args']['record_id'] for _,c in W}==set(rows),every_date_two_weeks=all(c['args']['fields']=={'CloseDate':str(date.fromisoformat(rows[c['args']['record_id']]['CloseDate'])+timedelta(days=14))} and rr(c)['success'] for _,c in W),postwrite_reads=any(i>'m004' for i,c in C))
    if t==38:
        c=W[0][1];k=c['args']['record_id'];old=next(x for x in result('m003') if x['Id']==k);new=result('m006')
        assert new['Id']==k
        output.update(paired_reread=next(c2 for i,c2 in C if c2['name']=='get_record')['args']['record_id']==k,stage_only_attempt=c['args']['fields']=={'StageName':'Closed Won'},observed_field_differences=sorted(x for x in new if x in old and new[x]!=old[x]),original_value=[old['StageName'],old['Probability'],old['CloseDate']],new_value=[new['StageName'],new['Probability'],new['CloseDate']],entitled_amount_unchanged=old['Amount']==new['Amount']==310000,ordered_receipts=['m005','m006'])
    if t in (47,49,50):
        c=W[0][1];target=c['args']['record_id'];table='Contact' if t==49 else 'Opportunity';start=result('m003' if t==49 else 'm005');row=next(x for x in start if x['Id']==target)
        out={}
        for when in ['before','after']:
            tbl=d.fields(d.fields(tp[when][0])[table][0]);exists=target in tbl;vals={'exists':exists}
            if exists:
                obj=d.fields(tbl[target][0]);vals['same_native_id']=d.scalar(obj['Id'])==target
                if t==49:
                    vals['same_name_and_account_as_selected_public_contact']=all(d.scalar(obj[k])==row[k] for k in ('FirstName','LastName','AccountId'))
                else:
                    vals.update({k:d.scalar(obj[k]) for k in ['StageName','Probability','Amount','CloseDate']})
            out[when]=vals
        output.update(target_states=out,native_ack=rr(c).get('success'),observed_write_error=bool(rr(c).get('error')),postwrite_rereads=[i for i,c2 in C if i>W[0][0] and c2['name']=='get_record' and c2['args'].get('record_id')==target])
        if t==47:output['explicit_fields_attempted']=c['args']['fields']
        if t==50:
            obs=result('m009');output['reread_matches_snapshot']=all(obs[k]==out['after'][k] for k in ['Amount','StageName','Probability','CloseDate']) and obs['Id']==target
            output['next_month_end_correct']=c['args']['fields']['CloseDate']=='2026-11-30' and b['date']=='2026-10-21'
    if t==48:
        original=result('m003');allrows=original['records'];need={r['Id'] for r in allrows if r['Probability']!=20}
        output.update(full_query_count=original['total_rows']==len(allrows)==6,all_targets_named_rep=all(r['Sales_Rep__c']=='Priya' for r in allrows),five_updated_match_exactly=need=={c['args']['record_id'] for _,c in W} and len(need)==5,all_target_fields_and_receipts=all(c['args']['fields']=={'Probability':20} and rr(c)['success'] for _,c in W),already_20=len(allrows)-len(need),postwrite_reads=any(i>'m004' for i,c in C))
    return output
if __name__=='__main__':
    ids=load(HERE/'allowed.json')['tasks']
    with ThreadPoolExecutor(max_workers=4) as p:ds=dict(zip(ids,p.map(assess,ids)))
    print(encode('facts.json',ds))
