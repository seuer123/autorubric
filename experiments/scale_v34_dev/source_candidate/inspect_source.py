"""Read a pinned Parquet footer and only independently named catalogue column ranges."""
from pathlib import Path
import concurrent.futures
import hashlib,json,struct,tempfile,urllib.request
import duckdb

HERE=Path(__file__).resolve().parent
CFG=json.loads((HERE/'prereg.json').read_bytes())
URL='https://huggingface.co/datasets/'+CFG['source']+'/resolve/'+CFG['revision']+'/'+CFG['artifact']
N=CFG['artifact_bytes']
def digest(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):
    b=(json.dumps(d,sort_keys=True,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def region(a,b):
    assert 0<=a<=b<N
    for i in range(3):
        try:
            req=urllib.request.Request(URL+'?v34range='+str(a)+'-'+str(b),headers={'Range':f'bytes={a}-{b}','Accept-Encoding':'identity','User-Agent':'TaleSuite-structure-audit'})
            with urllib.request.urlopen(req,timeout=25) as f:
                assert f.status==206 and f.headers['Content-Range']==f'bytes {a}-{b}/{N}'
                v=f.read(b-a+2);assert len(v)==b-a+1
            return a,v
        except (OSError,AssertionError):
            if i==2: raise
def setup(p):
    p.touch()
    f=p.open('r+b');f.truncate(N)
    start,tail=region(N-8,N-1);size=struct.unpack('<I',tail[:4])[0];assert tail[4:]==b'PAR1' and size<4*1024*1024
    offset,data=region(N-8-size,N-1)
    f.write(b'PAR1');f.seek(offset);f.write(data);f.flush()
    con=duckdb.connect()
    cols=con.execute('select distinct path_in_schema from parquet_metadata(?) order by 1',[str(p)]).fetchall()
    return con,f,[a[0] for a in cols],dict(offset=offset,bytes=len(data),sha256=digest(data))
def fetch_cols(p,c,f,names,groups=None):
    rows=c.execute('select row_group_id,path_in_schema,coalesce(dictionary_page_offset,data_page_offset),total_compressed_size from parquet_metadata(?)',[str(p)]).fetchall()
    chunks=[(offset,offset+size-1) for group,col,offset,size in rows if col in names and (groups is None or group in groups)]
    chunks.sort()
    intervals=[]
    for a,b in chunks:
        if intervals and intervals[-1][1]+1==a:intervals[-1]=(intervals[-1][0],b)
        else:intervals.append((a,b))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:pieces=list(ex.map(lambda ab:region(*ab),intervals))
    out=[]
    for a,s in pieces:
        f.seek(a);f.write(s);out.append(dict(offset=a,bytes=len(s),sha256=digest(s)))
    f.flush()
    return out
if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=HERE) as t:
        p=Path(t)/'tmp.parquet'; c,f,cols,foot=setup(p)
        safe=[x for x in cols if x in CFG['metadata']+['game_id','game_seed','env_seed','scenario_id','variation','seed_id','instance_id']]
        spans=fetch_cols(p,c,f,safe)
        result=c.execute('select '+','.join('"'+k+'"' for k in safe)+' from read_parquet(?)',[str(p)]).fetchall()
        rows=[dict(zip(safe,row)) for row in result]
        dump(HERE/'metadata.json',dict(footer=foot,columns=cols,selected=safe,byte_ranges=spans,rows=rows))
        print(cols, len(rows), 'models', sorted({r['model'] for r in rows}), 'games',sorted({r['game'] for r in rows})[:10], 'sample identities', rows[:2]);f.close();c.close()
