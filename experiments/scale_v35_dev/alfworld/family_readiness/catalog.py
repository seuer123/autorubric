"""Read fixed public source and ZIP directory metadata only; never request member contents."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import Request,urlopen
import io,json,struct,zipfile,sys
HERE=Path(__file__).resolve().parent
NEW='61992dd7bc4f62d0a03e0f336821954602f1ed7b';OLD='bd346e25ded9a8f87a968373d4b38981a55c437c';CHANGE='4fdd04e0c8eb399cddd09bda535c56dda401e77e';HF='e5577345e55dcbe2ab15e406490fc2b8f7fca1bc'
ASSET='https://github.com/alfworld/alfworld/releases/download/0.4.2/json_2.1.3_tw-pddl.zip';SIZE=36507267
SIG=lambda b:sha256(b).hexdigest()

def fetch(url,headers=None,limit=500000):
    with urlopen(Request(url,headers=(headers or {})),timeout=20) as f:
        b=f.read(limit+1);assert len(b)<=limit;return b

def range_(a,b):
    req=Request(ASSET+f'?alfworld_v35={a}-{b}',headers={'Range':f'bytes={a}-{b}','Accept-Encoding':'identity'})
    with urlopen(req,timeout=25) as f:
        assert f.status==206 and f.headers['Content-Range']==f'bytes {a}-{b}/{SIZE}';data=f.read(b-a+2);assert len(data)==b-a+1;return data

def frozen(p,d):
    b=(json.dumps(d,sort_keys=True,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)

def audit():
    paths=['tales/alfworld/alfworld_env.py','tales/alfworld/alfworld_data.py','tales/alfworld/__init__.py','requirements.txt'];sources={}
    for label,revision in [('reviewed',NEW),('pre_split',OLD)]:
        for path in paths:sources[label+'/'+path]=f'https://raw.githubusercontent.com/microsoft/tale-suite/{revision}/{path}'
    sources['alfworld_release']='https://api.github.com/repos/alfworld/alfworld/releases/tags/0.4.2';sources['split_change']=f'https://api.github.com/repos/microsoft/tale-suite/commits/{CHANGE}'
    sources['public_data_card']=f'https://huggingface.co/datasets/talesuite/tale_suite_trajectories/raw/{HF}/README.md';sources['artifact_metadata']=f'https://huggingface.co/api/datasets/talesuite/tale_suite_trajectories/tree/{HF}/data/alfworld?expand=true'
    with ThreadPoolExecutor(max_workers=6) as ex:body=dict(zip(sources,ex.map(fetch,sources.values())))
    excerpts={}
    for k,v in body.items():
        if k in ('split_change','artifact_metadata','alfworld_release'):continue
        pieces=v.decode().splitlines();relevant=('test_gamefiles =','train_gamefiles =','all_gamefiles','gamefiles = sorted(','self.gamefile = self.gamefiles[seed %','textworld.start(','ALFWORLD_DATA_URL =','game_files = sorted(','data_exists and not force','valid_unseen','valid_seen','textworld[pddl]','alfworld>')
        excerpts[k]={'url':sources[k],'sha256':SIG(v),'relevant_lines':[i for i,s in enumerate(pieces,1) if any(t in s for t in relevant)]}
    prior=body['pre_split/tales/alfworld/alfworld_env.py'].decode();current=body['reviewed/tales/alfworld/__init__.py'].decode();assert 'self.gamefiles = sorted' in prior and 'seed % len(self.gamefiles)' in prior;assert 'test_gamefiles = [gamefiles[0]]' in current and '"all_gamefiles": test_gamefiles' in current
    ch=json.loads(body['split_change']);assert ch['parents'][0]['sha']==OLD;asset=next(a for a in json.loads(body['alfworld_release'])['assets'] if a['name']=='json_2.1.3_tw-pddl.zip');assert asset['size']==SIZE;tree=json.loads(body['artifact_metadata'])[0]
    eocd=range_(SIZE-22,SIZE-1);sig,_,_,entries,total,length,start,comment=struct.unpack('<4s4H2IH',eocd);assert sig==b'PK\x05\x06' and length<2_000_000 and start+length==SIZE-22 and entries==total and comment==0
    directory=range_(start,start+length-1);assert directory.startswith(b'PK\x01\x02');assert len(directory)==length
    # Rebase EOCD directory offset to zero so the standard library accepts this *directory-only* byte stream.
    suffix=eocd[:16]+struct.pack('<I',0)+eocd[20:];members=defaultdict(list)
    with zipfile.ZipFile(io.BytesIO(directory+suffix)) as z:
        assert len(z.infolist())==total
        for member in z.infolist():
            parts=member.filename.split('/');
            if len(parts)!=5 or parts[0]!='json_2.1.1' or parts[1] not in ('valid_seen','valid_unseen') or not parts[-1].endswith('.tw-pddl'):continue
            cls=parts[2].split('-')[0]; members[(parts[1],cls)].append(member)
    assert len(members)==12,len(members);rows=[]
    for (split,cls),contents in sorted(members.items()):
        files=sorted(contents,key=lambda x:x.filename);first=files[0];indices=[s%len(files) for s in range(202411060,202411066)]
        rows.append({'split':split,'class':cls,'files':len(files),'reviewed_version_choice_count_across_seeds':1,'lexical_first_path_sha256':SIG(first.filename.encode()),'first_member_uncompressed_crc32':f'{first.CRC:08x}','first_member_uncompressed_bytes':first.file_size,'pre_split_rule_distinct_paths_for_example_consecutive_6':len(set(indices))})
    d={'code':excerpts,'source_history':{'change':CHANGE,'parent':OLD,'comparison_revision':NEW,'change_author_date':ch['commit']['author']['date'],'change_url':sources['split_change'],'parquet_upload':tree['lastCommit'],'parquet_metadata_url':sources['artifact_metadata']},'public_fixture_catalog':{'release':sources['alfworld_release'],'name':asset['name'],'asset_id':asset['id'],'publisher_asset_bytes':asset['size'],'publisher_digest':asset.get('digest'),'url':ASSET,'retrieved_ranges':[{'start':start,'bytes':length,'sha256':SIG(directory)},{'start':SIZE-22,'bytes':22,'sha256':SIG(eocd)}],'archive_entries':total,'filtered_class_split_groups':rows,'member_payload_bytes_read':0,'member_crc_is_noncryptographic':True},'observations':{'historical_row_version_binding':'No runtime commit, dependency versions, gamefile identity or fixture digest in the 18-column Parquet schema. Upload date cannot determine execution date.','scope':'No run or protected trajectory read. Path hash identifies the lexical release filename only; CRC and size come from directory headers and do not establish a run-to-member link.'}}
    frozen(HERE/'sources.json',d);print('metadata-only groups',len(rows),'directory bytes',length+22,'payload bytes',0);print('groups and capacities',[(r['class'],r['split'],r['files']) for r in rows])
if __name__=='__main__':audit()
