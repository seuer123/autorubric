"""Transient cross-check against actual public source names; emits counts, never identities."""
import json,os,re
from collections import Counter
from pathlib import Path
from build import HERE,load,Document,unpack,public_msgs,NAMEVAL,write,file
def main():
    rows=load(HERE/'source_roles.json')['rows'];order={t['task_alias']:t for t in load(HERE/'role_index.json')['tasks']}; rawpath=Path(os.environ['BANK_V9_CACHE']); stats=Counter();bad=[]; problems=[]
    for r in rows:
        d=Document(unpack((rawpath/r['record_id']).read_bytes()));rows0=public_msgs(d);names=set();sensitive=set()
        for x in rows0:
            if x.get('tool') in ('get_user_information_by_name','get_user_information_by_email'):
                for k,v in re.findall(r'(?m)^\s*(name|email|address|phone_number|date_of_birth)\s*:\s*([^\n\r]{1,120})',x['raw_result']):
                    v=v.strip()
                    if k=='name' and NAMEVAL.fullmatch(v):names.add(v)
                    elif len(v)>5:sensitive.add(v)
            for c in x.get('calls',[]):
                ag=c['args']
                if isinstance(ag,dict):
                    v=ag.get('customer_name')
                    if isinstance(v,str) and NAMEVAL.fullmatch(v):names.add(v)
        stats['traces']+=1;stats['traces_with_explicit_full_customer_name']+=bool(names);stats['checked_source_identity_literals']+=len(names)+len(sensitive)
        t=order[r['task_alias']]
        if r['role']=='Support':j=load(HERE/t['generation']['path'])['support_pool'][r['ordinal']-1]
        else:j=load(HERE/t['reference'][r['ordinal']-1]['path'])['query']
        txt=json.dumps(j,ensure_ascii=False);n=0
        for v in names:
            variants=[v]+[w for w in v.split() if len(w)>1]
            for w in variants:
                if re.search(r'(?<!\w)'+re.escape(w)+r'(?!\w)',txt,re.I):n+=1
        z=sum(v.casefold() in txt.casefold() for v in sensitive)
        if n or z:bad.append({'task':r['task_alias'],'role':r['role'],'ordinal':r['ordinal'],'source_name_form_hits':n,'private_attribute_literal_hits':z})
        for pat in (r'\b[\w.+%-]+@[\w.-]+\.[A-Za-z]{2,}\b',r'\b\d{3}-\d{2}-\d{4}\b',r'<(?:think|analysis)>',r'\b__thought__'):
            if re.search(pat,txt,re.I):problems.append({'role':r['role'],'ordinal':r['ordinal'],'task':r['task_alias'],'rule':pat})
    print(dict(stats),'identity hits',bad,'pattern hits',problems)
    if bad or problems:raise ValueError('privacy verification did not clear')
    write('privacy_receipt.json',{'source_roles_sha256':file(HERE/'source_roles.json'),'checks':dict(stats),'literal_source_name_and_private_attribute_hits':bad,'sensitive_signature_hits':problems,'limits':'Source-attested lookup name, component, address, email, phone and birth-date literals are checked when present; new free-form identifiers without an attestable source field cannot be ruled out by this finite test. Customer names removed as non-evidentiary, no claim of identity equality from placeholder text.'})
if __name__=='__main__':main()
