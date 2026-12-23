"""Retrieve only three registered public environment Query tracks. Do not select grader fields."""
import hashlib,json,sys
from pathlib import Path
import duckdb
BASE=Path(__file__).resolve().parents[1];EXP=BASE.parents[2]
sys.path.insert(0,str(EXP/'scale_v16_dev/oro_study'))
import materials as native
def load():
 lock=json.loads((BASE.parent/'registration.lock.json').read_bytes())
 for name in ('roster','protocol'):
  p=BASE/(name+'.json');assert hashlib.sha256(p.read_bytes()).hexdigest()==lock[str(p.relative_to(EXP))]
 roster=json.loads((BASE/'roster.json').read_bytes());tasks=roster['reference_shards']['part2']
 assert tasks==['TF8-composed-500231','TF8-composed-501928','TF8-composed-504009']
 source=native.data_file()
 manifest=json.loads((EXP/'scale_v15_dev/oro/trace_manifest.json').read_bytes())
 file=next(r for r in manifest['files'] if r['table']=='trajectories')
 with source.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==file['sha256']
 with duckdb.connect() as db:
  for t in tasks:
   m=next(r['held_out_query'] for r in roster['tasks'] if r['task']==t)
   rows=db.execute("""SELECT list_transform(steps,s -> struct_pack(step_id:=s.step_id,source:=s.source,message:=s.message,calls:=list_transform(s.tool_calls,c -> struct_pack(id:=c.tool_call_id,name:=c.function_name,arguments:=c.arguments_json)),receipts:=list_transform(s.observation_results,o -> struct_pack(id:=o.source_call_id,body:=o.content)))) FROM read_parquet(?) WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=? AND track='environment'""",[str(source),t,m['episode'],m['agent'],m['agent_version'],m['run_id']]).fetchall()
   assert len(rows)==1
   ev,_=native.collect(rows[0][0])
   sig=hashlib.sha256(json.dumps(ev,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()).hexdigest()
   yield t,m,ev,dict(file_sha256=file['sha256'],visible_sha256=sig,role={k:m[k] for k in ('episode','agent','agent_version','run_id')})
