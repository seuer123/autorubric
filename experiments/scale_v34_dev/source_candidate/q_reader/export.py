"""Anonymously release the one registered Query's exact public event fields only."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from inspect_source import setup,fetch_cols,digest,dump
import json,tempfile,re
scope=HERE.parent
roster=scope/'witness.lock.json'
assert digest(roster.read_bytes())=='b6e82c8a1e884af40dbcaf5ce68312312317391385d11467239a5979d0195e37'
spec=next(v for v in json.loads(roster.read_bytes())['selected'] if v['role']=='Q1'); assert spec['row']==585
with tempfile.TemporaryDirectory(dir=HERE) as t:
 p=Path(t)/'read.parquet';c,f,cols,footer=setup(p)
 gs=c.execute("select row_group_id,row_group_num_rows from parquet_metadata(?) where path_in_schema='turns' order by row_group_id",[str(p)]).fetchall()
 st=0
 for gid,length in gs:
  if st<=spec['row']<st+length:break
  st+=length
 else:raise ValueError('missing registered row')
 spans=fetch_cols(p,c,f,['turns'],{gid})
 rows=c.execute('select turns from read_parquet(?,file_row_number=true) where file_row_number=?',[str(p),spec['row']]).fetchall();assert len(rows)==1
 events=json.loads(rows[0][0]);c.close();f.close()
 keys=('turn_index','role','content')
 out=[{k:e[k] for k in keys} for e in events]
 assert [e['turn_index'] for e in out]==list(range(len(out)))
 assert all(e['role'] in ('environment','agent') and len(e['content']) for e in out)
 assert not any(re.search(r'(?i)<think>|</think>|\b(score|reward|normalized.score|game won|game lost|you won|you lost|congratulations)\b',e['content']) for e in out)
 # The archive has a separate thinking/raw_output record. Only tolerate short public action strings here.
 for e in out:
  if e['role']=='agent':assert len(e['content'])<160 and '\n' not in e['content'].strip() and not re.search(r'(?i)^\s*(?:think|reasoning|analysis)\s*:',e['content'])
 packet={'events':out}
 dump(HERE/'query.json',packet)
 lock={'query_sha256':digest((HERE/'query.json').read_bytes()),'roster_sha256':digest(roster.read_bytes()),'prereg_sha256':digest((scope/'prereg.json').read_bytes()),'pinned_parquet_sha256_publisher':json.loads((scope/'prereg.json').read_bytes())['artifact_sha256_publisher'],'role':'Q1','published_row':585,'records':len(out),'event_columns':list(keys),'projection':'Verbatim original values for the three allowlisted fields. No official grades, hidden reasoning/raw_output, per-turn scores, other runs, reference judgments, or excerpt annotations.','fetched_ranges':spans,'export_script_sha256':digest(Path(__file__).read_bytes())}
 dump(HERE/'release.lock.json',lock)
 print('released',len(out),digest((HERE/'release.lock.json').read_bytes()),lock['query_sha256'])
