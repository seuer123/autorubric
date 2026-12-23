"""Publisher's documented AppWorld bundle_file_list operation, limited to file metadata and version text."""
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.request import Request, urlopen
import zipfile

HERE=Path(__file__).resolve().parent
CORE='42b5bcf3cd334fee33f0c37c02070a9f5807add5'
LB='e903f4aa1c0d34856219a042cb7990b556410373'
RAW='https://raw.githubusercontent.com/StonyBrookNLP/appworld/'+CORE+'/'
M=('deepseekcoder','gpt4o','gpt4turbo','llama3')
D=lambda b:hashlib.sha256(b).hexdigest()
def get(url,limit):
    with urlopen(Request(url,headers={'User-Agent':'public-catalog-verification'}),timeout=45) as response:
        data=response.read(limit+1)
    assert len(data)<=limit
    return data

def central(data,constants):
    # Identical public distribution operation as scripts/show_bundle.py. No member extraction.
    vals={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(constants).body if isinstance(n,ast.Assign)
          and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('PASSWORD','SALT')}
    key=hashlib.pbkdf2_hmac('sha256',vals['PASSWORD'].encode(),vals['SALT'],100000)
    decoded=subprocess.run(['openssl','enc','-d','-aes-256-cfb','-K',key.hex(),'-iv',data[:16].hex()],input=data[16:],stdout=subprocess.PIPE,check=True)
    return zipfile.ZipFile(io.BytesIO(decoded.stdout))

def inspect(model,constants):
    name='full_code_refl_'+model+'_test_challenge'
    path='experiments/outputs/'+name+'/leaderboard.bundle'
    raw='https://raw.githubusercontent.com/StonyBrookNLP/appworld-leaderboard/'+LB+'/'+path
    media=raw.replace('raw.githubusercontent.com/','media.githubusercontent.com/media/')
    ptr=get(raw,250);digest,size=re.search(rb'oid sha256:([a-f0-9]{64})\nsize (\d+)',ptr).groups()
    blob=get(media,5500000)
    assert len(blob)==int(size) and D(blob)==digest.decode()
    tasks={}; versions={'code':set(),'data':set()}; version_ids={'code':set(),'data':set()}
    with central(blob,constants) as z:
        for item in z.infolist():
            m=re.search(r'(?:^|/)([0-9a-f]{7}_[1-9][0-9]*)/(logs/(?:api_calls\.jsonl|environment_io\.md)|version/(?:data|code)\.txt)$',item.filename)
            if not m:continue
            task,field=m.groups();record=tasks.setdefault(task,{})
            if field.startswith('logs/'):
                record[field.split('/')[1]]=bool(item.file_size)
            else:
                assert item.file_size<=64
                scheme=field.split('/')[1].split('.')[0]
                v=z.read(item).decode().strip();assert re.fullmatch(r'\d+(?:\.\d+){1,3}(?:[a-zA-Z0-9.\-]*)?',v),v
                versions[scheme].add(v); version_ids[scheme].add(task)
    assert version_ids['code']==version_ids['data']==set(tasks)
    return dict(model=model,experiment=name,immutable_pointer_url=raw,immutable_bundle_url=media,bundle_sha256=D(blob),bytes=len(blob),
                version_values={k:sorted(v) for k,v in versions.items()},tasks=dict(sorted(tasks.items())))
def main():
    core_files=['scripts/show_bundle.py','src/appworld/common/crypto.py','src/appworld/common/constants.py','src/appworld/leaderboard.py','src/appworld/task.py','src/appworld/ground_truth.py']
    core={f:get(RAW+f,150000) for f in core_files}
    with ThreadPoolExecutor(max_workers=4) as ex:
        packs=list(ex.map(lambda x:inspect(x,core['src/appworld/common/constants.py']),M))
    ids=set.intersection(*(set(p['tasks']) for p in packs))
    structural=sorted(t for t in ids if all(all(p['tasks'][t].get(s) is True for s in ('api_calls.jsonl','environment_io.md')) for p in packs))
    result=dict(core_commit=CORE,leaderboard_commit=LB,source_code_sha256={k:D(v) for k,v in core.items()},archives=packs,
                common_ids=len(ids),four_nonempty_native_file_pairs=structural,
                scenario_prefix_count=len({t.partition('_')[0] for t in structural}),admissions=0,
                scope='Only path existence, nonempty flags and code/data version metadata. Never open task prompts, API logs, messages, agent code, state, labels or evaluation results. No count yet for ordinary shopping-only or applicable endpoint denominators.')
    dest=HERE/'appworld_metadata.json'
    raw=(json.dumps(result,indent=2)+'\n').encode()
    if dest.exists(): assert dest.read_bytes()==raw
    else:dest.write_bytes(raw)
    print('Models',[(p['model'],len(p['tasks']),p['version_values']) for p in packs],'common',len(ids),'nonempty',len(structural),'groups',result['scenario_prefix_count'])
if __name__=='__main__':main()
