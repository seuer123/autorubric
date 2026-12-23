"""Two pinned Query rows only; exact target binding; no other roles or evaluation fields."""
import json,hashlib,sys
from pathlib import Path
import pyarrow.parquet as pq
H=Path(__file__).resolve().parent;V=H.parents[1]/'scale_v15_dev/oro';cache=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v15-oro')
def h(b):return hashlib.sha256(b).hexdigest()
def load():
 m=json.loads((V/'trace_manifest.json').read_bytes());a=next(x for x in m['files'] if x['table']=='trajectories');p=cache/a['path'];assert h(p.read_bytes())==a['sha256']
 ro=json.loads((V/'role_roster.json').read_bytes())
 for task in ['TF8-composed-502025','TF8-composed-506735']:
  assert task in ro['preassigned_development_tasks'] and task not in ro['reserve_ids']
  q=next(r['held_out_query'] for r in ro['tasks'] if r['task']==task)
  r,=pq.read_table(p,columns=['steps'],filters=[('task_id','=',task),('episode_result_id','=',q['episode']),('agent_id','=',q['agent'])]).to_pylist()
  yield task,q,r['steps']
if __name__=='__main__':
 for t,q,ss in load():
  if not t.endswith(sys.argv[1]):continue
  for s in ss:
   print(s['step_id'],s['source'],(s['message'] or '')[:650],[(c['function_name'],c['tool_call_id']) for c in s['tool_calls'] or []],[(o['source_call_id'],str(o['content'])[:190]) for o in s['observation_results'] or []])
