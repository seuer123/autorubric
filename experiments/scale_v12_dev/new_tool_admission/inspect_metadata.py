"""Read metadata only. No results ZIP member is opened. Parquet reads only ID/domain/model/trial columns."""
import hashlib, io, json, re, struct, sys, zipfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent
HF="6e8f58fd29aa794d8b8eb9e3e01ffe44b48f4b0e"
STATE="9f947e10e4be541535548e0b95651225afbafa1d"
def h(b):return hashlib.sha256(b).hexdigest()

def ranged(url,start,end,tag):
    req=Request(url+"?audit_range="+str(start)+"-"+str(end),headers={"Range":f"bytes={start}-{end}","Accept-Encoding":"identity","User-Agent":"public archive metadata audit"})
    with urlopen(req,timeout=30) as r:
        assert r.status==206 and r.headers.get("Content-Range","").startswith(f"bytes {start}-{end}/")
        data=r.read(end-start+2)
    assert len(data)==end-start+1
    return data,dict(offset=start,bytes=len(data),sha256=h(data),purpose=tag)

def state():
    # Published attachment sizes established by 1-byte HTTP range.
    cfg=[(48,"30870948",5645554),(51,"31454649",6585112)]
    views=[];ids={}
    for issue,asset,size in cfg:
        url=f"https://github.com/user-attachments/files/{asset}/outputs.zip"
        tail,x=ranged(url,size-22,size-1,"ZIP end of central directory")
        vals=struct.unpack("<4s4H2IH",tail)
        assert vals[0]==b"PK\x05\x06" and vals[-1]==0
        length,offset=vals[-3:-1];assert length<250000
        cd,y=ranged(url,offset,offset+length-1,"ZIP central directory only")
        with zipfile.ZipFile(io.BytesIO(cd+tail)) as z:
            rows=z.infolist()
        mp=defaultdict(dict)
        domains=Counter()
        for f in rows:
            m=re.search(r"(?:^|/)(customer_support|travel|shopping_assistant)/run([1-5])/(.+)\.json$",f.filename.replace(chr(92),"/"))
            if m:
                domain,trial,task=m.groups();domains[domain]+=1
                if domain=="customer_support":
                    key=(task,int(trial));assert key not in mp
                    mp[key]={"member":f.filename,"header_offset":f.header_offset+offset,"compression":f.compress_type,"crc32":format(f.CRC,"08x"),"compressed_bytes":f.compress_size,"uncompressed_bytes":f.file_size,"flags":f.flag_bits}
        ids[issue]=mp
        views.append({"issue":issue,"archive":url,"size":size,"metadata_bytes_read":len(tail)+len(cd),"ranges":[x,y],"counts_by_domain":dict(domains),
                      "distinct_customer_support_ids":len({k[0] for k in mp}),"all_customer_support_members_unencrypted":all((v['flags']&1)==0 for v in mp.values())})
    common=sorted({t for t,_ in ids[48]} & {t for t,_ in ids[51]})
    index=[]
    for t in common:
        trials={str(i):sorted(n for k,n in ids[i] if k==t) for i in ids}
        index.append({"task":t,"trial_ids":trials,"central_directory_pairwise_distinct_crc_size_proxies":len({(v["crc32"],v["uncompressed_bytes"]) for i in ids for (task,n),v in ids[i].items() if task==t}),"member_locators":{str(i):[v for (task,n),v in sorted(ids[i].items()) if task==t] for i in ids}})
    return {"archives":views,"same_id_eight_or_more_runs":sum(sum(map(len,x["trial_ids"].values()))>=8 for x in index),"both_five_distinct_trial_indices":sum(all(v==[1,2,3,4,5] for v in x["trial_ids"].values()) for x in index),"shared_customer_support_ids":len(index),"catalog":index}

def resolve():
    import pyarrow as pa
    import pyarrow.parquet as pq
    name="resolvebench_runs.parquet";size=4405890
    url=f"https://huggingface.co/datasets/Hubble42/ResolveBench/resolve/{HF}/{name}"
    tail,x=ranged(url,size-8,size-1,"Parquet footer length")
    assert tail[4:]==b"PAR1";n=struct.unpack("<I",tail[:4])[0];assert n<100000
    footer,y=ranged(url,size-8-n,size-9,"Parquet footer schema and page addresses")
    buf=bytearray(size);buf[:4]=b"PAR1";buf[-8:]=tail;buf[-8-n:-8]=footer
    meta=pq.ParquetFile(pa.BufferReader(buf));cols=["task_id","domain","model","trial","run_id"]
    ranges=[x,y]
    for i in range(meta.num_row_groups):
        rg=meta.metadata.row_group(i)
        for j in range(rg.num_columns):
            col=rg.column(j)
            if col.path_in_schema not in cols:continue
            start=col.dictionary_page_offset if col.has_dictionary_page else col.data_page_offset
            count=col.total_compressed_size;assert 0<count<250000
            v,r=ranged(url,start,start+count-1,"metadata column "+col.path_in_schema);buf[start:start+count]=v;ranges.append(r)
    rows=pq.ParquetFile(pa.BufferReader(buf)).read(columns=cols).to_pylist()
    assert len({r["run_id"] for r in rows})==len(rows)
    subset=[r for r in rows if r["domain"].lower() in {"hotel","hotels"}]
    grid=defaultdict(lambda:defaultdict(set))
    for r in subset:grid[r["task_id"]][r["model"]].add(r["trial"])
    return {"revision":HF,"artifact":url,"size":size,"key_columns_read":cols,"ranges":ranges,
            "metadata_bytes_read":sum(r["bytes"] for r in ranges),"total_run_keys":len(rows),"hotel_run_keys":len(subset),"hotel_tasks":len(grid),
            "hotel_tasks_complete_8_by_8":sum(len(v)==8 and all(len(x)==8 for x in v.values()) for v in grid.values()),
            "schema_field_names":meta.schema_arrow.names,"hotel_task_model_trial_count":{k:{m:len(z) for m,z in v.items()} for k,v in grid.items()}}

if __name__=="__main__":
    action=sys.argv[1]; data={"state":state,"resolve":resolve}[action]()
    (HERE/(action+"_metadata.json")).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
    print(action,{k:v for k,v in data.items() if k in ("both_five_distinct_trial_indices","shared_customer_support_ids","total_run_keys","hotel_run_keys","hotel_tasks","hotel_tasks_complete_8_by_8","metadata_bytes_read")})
