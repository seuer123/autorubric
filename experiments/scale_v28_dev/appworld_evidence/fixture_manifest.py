"""Check membership/size/CRC from the signed-by-digest distribution. No database data or task specs read."""
from pathlib import Path
import hashlib,json,sys,re
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
sys.path.insert(0,str(EXP/'scale_v27_dev/appworld_scope'))
from public_fields import central,constants,D
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
import time
def source_bundle():
    meta=json.loads((EXP/'scale_v26_dev/formal_supply/appworld_scope.json').read_bytes())
    size=meta['data_bytes'];url=meta['public_data_url'];chunk=262144
    def part(start):
        end=min(size,start+chunk)-1
        for attempt in range(3):
            try:
                req=Request(url,headers={'Range':f'bytes={start}-{end}','If-Match':'"9b077001e5e1feba23cbab10d04de597-2"'})
                with urlopen(req,timeout=30) as r:
                    assert r.status==206 and r.headers['Content-Range']==f'bytes {start}-{end}/{size}'
                    b=r.read(end-start+2);assert len(b)==end-start+1
                return b
            except OSError:
                if attempt==2:raise
                time.sleep(0.5*(1+attempt))
    with ThreadPoolExecutor(max_workers=16) as pool:
        b=b''.join(pool.map(part,range(0,size,chunk)))
    assert D(b)==meta['data_sha256']
    return url,b
def main():
    source,b=source_bundle();rows={}
    with central(b,constants()) as z:
        for member in z.infolist():
            n=member.filename
            # Only central-directory metadata. No z.open or z.read here.
            is_native=n=='data/tasks/81be677_3/specs.json' or (n.startswith('data/tasks/81be677_3/dbs/') and re.search(r'/(amazon|supervisor|admin)\.(?:jsonl|db)$',n))
            is_base='base_db' in n and re.search(r'/(amazon|admin|supervisor)\.(?:db|sqlite|jsonl)$',n)
            is_docs='/api_docs/' in n and n.endswith('/amazon.json')
            if is_native or is_base or is_docs:rows[n]={'bytes':member.file_size,'compressed_bytes':member.compress_size,'crc32':format(member.CRC,'08x')}
    o={'whole_release_sha256':D(b),'source':source,'task':'81be677_3','directory_members':dict(sorted(rows.items())),'archive_members_decompressed':0}
    raw=(json.dumps(o,indent=2)+'\n').encode();p=HERE/'fixture.json'
    if p.exists():assert p.read_bytes()==raw
    else:p.write_bytes(raw)
    print(o['directory_members'])
if __name__=='__main__':main()
