"""Offline reset of one previously developed task and exact replay of six non-mutating tool receipts."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'pinned'))
sys.path.insert(0,str(HERE.parents[1]/'scale_v19_dev/travel_prospective'))
import query_source as qs
from pinned_source import SRC,DOM,TASK,digest,main as verify_source
from state_bench.domain import get_domain_config
from state_bench.env_loader import load_task_environment
from state_bench.protocol import load_default_protocol
from state_bench.schemas import TaskDefinition


def canonical(value):
    return digest(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())


def metadata(record):
    with ZipFile(qs.verified_archive(record['submission'])) as z:
        raw=z.read(record['member'])
    assert digest(raw)==record['raw_sha256']
    doc=qs.audit.Document(raw); fields=doc.fields()
    want=['task_id','user_id','evaluation_protocol_id','simulator_model','simulator_prompt_hash',
          'agent_name','agent_model','scoring_protocol_id','judge_model','judge_prompt_hashes']
    result={k:qs.audit.decode(doc,fields[k]) for k in want}
    result['has_explicit_bindings']={k:k in fields for k in ['git_commit','task_sha256','fixture_sha256','tool_schema_sha256','assembled_simulator_prompt_sha256','prestate_sha256','sampling_seed']}
    return result


def main():
    locked=[True]
    def restrict(event,args):
        if not locked[0]:return
        if event.startswith(('socket.','subprocess.')) or event in {'os.system','os.remove','os.rename','os.mkdir','os.rmdir'}:
            raise RuntimeError('Offline read-only smoke disallows '+event)
        if event=='open' and ((isinstance(args[1],str) and any(c in args[1] for c in 'awx+')) or (args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))):
            raise RuntimeError('Smoke attempted filesystem write')
    sys.addaudithook(restrict)
    verify_source(False)
    roster=qs.load(qs.HERE/'roster.json')
    row=next(t for t in roster['tasks'] if t['task']==TASK)
    task=TaskDefinition.load(SRC/DOM/f'tasks/{TASK}.json')
    domain=get_domain_config('travel')
    protocol=load_default_protocol()
    expected=protocol.simulator_metadata('travel')
    base_hash=digest((SRC/DOM/'prompts/user_sim_base.md').read_bytes())
    assert base_hash==expected['simulator_prompt_hash']
    roles={r['id']:r for r in row['roles']['query']}
    receipts=[]; runs=[]
    for key,positions in [('48-5',['E2.B2','E2.B4','E2.B5']),('51-5',['E2.B2','E2.B4','E4.B9'])]:
        archive=roles[key]
        attrs=metadata(archive)
        turns=qs.read_query(TASK,key)
        assert {k:attrs[k] for k in expected}==expected
        assert attrs['task_id']==task.task_id and attrs['user_id']==task.user_id and turns[0]['msg']==task.opening_message
        assert attrs['judge_prompt_hashes']==protocol.domain_prompt_hashes('judge','travel') and attrs['judge_model']==protocol.data['judge']['model']
        source_events={c['id']:c for t in turns for c in t['calls']}
        data,path=load_task_environment(domain,task)
        assert path.resolve()==(SRC/DOM/f'task_envs/{TASK}.json').resolve()
        fresh=data.deep_copy()
        env=domain.environment_class(fresh,now=task.now)
        prompt=domain.build_simulator_prompt(task,data,task.user_id)
        orig=canonical(data.to_dict())
        before=canonical(fresh.to_dict()); snap=canonical(env.get_full_snapshot())
        assert before==orig
        for pos in positions:
            c=source_events[pos]
            name=c['tool']; assert name in {'get_booking','get_policies','search_flights'}
            assert name not in domain.write_tool_names
            reply=env.tool_handlers[name](c['args'])
            assert reply==c['ret'],(key,pos,name)
            receipts.append({'role':key,'native_event':pos,'tool':name,'arguments':c['args'],'result':reply,
                'archive_and_local_result_canonical_sha256':canonical(reply)})
        assert before==canonical(fresh.to_dict())==canonical(data.to_dict())
        assert snap==canonical(env.get_full_snapshot())
        runs.append({'role':key,'archive_raw_sha256':archive['raw_sha256'],'visible_sha256':archive['visible_sha256'],
            'archive_identity':attrs,'fixture_full_canonical_sha256':orig,'before_after_data_sha256':before,
            'before_after_native_snapshot_sha256':snap,'task_opening_compared_exactly':True,
            'agent_prompt_sha256':digest(domain.agent_system_prompt.format(now=task.now,user_id=task.user_id).encode()),
            'assembled_simulator_prompt_sha256':digest(prompt.encode()),'native_receipts_compared_exactly':len(positions)})
    assert runs[0]['before_after_native_snapshot_sha256']==runs[1]['before_after_native_snapshot_sha256']
    out={'task':TASK,'clock':task.now,'release_task_sha256':digest((SRC/DOM/f'tasks/{TASK}.json').read_bytes()),
         'release_fixture_sha256':digest((SRC/DOM/f'task_envs/{TASK}.json').read_bytes()),
         'tool_schema_canonical_sha256':canonical(domain.tool_schemas),'release_tool_count':len(domain.tool_schemas),
         'release_simulator_metadata':expected,'roles':runs,'completed_local_resets':2,'read_only_tool_calls':len(receipts),
         'simulator_calls':0,'actor_calls':0,'judge_calls':0,'simulated_write_calls':0,'socket_connections':0,'state_modified':False}
    locked[0]=False
    for name,contents in [('smoke.json',out),('receipts.json',receipts)]:
        p=HERE/name
        b=(json.dumps(contents,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
        if '--write' in sys.argv and not p.exists():p.write_bytes(b)
        assert p.read_bytes()==b,name
        print(name,digest(b))
if __name__=='__main__':main()
