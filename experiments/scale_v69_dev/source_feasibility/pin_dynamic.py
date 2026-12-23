"""Pin candidate archive role objects from public file metadata only."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen
import json
import re


HERE=Path(__file__).resolve().parent
NAME='TokenWasteGroup/DynamicMCPBench'
REVISION='7aa8ee663ae4d7a7561cbc97a7fea95bc522dfbc'
API=f'https://huggingface.co/api/datasets/{NAME}'
DIRECTORY='leaderboard_api/candidate_traces'
ROLES={'S1':('claude-haiku-4.5','Anthropic'), 'S2':('deepseek-v4-pro','DeepSeek'),
       'S3':('kimi-k2.6','Moonshot'), 'Q1':('qwen3.7-max','Alibaba')}
OUTPUT=HERE/'dynamic_archive_pin.json'


def digest(data):
    return sha256(data).hexdigest()


def get_json(url):
    with urlopen(Request(url,headers={'Accept':'application/json'}),timeout=25) as response:
        raw=response.read(2_000_001)
    assert len(raw)<=2_000_000
    return json.loads(raw),digest(raw)


def construct():
    metadata,_=get_json(API+'/revision/'+REVISION)
    assert metadata['sha']==REVISION and metadata.get('gated') is False and metadata.get('private') is False
    source=API+'/tree/'+REVISION+'/'+DIRECTORY+'?expand=false'
    listing,source_sha=get_json(source)
    root,root_sha=get_json(API+'/tree/'+REVISION+'?expand=false')
    paths={r['path']:r for r in listing if r['type']=='file'}
    assert len(paths)==8
    seed={r['path']:r for r in root if r['path'] in ('specs.jsonl','traces.jsonl')}
    assert set(seed)=={'specs.jsonl','traces.jsonl'}
    selected={}
    def record(r):
        return {'path':r['path'],'bytes':r['size'],'git_oid':r['oid'],'lfs_sha256':(r.get('lfs') or {}).get('oid')}
    for role,(model,provider) in ROLES.items():
        row=paths[f'{DIRECTORY}/{model}.jsonl']; selected[role]={'model':model,'developer':provider,**record(row)}
    return {'revision':REVISION,'repository':NAME,'candidate_metadata_read':source,'candidate_metadata_sha256':source_sha,
            'root_metadata_sha256':root_sha,'rows':selected,'source_companions':{p:record(r) for p,r in seed.items()},
            'scope':'Archive-level pin only. Candidate task intersections, service scopes, independent reference outcomes, and suitability remain unverified. No candidate or reference data rows accessed.',
            'candidate_rows_read':0,'reference_rows_read':0}


def validate(artifact):
    assert artifact['revision']==REVISION and artifact['repository']==NAME and artifact['candidate_rows_read']==artifact['reference_rows_read']==0
    assert artifact['candidate_metadata_read']==API+'/tree/'+REVISION+'/'+DIRECTORY+'?expand=false'
    assert set(artifact['rows'])==ROLES.keys() and len({r['git_oid'] for r in artifact['rows'].values()})==4
    for role,r in artifact['rows'].items():
        assert (r['model'],r['developer'])==ROLES[role] and r['path']==f'{DIRECTORY}/{r["model"]}.jsonl'
    for row in [*artifact['rows'].values(),*artifact['source_companions'].values()]:
        assert row['bytes']>0 and re.fullmatch(r'[0-9a-f]{40}',row['git_oid'])
        if row['lfs_sha256'] is not None:
            assert re.fullmatch(r'[0-9a-f]{64}',row['lfs_sha256'])


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__); cli.add_argument('--refresh-metadata',action='store_true'); args=cli.parse_args()
    if args.refresh_metadata:
        data=construct(); validate(data); encoded=json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n'
        if OUTPUT.exists(): assert OUTPUT.read_text()==encoded
        else:
            with OUTPUT.open('x',encoding='utf8') as stream: stream.write(encoded)
    else:
        data=json.loads(OUTPUT.read_bytes()); validate(data)
    print({'revision':REVISION,'role_archive_count':len(data['rows']),
           'candidate_archive_bytes':sum(r['bytes'] for r in data['rows'].values()),'candidate_rows_read':0})
