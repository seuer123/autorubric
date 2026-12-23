"""Acquire only sealed role identities from the public TaleSuite ALFWorld Parquet."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from hashlib import sha256
import datetime, json, re, struct, sys, time

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
EX=BASE.parents[1]
SOURCE=EX/'scale_v34_dev/source_candidate'
REG='80ef03bc4540936da838e842cf4ce02400b4f705d7f219139df8d52cc0e6cd04'
SIG=lambda b:sha256(b).hexdigest()
READ=lambda p:json.loads(p.read_bytes())
ENC=lambda d:(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()

def write(p,d):
    b=ENC(d);p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists(): assert p.read_bytes()==b,p
    else:
        tmp=p.with_suffix('.tmp');tmp.write_bytes(b);tmp.replace(p)
    return SIG(b)

def manifest():
    p=BASE/'registration.lock.json';assert SIG(p.read_bytes())==REG
    for f,h in READ(p)['files_relative_experiments'].items():assert SIG((EX/f).read_bytes())==h
    old=READ(SOURCE/'delivery.lock.json');assert SIG((SOURCE/'metadata.json').read_bytes())==old['metadata.json']
    rs=READ(BASE/'roster.json');metadata=READ(SOURCE/'metadata.json');cfg=READ(SOURCE/'prereg.json')
    index={r['transcript_id']:(i,r) for i,r in enumerate(metadata['rows'])};assert len(index)==len(metadata['rows'])
    records={}
    for row in rs['tasks']:
        task=row['task'];shard=next(k for k,v in rs['reference_shards'].items() if task in v)
        for slot,rec in [('Q1',row['query'])]+[(f'S{i:02}',v) for i,v in enumerate(row['support_pool'],1)]:
            pos,meta=index[rec['transcript_id']];assert pos not in records and all(rec[k]==v for k,v in meta.items());assert rec['agent_type']=='zero-shot'
            records[pos]={'task':task,'slot':slot,'shard':shard if slot=='Q1' else None,**rec}
    assert len(records)==54 and len(rs['tasks'])==6
    return records,metadata,cfg

# Operative environment replies remain verbatim. Suppress any explicit leaderboard/win banner line.
BANNER=re.compile(r'(?i)(?:^\s*(?:score|reward|normalized.score|points)\s*[:=]|\b(?:congratulations|game won|game lost|you won|you lost|you win|you lose)\b)')
ACTION=re.compile(r'(?i)(?:look|inventory|examine|go to|take|pick up|put|place|move|drop|open|close|use|toggle|clean|heat|cool|slice)(?: [a-z0-9 ,/-]+)?[.!]?')

def project(rec,turns):
    assert [e['turn_index'] for e in turns]==list(range(len(turns)))
    events=[];omitted=[];banners=[]
    assert turns[0]['role']=='environment' and 'Your task is to:' in turns[0]['content']
    for e in turns:
        i=e['turn_index'];kind=e['role'];s=e['content'];eid=f't{i:03}'
        assert isinstance(s,str) and kind in ('agent','environment')
        if kind=='environment':
            if BANNER.search(s) or any(BANNER.search(line) for line in s.splitlines()):
                s=''.join(line for line in s.splitlines(keepends=True) if not BANNER.search(line));banners.append(eid)
            events.append([eid,'tool',s])
        else:
            lines=[x.strip().lstrip('>').strip() for x in s.splitlines() if x.strip()];last=lines[-1] if lines else ''
            if not ACTION.fullmatch(last):last='[unrecognized public action omitted]';omitted.append(eid)
            events.append([eid,'assistant',last])
    opening=events[0][2];before,goal=opening.rsplit('Your task is to:',1);goal=goal.strip();assert before and goal and turns[0]['content']==opening
    return {'goal':goal,'view':{'id':'current' if rec['slot']=='Q1' else rec['transcript_id'],'events':events},
      'source_binding':{'file_row_number':rec['row'],'public_fields_before_action_filter_sha256':SIG(ENC(turns)),
      'opening_utf8_sha256':SIG(opening.encode()),'initial_description_utf8_sha256':SIG(before.encode()),'goal_utf8_sha256':SIG(goal.encode()),
      'execution_content_sha256':SIG(ENC([[r,s] for _,r,s in events[1:]])), 'invalid_action_ids':omitted,'filtered_banner_ids':banners}}

def acquire():
    import duckdb
    records,metadata,cfg=manifest();n=cfg['artifact_bytes'];url=f"https://huggingface.co/datasets/{cfg['source']}/resolve/{cfg['revision']}/{cfg['artifact']}";ledger=[];t0=time.monotonic();begin=datetime.datetime.now(datetime.timezone.utc).isoformat()
    def get(a,b):
        for j in range(1,4):
            received=bytearray();attempt={'start':a,'end':b,'attempt':j}
            try:
                req=Request(url+f'?v34range={a}-{b}',headers={'Range':f'bytes={a}-{b}','Accept-Encoding':'identity','User-Agent':'TaleSuite-structure-audit'})
                with urlopen(req,timeout=40) as reply:
                    assert reply.status==206 and reply.headers['Content-Range']==f'bytes {a}-{b}/{n}'
                    while len(received)<=b-a:
                        part=reply.read(min(262144,b-a+1-len(received)));assert part;received.extend(part)
                assert len(received)==b-a+1;attempt.update(status='complete',sha256=SIG(received));return a,received
            except Exception as e:
                attempt.update(status='failed',error_class=type(e).__name__)
                if j==3:raise
            finally:
                attempt['payload_bytes']=len(received);ledger.append(attempt)
    try:
        with TemporaryDirectory(dir=HERE) as temp:
            p=Path(temp)/'sparse.parquet';footer=metadata['footer'];off,content=get(footer['offset'],n-1);assert SIG(content)==footer['sha256']
            with p.open('w+b') as f:
                f.truncate(n);f.write(b'PAR1');f.seek(off);f.write(content);f.flush();con=duckdb.connect();con.execute('set threads=1')
                groups=con.execute("select row_group_id,row_group_num_rows,coalesce(dictionary_page_offset,data_page_offset),total_compressed_size from parquet_metadata(?) where path_in_schema='turns' order by 1",[str(p)]).fetchall()
                start=0;ranges=[];group_ids=[]
                for gid,count,offset,size in groups:
                    if any(start<=i<start+count for i in records):ranges.append((offset,offset+size-1));group_ids.append(gid)
                    start+=count
                with ThreadPoolExecutor(max_workers=4) as ex:
                    for a,block in ex.map(lambda v:get(*v),ranges):f.seek(a);f.write(block)
                f.flush();ids=sorted(records);assert len(ids)==54
                # JSON cell is one physical string. Do not materialize any property besides public index/role/content.
                inner='select file_row_number,turns from read_parquet(?,file_row_number=true) where file_row_number in ('+','.join('?' for _ in ids)+')'
                result=con.execute('select file_row_number,json_transform(turns, ? ) from ('+inner+') order by 1',[json.dumps([{'turn_index':'INTEGER','role':'VARCHAR','content':'VARCHAR'}]),str(p),*ids]).fetchall();con.close()
                assert [i for i,_ in result]==ids
                for ix,turns in result:
                    r={**records[ix],'row':ix};data=project(r,turns)
                    d=(BASE/f"query_{r['shard']}" if r['slot']=='Q1' else HERE/'support_roles'/r['task']);name=r['task'] if r['slot']=='Q1' else r['slot']
                    write(d/(name+'.json'),{'task':r['task'],('query' if r['slot']=='Q1' else 'support'):r['transcript_id'],**data})
    finally:
        receipt={'source_url':url,'revision':cfg['revision'],'publisher_full_sha256':cfg['artifact_sha256_publisher'],'object_bytes':n,'rows':sorted(records),
          'attempts':sorted(ledger,key=lambda x:(x['start'],x['attempt'])),'received_payload_bytes':sum(v['payload_bytes'] for v in ledger),'http_overhead':'excludes TLS/header bytes',
          'utc_first_request':begin,'elapsed_seconds':round(time.monotonic()-t0,3),'engine':duckdb.__version__,'group_offsets_lengths':groups if 'groups' in locals() else [],
          'fetched_groups':group_ids if 'group_ids' in locals() else [],'projected_properties':['turn_index','role','content'],'network_scope':'Compressed row-group chunks of turns have physical neighbours; row predicate filters the only 54 strings passed to JSON projection. No other Parquet data column requested.'}
        (HERE/'transport.json').write_bytes(ENC(receipt))
    print('Projected exactly',len(result),'registered rows; payload',receipt['received_payload_bytes'],flush=True)
if __name__=='__main__':acquire()
