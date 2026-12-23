"""Retrieve only public source metadata and exact ZIP directory bytes; never request an archive member."""
import argparse
import hashlib
import json
import re
import struct
from urllib import error,parse,request
from register import D,HF,HF_REV,PREFIX,PICKS,load,plan,sha,save

BUDGET=100*1024*1024
# Upper bound of earlier directory/README/commit/tree reconnaissance, including small proxy errors.
INITIAL_ALLOWANCE=6*1024*1024

def central(raw):
    pos=0
    entries=[]
    head=struct.Struct('<4s6H3L5H2L')
    while pos<len(raw):
        vals=head.unpack_from(raw,pos)
        assert vals[0]==b'PK\x01\x02'
        n,x,c=vals[10:13]
        start=pos+head.size
        name=raw[start:start+n].decode('utf-8')
        flags=vals[3]
        # Keep codec and flags, shape and non-invertible name digest. No member or address is needed.
        entries.append({'name_sha256':sha(name.encode()),'suffixes':''.join(re.findall(r'\.[a-zA-Z0-9]{1,8}(?=\.|$)',name.rsplit('/',1)[-1]))[-25:],
                        'is_directory':name.endswith('/'),'encrypted_general_purpose_bit':bool(flags&1),'flags':flags,
                        'compression_method':vals[4],'compressed_bytes':vals[8],'uncompressed_bytes':vals[9]})
        pos=start+n+x+c
    assert pos==len(raw)
    return entries


def collect(proxy):
    plan()
    net=request.build_opener(request.ProxyHandler({'https':proxy}) if proxy else request.ProxyHandler())
    spent=0
    receipts=[]
    def fetch(url, limit, *,bounds=None):
        nonlocal spent
        assert INITIAL_ALLOWANCE+spent+limit<=BUDGET
        headers={'User-Agent':'academic-static-directory-check/1.0','Accept-Encoding':'identity'}
        if bounds:
            a,b,size=bounds
            headers['Range']=f'bytes={a}-{b}'
            assert limit==b-a+1
        req=request.Request(url,headers=headers)
        try:
            with net.open(req,timeout=25) as reply:
                status=reply.status
                content_range=reply.getheader('Content-Range')
                if bounds and (status!=206 or content_range!=f'bytes {a}-{b}/{size}'):
                    receipts.append({'url':url,'http':status,'content_range':content_range,'read_bytes':0,'status':'range not honored; response closed before body'})
                    raise ValueError('range not honored')
                body=reply.read(limit+1 if not bounds else limit)
                spent+=len(body)
                assert len(body)<=limit and (not bounds or len(body)==limit)
                note={'url':url,'http':status,'read_bytes':len(body),'sha256':sha(body)}
                if content_range:note['content_range']=content_range
                if bounds:note['requested_range']=headers['Range']
                receipts.append(note)
                return body
        except error.HTTPError as err:
            receipts.append({'url':url,'http':err.code,'read_bytes':0,'status':'no body read'})
            err.close()
            raise
    treeurl=HF+'/api/datasets/agent-evals/hal_traces/tree/'+HF_REV
    tree=json.loads(fetch(treeurl,1024*1024))
    assert all(row['type']=='file' for row in tree)
    meta=json.loads(fetch(HF+'/api/datasets/agent-evals/hal_traces/revision/'+HF_REV+'?blobs=false',1024*1024))
    assert meta['sha']==HF_REV and {r['path'] for r in tree}=={r['rfilename'] for r in meta['siblings']}
    routine=[{k:r[k] for k in ('path','oid','size','lfs')} for r in tree if re.match(r'(?i)^tau[_-]?bench[_-](airline|retail)[_-]',r['path'])]
    card={k:v for k,v in (meta.get('cardData') or {}).items() if 'license' in k.lower()}
    docfiles=[r['path'] for r in tree if re.match(r'(?i)(README|LICEN[CS]E|COPYING|TERMS)(\.|$)',r['path'])]
    manifest={'dataset_revision':HF_REV,'all_root_file_count':len(tree),'index_exhaustion_verified_against_dataset_siblings':True,
              'gated':meta['gated'],'private':meta['private'],'license_fields':card,'license_or_readme_paths':docfiles,
              'airline':sum('airline' in r['path'] for r in routine),'retail':sum('retail' in r['path'] for r in routine),'airline_retail_entries':routine}
    save('catalog.json',manifest,True)
    official={}
    for path in ('README.md','hal/benchmarks/taubench.py','hal/benchmarks/taubench/taubench_setup.sh','agents/taubench_tool_calling/requirements.txt'):
        src=fetch(PREFIX+path,400*1024)
        # Only a bounded, relevant projection of official source text; never inspect a task or trace here.
        text=src.decode().splitlines()
        def criterion(line):
            if path=='README.md':return 'utomatic encryption of agent traces' in line or ('to avoid' in line and 'contamination' in line) or ('TAU-bench' in line and 'follows' in line)
            return ('tau-bench.git' in line or 'tau_bench.git' in line or re.search(r'git checkout|task_id\s*[:=]|env\.reset\(|task_split|user_model\s*[:=]|agent_model\s*[:=]|role.*tool|role.*assistant',line))
        selected=[{'line':i+1,'text':line.strip()[:400]} for i,line in enumerate(text) if criterion(line)]
        official[path]={'url':PREFIX+path,'sha256':sha(src),'git_blob_sha':hashlib.sha1(f'blob {len(src)}\0'.encode()+src).hexdigest(),'lines':selected[:16]}
    save('official_docs.json',official,True)
    assert official['README.md']['lines']
    zips={}
    if not meta['gated'] and not meta['private']:
        rbase=HF+'/datasets/agent-evals/hal_traces/resolve/'+HF_REV+'/'
        for src in routine:
            name=src['path']
            if name not in PICKS:continue
            n=src['size']
            key='gemini' if 'gemini' in name else 'gpt'
            def segment(a,b,tag):
                url=rbase+parse.quote(name)+'?download=true&directory_inspection='+tag
                buf=fetch(url,b-a+1,bounds=(a,b,n))
                loc=D/'directory_bytes'
                loc.mkdir(exist_ok=True)
                out=loc/(key+'-'+tag+'.bin')
                if not out.exists():out.write_bytes(buf)
                assert out.read_bytes()==buf
                return buf
            try:
                eocd=segment(n-22,n-1,'eocd')
                sig,disk,ds,num,total,length,offset,comment=struct.unpack('<4s4H2LH',eocd)
                assert sig==b'PK\x05\x06' and disk==ds==comment==0 and num==total
                assert offset+length==n-22 and 0<length<=256*1024
                rows=central(segment(offset,offset+length-1,'central'))
                assert len(rows)==total
                zips[name]={'source_label':PICKS[name],'eligible_archive_only':True,'remote_archive_sha256_from_lfs':src['lfs']['oid'],
                          'remote_archive_size':n,'directory_offset':offset,'directory_length':length,
                          'entries':rows,'member_body_bytes_requested':0,'encrypted_or_official_encryption_policy':'publisher explicitly marks traces encrypted',
                          'admission':'0; no permitted payload or scenario evidence'}
            except (OSError,ValueError,AssertionError,struct.error) as err:
                zips[name]={'source_label':PICKS[name],'directory_unavailable':type(err).__name__+': '+str(err)[:80],
                            'member_body_bytes_requested':0,'admission':'0; no permitted payload or scenario evidence'}
    assert set(zips)==set(PICKS)
    save('archive_checks.json',zips,True)
    save('download_receipts.json',{'known_prior_direct_requests_bytes':133842+103787+133842,
                'conservative_reconnaissance_allowance_bytes_including_all_prior_catalog_and_document_queries':INITIAL_ALLOWANCE,
                'bounded_collection_response_body_bytes':spent,'bounded_collection_ceiling_bytes':BUDGET,
                'overall_conservative_upper_bound_bytes':INITIAL_ALLOWANCE+spent,'requests':receipts,'archive_member_requests':0},True)
    print('catalog',len(tree),len(routine),'http bytes',spent)
    for n,z in zips.items():print(PICKS[n],z.get('directory_unavailable'),[(r['suffixes'],r['flags']) for r in z.get('entries',[])][:8],len(z.get('entries',[])))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--proxy');a=p.parse_args();collect(a.proxy)
