"""Allowlist reader for 12 pre-registered task-variant metadata sidecars. No specs or evaluator members."""
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,re,sys
from pathlib import Path
from urllib.request import Request,urlopen
HERE=Path(__file__).resolve().parent
PRIOR=HERE.parents[1]/'scale_v26_dev/formal_supply'
sys.path.insert(0,str(PRIOR))
from archive_audit import D, get, central,RAW

def plan():
    p=HERE/'protocol.lock.json';assert D(p.read_bytes())=='c55f0c5076adfa6ac501882c33c2161a8169277c644b192d7b6c636a123f06f1'
    return json.loads(p.read_bytes())
def seal(name,data):
    f=HERE/name;raw=(json.dumps(data,indent=2,ensure_ascii=False)+'\n').encode()
    if f.exists():assert f.read_bytes()==raw
    else:f.write_bytes(raw)
def constants():
    p=json.loads((PRIOR/'appworld_metadata.json').read_bytes())
    x=get(RAW+'src/appworld/common/constants.py',30000)
    assert D(x)==p['source_code_sha256']['src/appworld/common/constants.py'];return x
def source_bundle():
    bound=json.loads((PRIOR/'appworld_scope.json').read_bytes())
    src=bound['public_data_url'];size=bound['data_bytes'];chunk=1<<20
    def part(start):
        end=min(start+chunk,size)-1
        req=Request(src,headers={'Range':f'bytes={start}-{end}','If-Match':'"9b077001e5e1feba23cbab10d04de597-2"'})
        with urlopen(req,timeout=60) as r:
            assert r.status==206 and r.headers['Content-Range']==f'bytes {start}-{end}/{size}'
            b=r.read(end-start+2);assert len(b)==end-start+1;return b
    with ThreadPoolExecutor(max_workers=12) as pool:blob=b''.join(pool.map(part,range(0,size,chunk)))
    assert D(blob)==bound['data_sha256']
    return src,blob

def run():
    design=plan();src,blob=source_bundle()
    picks=set(design['representative_variant'].values());out={}
    apps=set(design['declarative_scope']['allowlisted_fields'])
    with central(blob,constants()) as z:
        for i in z.infolist():
            m=re.search(r'(?:^|/)tasks/([0-9a-f]{7}_[1-9]+)/ground_truth/(metadata|required_apps)\.json$',i.filename)
            if not m or m[1] not in picks:continue
            r=out.setdefault(m[1],{})
            assert i.file_size<=8192
            b=z.read(i)
            if m[2]=='required_apps':
                names=json.loads(b);assert isinstance(names,list) and all(re.fullmatch('[a-z_]+',x) for x in names)
                r['required_apps']=sorted(names)
            else:
                x=json.loads(b)
                assert isinstance(x,dict)
                # This is the publisher's metadata-only sidecar; never read specs, expected fields or reviewer reports.
                included={k:v for k,v in x.items() if k in apps and (isinstance(v,(int,float)) or (isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,32}',v)))}
                assert all(re.fullmatch(r'[A-Za-z0-9_]{1,60}',k) for k in x)
                r.update(metadata_member_sha256=D(b),key_names_only=sorted(x),allowed_scalar_values=included,declared_mode=x.get('mode'))
    assert set(out)==picks
    seal('public_fields.json',dict(source_url=src,data_sha256=D(blob),projection=out,read_member_paths_only=['ground_truth/metadata.json','ground_truth/required_apps.json if present'],source_package_ordinary_only_count=None))
    print('12 sidecars, key sets',sorted({tuple(v['key_names_only']) for v in out.values()}),'required_apps presence',sum('required_apps' in v for v in out.values()))
if __name__=='__main__':run()
