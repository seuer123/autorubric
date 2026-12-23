"""Read only split ID lists and app-name declarations; task prompts, databases and evaluator files remain closed."""
from collections import Counter,defaultdict
from archive_audit import central, get, RAW,HERE,D
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request

def main():
    source='https://s3.us-west-2.amazonaws.com/appworld.dev/data-0.1.0.bundle'
    size=34280074
    chunk=1<<20
    def part(start):
        end=min(start+chunk,size)-1
        request=Request(source,headers={'Range':f'bytes={start}-{end}','If-Match':'"9b077001e5e1feba23cbab10d04de597-2"'})
        with urlopen(request,timeout=55) as response:
            assert response.status==206 and response.headers['Content-Range']==f'bytes {start}-{end}/{size}'
            data=response.read(end-start+2)
        assert len(data)==end-start+1
        return data
    with ThreadPoolExecutor(max_workers=12) as pool:
        blob=b''.join(pool.map(part,range(0,size,chunk)))
    assert len(blob)==34280074
    baseline=json.loads((HERE/'appworld_metadata.json').read_bytes())
    ids=set(baseline['four_nonempty_native_file_pairs'])
    constants=get(RAW+'src/appworld/common/constants.py',30000)
    assert D(constants)==baseline['source_code_sha256']['src/appworld/common/constants.py']
    declarations={}; splits={}; count=Counter(); family_apps=defaultdict(set)
    with central(blob,constants) as pack:
        for entry in pack.infolist():
            path=entry.filename
            m=re.fullmatch(r'(?:.*/)?datasets/(test_challenge|train|dev|test_normal)\.txt',path)
            if m:
                assert entry.file_size<20000
                values=pack.read(entry).decode().splitlines()
                assert all(re.fullmatch(r'[0-9a-f]{7}_\d+',x) for x in values)
                splits[m[1]]=values
            m=re.fullmatch(r'(?:.*/)?tasks/([0-9a-f]{7}_\d+)/ground_truth/required_apps\.json',path)
            if m:
                # Source declares an app-level required_apps list in full/partial mode.
                # Read only metadata for the four-archive common held-out IDs.
                count['all_required_apps_members']+=1
                if m[1] not in ids:continue
                assert entry.file_size<250
                names=json.loads(pack.read(entry));assert isinstance(names,list) and all(re.fullmatch(r'[a-z_]+',n) for n in names)
                declarations[m[1]]=sorted(names)
    assert set(splits['test_challenge'])==ids and set(splits)=={'train','dev','test_normal','test_challenge'}
    families={k:{t.split('_')[0] for t in ts} for k,ts in splits.items()}
    overlaps={s:len(families['test_challenge']&f) for s,f in families.items() if s!='test_challenge'}
    app_only=sorted(t for t,a in declarations.items() if set(a)-{'admin','api_docs','supervisor'}=={'amazon'})
    out=dict(public_data_url=source,public_data_version='0.1.0',data_bytes=len(blob),data_sha256=D(blob),
             role_join_ids=len(ids),official_splits={s:dict(ids=len(ts),generators=len(families[s])) for s,ts in splits.items()},
             exact_test_challenge_generator_overlap=overlaps,all_required_apps_member_count=count['all_required_apps_members'],
             test_challenge_with_app_declarations=len(declarations),test_challenge_missing_app_declarations=len(ids)-len(declarations),
             strict_amazon_only_observed_ids=app_only,strict_amazon_only_observed_generators=len({t.split('_')[0] for t in app_only}),
             app_histogram={k:v for k,v in Counter('/'.join(a) for a in declarations.values()).items() if k=='amazon'},
             data_access=['archive central directory','four official split lists of IDs only','required_apps.json only if present on common IDs'])
    path=HERE/'appworld_scope.json';raw=(json.dumps(out,indent=2)+'\n').encode()
    if path.exists():assert path.read_bytes()==raw
    else:path.write_bytes(raw)
    print({k:v for k,v in out.items() if k not in ('strict_amazon_only_observed_ids','data_access')})
if __name__=='__main__':main()
