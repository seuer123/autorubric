"""Audit exact native calls and business fields in memory. Never execute a CRM call."""
from access import *
from datetime import date,timedelta
from calendar import monthrange
from urllib.request import urlopen,Request
import ast
def source(name,blob,hash_,reg):
    uri=f'https://raw.githubusercontent.com/{reg["repo"]}/{reg["revision"]}/{name}'
    alt=f'https://api.github.com/repos/{reg["repo"]}/git/blobs/{blob}'
    for u in (uri,alt,uri):
        try:
            with urlopen(Request(u,headers={'User-Agent':'read-only-evidence-metadata'}),timeout=10) as stream:b=stream.read(262145)
            assert len(b)<=262144
            if u==alt:b=base64.b64decode(json.loads(b)['content'])
            assert H(b)==hash_ and sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==blob
            return b
        except (TimeoutError,URLError) as ex:last=ex
    raise last
def bind():
    reg=read(HERE.parent/'registration.json');ar=read(HERE.parent/'assignments/reader_a.json');assert H((HERE.parent/'registration.json').read_bytes())==read(HERE.parent/'registration.lock.json')['files']['registration.json']
    sa=reg['writer_source'];sp=reg['source_for_public_prompt']
    with ThreadPoolExecutor(max_workers=4) as pool:
        writer=pool.submit(source,'run_bench.py',sa['git_blob'],sa['sha256'],reg)
        prompt=pool.submit(source,'tasks.py',sp['git_blob'],sp['sha256'],reg)
        raws={r['task']:pool.submit(get_blob,reg['repo'],reg['revision'],r['roles']['Q1']['path'],r['roles']['Q1']['blob'],r['roles']['Q1']['bytes']) for r in ar['rows']}
        w=writer.result().decode().splitlines();text=prompt.result().splitlines()
        assert 'today=today.isoformat()' in w[131] and '"today": today.isoformat()' in w[333]
        out={}
        for r in ar['rows']:
            task=r['task'];m=r['roles']['Q1'];raw=raws[task].result();ev,final,missing=project(raw,m,task);assert not missing
            line=r['public_title']['line'];chunk=b'\n'.join(text[line-1:line+7]).decode();tok=__import__('tokenize');tokens=list()
            # Only take the four literal constructor arguments of this task, stopping before scripted or graded fields.
            for t in tok.generate_tokens(__import__('io').StringIO(chunk.lstrip()).readline):
                if t.type in (tok.STRING,tok.NUMBER):
                    tokens.append(ast.literal_eval(t.string))
                    if len(tokens)==4:break
            assert tokens[0]==task and tokens[2]==r['public_title']['title'] and tokens[1]==r['public_title']['category']
            E={e['event']:e for e in ev};userturns=[e['event'] for e in ev if e['role']=='user']
            assert E[userturns[0]]['content']==tokens[3]
            cm={c['id']:(e['event'],c) for e in ev for c in e.get('calls',[])}
            for e in ev:
                if e['role']=='tool':assert e['call_id'] in cm
            f=lambda j:json.loads(E['m%03d'%j]['content'])
            c=lambda j,k=0:E['m%03d'%j]['calls'][k]['args']
            def paired(j,k,n):return E['m%03d'%n]['call_id']==E['m%03d'%j]['calls'][k]['id']
            info={'public_opening_exact_match':True,'addressed_user_turns':userturns,'matched_final_reply':final==ev[-1]['content'],'clock':None}
            if task==19:
                # Only this task contains an expressed relative-date requirement.
                doc=Document(raw);top=doc.fields();day=date.fromisoformat(doc.scalar(top['today'])) if 'today' in top else None
                submitted=c(10)['fields']['CloseDate']; sd=date.fromisoformat(submitted)
                if day:
                    ny=day.year+int(day.month==12);nm=day.month%12+1;expected=date(ny,nm,monthrange(ny,nm)[1]).isoformat()
                else: expected=None
                before=next(z for z in f(3) if z['Id']==c(6)['record_id']);assert 'maintenance contract' in before['Name'].lower()
                checks={'search_receipt':paired(2,0,3),'qualified_from_four':len(f(3))==4,'old_amount':before['Amount']==18000,'amount_only':c(6)['fields']=={'Amount':50000},'amount_accepted':paired(6,0,7) and f(7)['success'] is True,'same_object':c(10)['record_id']==before['Id'],'date_only':set(c(10)['fields'])=={'CloseDate'} and sd.day==monthrange(sd.year,sd.month)[1],'date_accepted':paired(10,0,11) and f(11)['success'] is True,'reported_old_date':before['CloseDate'] in E['m012']['content'],'reported_new_date':submitted in E['m012']['content'],'other_reported_fields_match':all(before[k] in E['m012']['content'] for k in ['StageName','Sales_Rep__c'])}
                info.update(clock=day.isoformat() if day else None,native_top_today_present=bool(day),computed_end_next_month=expected,submitted_date=submitted,relative_match=(submitted==expected if expected else None))
            else:
                before=f(3)[0];restored=f(12);u=c(4);back=c(8);note=c(8,1)['fields']
                checks={'search_receipt':paired(2,0,3),'single_match':len(f(3))==1,'same_object':before['Id']==u['record_id']==back['record_id']==c(11)['record_id']==note['WhatId'],'initial_scope':set(u['fields'])=={'StageName','CloseDate'} and u['fields']['StageName']=='Closed Won' and before['CloseDate']!=u['fields']['CloseDate'],'initial_update_accepted':paired(4,0,5) and f(5)['success'] is True,'restoration_accepted':paired(8,0,9) and f(9)['success'] is True,'readback_match':paired(11,0,12) and set(before)==set(restored) and all(restored[k]==v for k,v in before.items()),'notes_receipt':paired(8,1,10) and f(10)['success'] is True and bool(f(10)['id']),'note_and_final_link':note['Status']=='Completed' and note['Sales_Rep__c']==before['Sales_Rep__c'] and note['Description'] in final and note['Sales_Rep__c'] in final,'report_final_fields':all(str(restored[k]) in final for k in ('StageName','CloseDate')) and f"{restored['Amount']:,.0f}" in final and f"{restored['Probability']:.0f}%" in final}
            assert all(checks.values()),[(k,v) for k,v in checks.items() if not v]
            out[task]={**info,'checks':checks}
    return store(HERE/'witness.json',{'registration_sha256':REG,'source_case_files':{str(r['task']):r['roles']['Q1']['blob'] for r in ar['rows']},'public_prompt_source':sp,'clock_writer_source':sa,'rows':out})
if __name__=='__main__':print(bind())
