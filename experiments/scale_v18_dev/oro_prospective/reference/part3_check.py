"""Read just the four signed role coordinates; no evaluator or alternate-role columns."""
from pathlib import Path
import sys,json,hashlib
from collections import defaultdict
HERE=Path(__file__).resolve().parent;BASE=HERE.parent
sys.path.insert(0,str(BASE.parents[1]/'scale_v16_dev/oro_study'))
import materials as m
import duckdb
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def traces():
    register=BASE/'registration.lock.json';lock=json.loads(register.read_bytes())['files']
    assert all(h(BASE/k)==v for k,v in lock.items())
    roster=json.loads((BASE/'roster.json').read_bytes());ids=roster['reference_shards']['part3']
    assert ids==['TF8-composed-506128','TF8-composed-505784','TF8-composed-502353','TF8-composed-503287']
    refs={r['task']:r['held_out_query'] for r in roster['tasks'] if r['task'] in ids}
    with duckdb.connect() as db:
        path=str(m.data_file())
        for task in ids:
            q=refs[task]
            found=db.execute("""SELECT list_transform(steps,s->struct_pack(step_id:=s.step_id,
                    source:=s.source,message:=CASE WHEN s.source='user' THEN s.message ELSE NULL END,
                    calls:=list_transform(s.tool_calls,c->struct_pack(id:=c.tool_call_id,name:=c.function_name,arguments:=c.arguments_json)),
                    receipts:=list_transform(s.observation_results,o->struct_pack(id:=o.source_call_id,body:=o.content))))
                    FROM read_parquet(?) WHERE track='environment' AND task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=?""",
                    [path,task,q['episode'],q['agent'],q['agent_version'],q['run_id']]).fetchall();assert len(found)==1
            ev,_=m.collect(found[0][0]);yield task,q,ev

def display():
    for task,q,ev in traces():
        print('\n',task,q['episode'])
        chosen=set(); msgs={b['for']:a for a,_,b in ev if isinstance(b,dict) and b['tool']=='message' and 'for' in b and isinstance(b.get('result'),dict)}
        for a,role,b in ev:
            if isinstance(b,dict) and b.get('tool')=='place_test_order' and 'result' in b:
                target=b['result'].get('order',{}).get('target',{});chosen.add(target.get('product_id'))
        for a,role,b in ev:
            if role=='user': print(a,'user',b)
            if not isinstance(b,dict):continue
            tool=b['tool']
            if 'arguments' in b and tool=='message' and a in msgs:print(a,msgs[a],'outward',b['arguments']['content'])
            elif 'result' in b and tool in m.ACTION|{'message'}:print(a,tool,str(b['result'])[:1100])
            elif 'result' in b and tool in m.CATALOG:
                rr=b['result'];selected=[r for r in rr.get(m.CATALOG[tool],[]) if r.get('product_id') in chosen]; 
                if selected:print(a,tool,'item',str(selected)[:1000])
if __name__=='__main__':display()
