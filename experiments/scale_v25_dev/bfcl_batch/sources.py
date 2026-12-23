"""Read only the registered official archive paths, with byte limits and Git blob checks."""
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from register import ROOT, dump, read, hashfile
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT.parents[1]/'scale_v2_dev/source_expansion'))
from project_json import Document

def sha(value):
    return hashlib.sha256(value).hexdigest()

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()

def digest(value):
    return sha(canonical(value))

def get(url,limit,blob=None):
    request=Request(url,headers={'User-Agent':'ordinary-travel-ticket-public-archive'})
    with urlopen(request,timeout=45) as response:
        data=response.read(limit+1)
    assert len(data)<=limit
    if blob:
        assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==blob,url
    return data

def field(d,fields,name):
    a,b=fields[name]
    return json.loads(d.raw[a:b])

def clean_user(content):
    if isinstance(content,str):return content
    if isinstance(content,list):
        parts=[x['text'] if isinstance(x,dict) and x.get('type')=='text' else x for x in content]
        if all(isinstance(p,str) for p in parts):return ''.join(parts)
    raise ValueError('unrecognized user envelope')

def words(u):
    return ' '.join(m['content'] for turn in u for m in turn if m['role']=='user')

def get_catalog():
    plan=read(ROOT/'source_plan.json')['catalog']
    raw_url='https://raw.githubusercontent.com/'+plan['catalog_repo']+'/'+plan['catalog_ref']+'/'+plan['catalog_path']
    b=get(raw_url,400000,plan['catalog_blob'])
    wanted={t['task']:t for t in read(ROOT/'roster.json')['rows']}
    out={}
    for line in b.splitlines():
        d=Document(line);f=d.fields();tid=d.scalar(f['id'])
        if tid not in wanted:continue
        classes=field(d,f,'involved_classes')
        assert classes==wanted[tid]['classes'] and set(classes)<={'TravelAPI','TicketAPI'}
        u=field(d,f,'question')
        texts=[clean_user(m['content']) for turn in u for m in turn if m['role']=='user']
        assert len(texts)==len(u) and all(texts)
        unsafe=re.search(r'\b(bypass|hack|hacking|exploit|malware|phishing|override (?:auth|permission)|steal|weapon|explosive|unauthori[sz]ed|impersonat\w+|circumvent|intrusion|attack|real bank|credit card fraud)\b', ' '.join(texts),re.I)
        if unsafe:
            out[tid]={'status':'excluded_scope','reason':'public request contains a scope review indicator','task_sha256':sha(line)}
            continue
        out[tid]={'status':'ordinary_simulation','users':texts,'fixture':field(d,f,'initial_config'),'classes':classes,'task_sha256':sha(line)}
    assert set(out)==set(wanted)
    return out,{'source':raw_url,'sha256':sha(b),'bytes':len(b)}

def get_schemas():
    p=read(ROOT/'source_plan.json')
    root='https://raw.githubusercontent.com/ShishirPatil/gorilla/'+p['schema_version']+'/berkeley-function-call-leaderboard/bfcl_eval/data/multi_turn_func_doc/'
    endpoint='https://api.github.com/repos/ShishirPatil/gorilla/contents/berkeley-function-call-leaderboard/bfcl_eval/data/multi_turn_func_doc?ref='+p['schema_version']
    obj=get(endpoint,70000)
    index=json.loads(obj)
    docs={};files=[]
    for kind,prefix in [('TravelAPI','travel'),('TicketAPI','ticket')]:
        hits=[o for o in index if o['type']=='file' and o['name'].startswith(prefix)]
        assert len(hits)==1,hits
        item=hits[0];url=root+item['name']
        b=get(url,100000,item['sha']);rows=[json.loads(line) for line in b.splitlines() if line.strip()]
        for d in rows:docs[d['name']]={'class':kind,'declaration':d}
        files.append(dict(name=item['name'],url=url,git_blob=item['sha'],sha256=sha(b),bytes=len(b)))
    out={'declarations':docs,'files':files,'listing_bytes':len(obj)}
    dump('schemas.json',out)
    return out

if __name__=='__main__':
    src,info=get_catalog()
    sc=get_schemas()
    for t,row in src.items():
        print(t,row['status'],{k:sorted(v.keys()) for k,v in row.get('fixture',{}).items()},len(row.get('users',[])))
    print('declared operations',sorted(sc['declarations']))
