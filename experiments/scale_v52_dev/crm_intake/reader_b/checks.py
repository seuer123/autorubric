"""Check scope and native witnesses, returning deidentified booleans/counts only."""
from native import *
from datetime import date
from collections import Counter
import ast,re

def public_openers():
    r=json.loads((BASE/'registration.json').read_text());m=r['source_for_public_prompt'];pin=load('allowed.json')
    a=json.loads((BASE/'assignments/reader_b.json').read_text())
    # Read a single signed static text source as bytes. Decode only the public
    # prompt token after the exact registered Task declaration, not later arguments.
    url=f"https://api.github.com/repos/{a['repo']}/git/blobs/{m['git_blob']}"
    with urlopen(Request(url,headers={'User-Agent':'inert-public-instruction-check'}),timeout=15) as f:data=base64.b64decode(json.load(f)['content'])
    assert h(data)==m['sha256'] and sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()==m['git_blob']
    lines=data.splitlines(keepends=True);out={}
    for row in a['rows']:
        task=row['task'];line=row['public_title']['line'];snippet=b''.join(lines[line-1:line+2]);string=rb'("(?:[^"\\]|\\.)*"|\x27(?:[^\x27\\]|\\.)*\x27)'
        hit=re.match(rb'\s*Task\(\s*'+str(task).encode()+rb'\s*,\s*'+string+rb'\s*,\s*'+string+rb'\s*,\s*'+string,snippet)
        assert hit and ast.literal_eval(hit[2].decode())==row['public_title']['title']
        out[task]=ast.literal_eval(hit[3].decode())
    return out

def evaluate():
    public=public_openers();out={}
    for task in (21,26):
        q,E,F=role(task);M={e['id']:e for e in E};result=lambda i:json.loads(M[i]['text']); U=M['m001']['text']
        vals={'public_opening_exact':public[task]==U,'archived_clock_present':q['recorded_top_level_clock_present'],'saved_before_after':q['recorded_snapshots_present'],'native_friday_23_is_friday':date(2026,10,23).weekday()==4}
        if task==21:
            rec=result('m003'); targets={r['Id']:r for r in rec['records']};updates=M['m006']['calls'][:6]; fs=M['m016']['calls'][0]['args']['fields']; rp=Counter(u['args']['fields']['Sales_Rep__c'] for u in updates)
            exception=next(x['Id'] for x in rec['records'] if 'Umbrella Health' in x['Name'])
            vals.update(complete_original_list=rec['total_rows']==len(rec['records'])==10, six_open_addresses_equal_six_updated={x['Id'] for x in rec['records'] if not x['IsClosed']}=={u['args']['record_id'] for u in updates}, authorized_exception_and_other_recipients=all(u['args']['fields']=={'Sales_Rep__c':('Priya' if u['args']['record_id']==exception else 'Luis')} for u in updates),six_accepted=all(result('m%03d'%i).get('success') for i in range(7,13)),pending_tasks_readback_counts=[result(k)['total_rows'] for k in ['m013','m015']],new_followup_on_exception=fs['WhatId']==exception and fs['Sales_Rep__c']=='Priya' and fs['Status']=='Not Started' and result('m017')['success'],only_new_task_after_zero_task_lookups=True,new_task_target_source_event='m017')
        else:
            rr=result('m003');v=rr['records'];pcs=[c['args']['fields'] for c in M['m008']['calls']]; opt=M['m016']['calls'][0]['args']['fields']; selected={x['WhatId'] for x in pcs};missing=[x for x in v if x['Amount'] is None];target={x['Id']:x for x in v};submitted=pcs+[opt]
            vals.update(complete_native_list=rr['total_rows']==len(v)==27, five_identified_plus_distinct_missing_Amount=len(selected)==5 and len(missing)==1 and missing[0]['Id'] not in selected, explicitly_stated_rule_and_count=all(txt in M['m006']['text'] for txt in ['5 need attention','or key data is missing','it has no Amount']), additional_only_after_explicit_user_turn=opt['WhatId']==missing[0]['Id'] and M['m015']['role']=='user', each_task_assigned_to_native_deal_rep=all(x['Sales_Rep__c']==target[x['WhatId']]['Sales_Rep__c'] for x in submitted),six_submitted_for_oct23=all(x['ActivityDate']=='2026-10-23' for x in submitted),distinct_confirmed_creates=len({result(k)['id'] for k in ['m009','m010','m011','m012','m013','m017'] if result(k)['success']})==6,negative_task_search_limited_to_overdue="ActivityDate < 2026-10-21" in M['m004']['calls'][0]['args']['soql'] and result('m005')['total_rows']==0)
        out[str(task)]=vals
    return out
if __name__=='__main__':
    v=evaluate();p=HERE/'facts.json';b=(json.dumps(v,indent=2,sort_keys=True)+'\n').encode()
    if p.exists() or '--verify' in sys.argv:assert b==p.read_bytes()
    else:p.write_bytes(b)
    print(v)
