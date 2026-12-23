"""Read only first-field IDs from pinned base JSONL. Ignore and never decode all other bytes."""
import argparse
import hashlib
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
ROSTER=HERE.parent/'bfcl_batch/v2/roster.json'
REV='cadd76a8dc62984e7bf15ecaf358f070bae745cc'
FILE='BFCL_v4_multi_turn_base_result.json'
MODELS={'Cohere':'command-a-03-2025-FC','Google':'gemini-2.5-flash-FC','Meta':'meta-llama_Llama-3.3-70B-Instruct-FC','Mistral':'mistral-large-2411-FC'}
BASE='https://api.github.com/repos/HuanzhiMao/BFCL-Result/contents/'
RAW='https://raw.githubusercontent.com/HuanzhiMao/BFCL-Result/'+REV+'/'
LIMIT=25_000_000
FILE_LIMIT=12_000_000
HEADER=re.compile(rb'^\s*\{\s*"id"\s*:\s*"(multi_turn_base_[0-9]+)"\s*[,}]')
def sha(data):return hashlib.sha256(data).hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(k,x):
    src=(json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode()
    p=HERE/k
    if p.exists():assert p.read_bytes()==src,p
    else:p.write_bytes(src)
    return sha(src)

def meta(family_model):
    family,model=family_model;where='2025-12-16/result/'+model+'/multi_turn'
    uri=BASE+quote(where,safe='/')+'?ref='+REV
    with urlopen(Request(uri,headers={'User-Agent':'bfcl-ordinary-source-index'}),timeout=30) as f:data=f.read(100_001)
    assert len(data)<=100000
    records=json.loads(data);records=[e for e in records if e['name']==FILE and e['type']=='file']
    assert len(records)==1,(model,'missing exact file')
    r=records[0];assert r['path']==where+'/'+FILE
    return {'family':family,'model':model,'url':RAW+where+'/'+FILE,'path':r['path'],'sha1_git_blob':r['sha'],'bytes':r['size'],'listing_url':uri,'listing_bytes':len(data),'listing_sha256':sha(data)}

def plan():
    roster=load(ROSTER);ids=[r['task'] for r in roster['rows']]
    assert len(ids)==28 and not set(MODELS.values())&set(roster['role_models'].values())
    with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(meta,MODELS.items()))
    s=sum(r['bytes']+r['listing_bytes'] for r in rows)+110372
    protocol={'revision':REV,'release':'2025-12-16','registered_ids':ids,'v25_roster_sha256':sha(ROSTER.read_bytes()),'original_models':roster['role_models'],'additional_families':MODELS,'archives':rows,'preliminary_release_listing_bytes':110372,'max_bytes':LIMIT,'projected_total_response_bytes':s,'policy':'Only pinned multi_turn_base result objects. Outcomes and all log content are opaque to the scanner. Inspect first-field identifiers, count only target IDs, hash bytes in transit, save no trace text. No re-selection; oversized files remain manifest-only. No trace roles, shared starts or labels inferred from ID presence.'}
    save('registration.json',protocol)
    print('registered',[(a['family'],a['bytes']) for a in rows],s,flush=True)

def scan(obj):
    rec,ids=obj
    if rec['bytes']>FILE_LIMIT:
        return {**rec,'status':'manifest_only_file_cap','matched_ids':[],'response_bytes':0}
    sh1=hashlib.sha1(b'blob '+str(rec['bytes']).encode()+b'\0');sh256=hashlib.sha256()
    counts=Counter();total=0;checked=0;unknown_header=0;head=b'';line_start=0;matched_offsets={}
    def header(prefix,offset):
        nonlocal checked,unknown_header
        if not prefix.strip():return
        checked+=1;m=HEADER.match(prefix)
        if not m:unknown_header+=1;return
        raw=m.group(1)
        if raw in ids:
            tid=raw.decode('ascii');counts[tid]+=1;matched_offsets.setdefault(tid,[]).append(offset)
    req=Request(rec['url'],headers={'User-Agent':'bfcl-first-field-metadata','Accept-Encoding':'identity'})
    with urlopen(req,timeout=35) as f:
        assert f.status==200
        if f.headers.get('Content-Length'):assert int(f.headers['Content-Length'])==rec['bytes']
        while b:=f.read(65536):
            sh1.update(b);sh256.update(b);a=0;start=total;total+=len(b)
            assert total<=rec['bytes']
            while a<len(b):
                nl=b.find(b'\n',a)
                end=len(b) if nl<0 else nl
                n=max(0,96-len(head))
                if n:head+=b[a:min(end,a+n)]
                if nl<0:break
                header(head,line_start);head=b'';a=nl+1;line_start=start+a
    if head:header(head,line_start)
    assert total==rec['bytes'] and sh1.hexdigest()==rec['sha1_git_blob']
    return {**rec,'status':'id_and_archive_bound','response_bytes':total,'archive_sha256':sh256.hexdigest(),'nonblank_lines':checked,'other_or_unrecognized_header_lines':unknown_header,'matched_ids':sorted(counts),'counts':counts,'row_start_offsets':matched_offsets}

def run():
    p=load(HERE/'registration.json');ids={x.encode() for x in p['registered_ids']}
    save('scan_registration.json',{'parent_sha256':sha((HERE/'registration.json').read_bytes()),'code_sha256':sha(Path(__file__).read_bytes()),'per_file_bytes':FILE_LIMIT,'all_bytes':LIMIT,'reason':'Set after file-size-only listings, before reading any source result ID. Largest preregistered file is 10.83 MB; all four together are below the original 25 MB budget.'})
    assert sum(r['bytes']+r['listing_bytes'] for r in p['archives'] if r['bytes']<=FILE_LIMIT)+p['preliminary_release_listing_bytes']<=LIMIT
    with ThreadPoolExecutor(max_workers=4) as ex:r=list(ex.map(scan,[(a,ids) for a in p['archives']]))
    tasks={t:[x['family'] for x in r if x.get('counts',{}).get(t)==1] for t in p['registered_ids']}
    save('results.json',{'archives':r,'per_task_unique_additional_families':tasks,'new_full_native_four_way_binding_checked':0,'response_body_bytes':sum(x['response_bytes'] for x in r)+sum(x['listing_bytes'] for x in r)+p['preliminary_release_listing_bytes']})
    print([(x['family'],x['status'],len(x['matched_ids']),x.get('other_or_unrecognized_header_lines')) for x in r],flush=True)
def verify():
    p=load(HERE/'registration.json');r=load(HERE/'results.json')
    assert sha(ROSTER.read_bytes())==p['v25_roster_sha256'] and len(p['registered_ids'])==28
    assert r['response_body_bytes']<=LIMIT and p['additional_families']==MODELS
    for a in r['archives']:
        if a['status']=='manifest_only_file_cap':continue
        assert a['response_bytes']==a['bytes'] and all(v==1 for v in a['counts'].values())
        assert set(a['matched_ids'])<=set(p['registered_ids'])
        assert all(len(v)==1 and 0<=v[0]<a['bytes'] for v in a['row_start_offsets'].values())
    print('offline verified')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('action',choices=['plan','scan','verify']);arg=a.parse_args();{'plan':plan,'scan':run,'verify':verify}[arg.action]()
