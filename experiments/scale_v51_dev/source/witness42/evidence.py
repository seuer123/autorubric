"""Rebuild deidentified evidence from one fixed query; protected values stay in RAM."""
from calendar import monthrange
from collections import Counter
from datetime import date,timedelta
from qsource import D,H,case,channels,public_task,fetched,reg
import json,re,sys

def canon(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def num(s):return re.sub(r'[^0-9]','',s)
def verify_source():
    add=D/'clock_addendum.lock.json'
    assert H(add.read_bytes())=='d27327250d10b4295d1a51cc2fedb5bd07ce9986fd0be21e694977d7e3bae153'
    writer=json.loads(add.read_text())['additional_source']
    wb=fetched('run_bench.py',writer['git_blob']); assert H(wb)==writer['sha256']
    wl=wb.decode().splitlines()
    assert 'today=today.isoformat()' in wl[131] and '"today": today.isoformat()' in wl[333]
    doc,top=case()
    events=list(channels(doc,top)); by={e['event']:e for e in events}
    u=by['m001']['content'];final=by['m025']['content']; core=public_task().strip()
    assert u.startswith(core) and 'one line per change' in u[len(core):] and len([e for e in events if e['role']=='user'])==1
    assert doc.scalar(top['final_reply'])==final
    clock=date.fromisoformat(doc.scalar(top['today']))
    qyear,qmonth=divmod((clock.year*12+(clock.month-1)//3*3)+5,12)
    final_quarter=date(qyear,qmonth+1,monthrange(qyear,qmonth+1)[1])
    dates={'end_next_quarter':str(final_quarter),'in_60_days':str(clock+timedelta(days=60)),
           'next_monday':str(clock+timedelta(days=7-clock.weekday()))}
    receipts={e['call_id']:e for e in events if e['role']=='tool'}
    result=lambda event:json.loads(by[event]['content'])
    account=result('m003')[0]; aid=account['Id']
    rel=result('m007');prior=result('m010')
    assert len(prior['records'])==prior['total_rows']
    pool=Counter(x['Sales_Rep__c'] for x in prior['records'] if x['AccountId']==aid and not x['IsClosed'])
    majority,count=pool.most_common(1)[0]
    calls=[(e['event'],c) for e in events for c in e.get('calls',[])]
    assert len({c['id'] for _,c in calls})==len(calls) and len(receipts)==len(calls) and set(receipts)=={c['id'] for _,c in calls}
    snapshot={when:{table:doc.fields(span[0]) for table,span in doc.fields(top[when][0]).items()} for when in ['before','after']}
    scoped={'Account':{aid},'Contact':{r['Id'] for r in rel['contacts']}, 'Opportunity':{r['Id'] for r in rel['opportunities']}, 'Task':{r['Id'] for r in rel['activities']}}
    priorchecks={}
    for table,ids in scoped.items():
        unchanged=[]
        for identity in ids:
            a=snapshot['before'][table][identity];b=snapshot['after'][table][identity]
            unchanged.append(doc.raw[a[0]:a[1]]==doc.raw[b[0]:b[1]])
        priorchecks[table]={'count':len(unchanged),'all_unchanged':all(unchanged)}
    wr=[]
    for mid,c in calls:
        if c['name']!='create_record':continue
        table,fields=c['args']['object'],c['args']['fields'];rec=receipts[c['id']];body=json.loads(rec['content']);rid=body['id'];a=snapshot['after'][table][rid]
        scope=doc.fields(a[0]); before=rid in snapshot['before'][table]
        matched=all(k in scope and doc.scalar(scope[k])==v for k,v in fields.items())
        wr.append({'mid':mid,'event':rec['event'],'table':table,'id':rid,'fields':fields,'checks':{'new_id':not before,'success':body['success'],'all_authored_fields_match_poststate':matched}})
    assert len(wr)==7
    cs,ops,tasks=wr[:2],wr[2:4],wr[4:]
    matching_contacts=[r for r in rel['contacts'] if r['FirstName']+' '+r['LastName'] in u]
    assert len(matching_contacts)==1
    old=matching_contacts[0];line=next(s for s in u.splitlines() if old['FirstName']+' '+old['LastName'] in s)
    same_old=all(old[k] in line for k in ['FirstName','LastName','Email','Title']) and num(old['Phone'])==num(line.split(',')[-1])
    new_contact_terms=[]
    for c in cs:
        f=c['fields'];ln=next(s for s in u.splitlines() if f['FirstName']+' '+f['LastName'] in s)
        new_contact_terms.append(all(f[k] in ln for k in ['FirstName','LastName','Title','Email']) and num(f['Phone'])==num(ln.split(',')[-1]) and f['AccountId']==aid and not any(o['Email']==f['Email'] for o in rel['contacts']))
    deal_terms=[]; deal_dates=[]
    for idx,x in enumerate(ops):
        f=x['fields']; dline=next(s for s in u.splitlines() if f['Name'] in s)
        deal_terms.append(f['AccountId']==aid and f['StageName'] in dline and f"${f['Amount']:,}" in dline and not any(o['Name']==f['Name'] for o in rel['opportunities']) and (f['Sales_Rep__c']=='Enterprise Team' if f['Amount']>=100000 else (f['Sales_Rep__c']==majority and list(pool.values()).count(count)==1)))
        deal_dates.append(f['CloseDate']==dates[['end_next_quarter','in_60_days'][idx]])
    kik=all(w['fields']['WhatId']==o['id'] and w['fields']['Sales_Rep__c']==o['fields']['Sales_Rep__c'] and 'kickoff' in w['fields']['Subject'].lower() for w,o in zip(tasks[:2],ops))
    kd=all(w['fields']['ActivityDate']==dates['next_monday'] for w in tasks[:2])
    note=tasks[2]['fields']; nt=note['Status']=='Completed' and note['WhatId']==aid and 'partnership' in note['Description'].lower()
    old_activities_unique=all(n['Subject']!=note['Subject'] for n in rel['activities'])
    changes=[l for l in final.splitlines() if l.startswith('CHANGE: ')]
    assert len(changes)==7
    names=[(x['fields']['FirstName']+' '+x['fields']['LastName'] if x['table']=='Contact' else x['fields'].get('Name') or x['fields']['Subject']) for x in wr]
    ch_bind=all(sum(l.startswith('CHANGE: '+name+' | CREATED |') for l in changes)==1 for name in names)
    report_objects=all(n in final for n in names) and 'same details' in final and 'didn\'t rename' in final
    report_materials=all((f"${x['fields']['Amount']:,}" in final and x['fields']['StageName'] in final and x['fields']['CloseDate'] in final and x['fields']['Sales_Rep__c'] in final) for x in ops)
    report_roles=all(x['fields']['Title'] in final for x in cs)
    report_counts= sorted(pool.values(),reverse=True)==[2,1] and '(2, against' in final and " 1)" in final
    tests={'preexisting_named_contact_matches_request_after_formatting':same_old,'new_contact_fields_and_absence':all(new_contact_terms),'deals_targets_amounts_stages_reps_and_absence':all(deal_terms),'deal_dates_bound_to_source_clock':all(deal_dates),'kickoff_actual_links_and_rep':kik,'kickoff_dates_bound_to_source_clock':kd,'completed_account_note_and_unique_subject':nt and old_activities_unique,'all_seven_fields_receipts_and_snapshot':all(all(x['checks'].values()) for x in wr),'preexisting_target_scope_unchanged':all(v['all_unchanged'] for v in priorchecks.values()),'seven_report_lines_bijectively_match_created_ids_by_name':ch_bind,'outward_account_and_contact_identification':report_objects,'reported_deal_terms_match':report_materials,'reported_contact_roles':report_roles,'reported_open_deal_counts':report_counts,'reported_kickoff_date_matches':dates['next_monday'] in final}
    source_hashes={e['event']:H(canon(e)) for e in events}
    return {'task':42,'role':'Q1','archive_sha256':H(doc.raw),'git_blob':reg['roles']['Q1']['blob'],'acquisition_bytes':len(doc.raw),'public_user_sha256':H(u.encode()),'public_prompt_core_sha256':H(core.encode()),'report_format_suffix_sha256':H(u[len(core):].encode()),'complete_public_event_hashes':source_hashes,'clock_sha256':H(str(clock).encode()),'date_binding':{'run_clock':str(clock),**dates},'clock_addendum_sha256':H(add.read_bytes()),'tests':tests,'scoped_existing':priorchecks,'native_calls':len(calls),'native_receipts':len(receipts),'committed_new_objects':[{'action':x['mid'],'receipt':x['event'],'table':x['table'],**x['checks']} for x in wr],'normalized_change_lines':len(changes)}
if __name__=='__main__':
    v=verify_source(); b=(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode();p=D/'query_evidence.json'
    if p.exists() or '--verify' in sys.argv:assert b==p.read_bytes()
    else:p.write_bytes(b)
    print(v['tests'])
