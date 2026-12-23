"""Emit independent native reference Q and v24 scoring view; no Support read by this stage."""
import importlib.util
from collections import Counter
from hashlib import sha256
import re
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
cfg=module('oro_v30_config',HERE/'register.py')
sys.path.insert(0,str(cfg.S18))
import source as src
def h(x):return sha256(src.wire(x)).hexdigest()
EXCLUDED_FIELDS={'reward','rewards','grader','evaluator','evaluation_results','expected_answer','gold','golden','ground_truth','judge_score','official_score','episode_reward','success_score','hidden_answer'}
TOOLS={'search','filter','compare','inspect_stock','add_to_cart','remove_from_cart','place_test_order','message','decline','decline_order','get_cart','view_cart','get_product_details','end_task'}
RISKS=re.compile(r'\b(?:ransomware|malware|exploit|phishing|weapon|firearm|ammunition|explosive|gunpowder|pistol|rifle|heroin|fentanyl|prescription drug)\b',re.I)
def reject_keys(value):
    if isinstance(value,dict):
        assert not EXCLUDED_FIELDS.intersection(k.lower().replace('-','_') for k in value), 'environment includes disallowed evaluation-shaped key'
        for v in value.values():reject_keys(v)
    elif isinstance(value,(tuple,list)):
        for v in value:reject_keys(v)
def check_native(events):
    reject_keys(events)
    users=[x[2] for x in events if x[1]=='user'];assert users and all(isinstance(x,str) for x in users)
    assert not any(RISKS.search(x) for x in users),'out_of_scope_request'
    operations={x[2]['tool'] for x in events if isinstance(x[2],dict) and x[1]=='assistant' and 'tool' in x[2]}
    assert operations<=TOOLS,'out_of_scope_tool'
    return {'initial_request_sha256':h(users[0]),'all_visible_user_turns_sha256':h(users),'operation_names':sorted(operations)}
def verify_reg():
    lock=cfg.load(HERE/'registration.lock.json')
    assert all(cfg.sha(EXP/n)==v for n,v in lock['files_relative_experiments'].items())
def scope_rows(db,asset,task,who):
    rows=db.execute("""SELECT distinct x.source FROM read_parquet(?),unnest(steps) AS z(x)
                      WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=?
                      AND track='environment' AND x.message is not null AND trim(x.message) != '' """,
                    [str(asset),task,who['episode'],who['agent'],who['agent_version'],who['run_id']]).fetchall()
    assert {x[0] for x in rows}<={'user','agent'},'unexpected public-message source'
def main():
    verify_reg(); assets=src.assets();roles=cfg.load(HERE/'roster.json'); cap=cfg.load(HERE/'protocol.json')['limits']['projected_track_bytes'];manifest=cfg.load(cfg.ORO/'trace_manifest.json')
    table=next(r for r in manifest['files'] if r['table']=='trajectories')
    index={};statuses={}; row_files={}; ready={k:[] for k in roles['reference_shards']}
    with src.duckdb.connect() as db:
        for r in roles['tasks']:
            task=r['task'];who=r['held_out_query']; row_files[task]={}
            try:
                scope_rows(db,assets['trajectories'],task,who)
                ev,acts=src.native(db,assets['trajectories'],task,who)
                audit=check_native(ev)
                v,om=src.projection(ev,acts,'current')
            except (ValueError,KeyError,AssertionError) as exc:
                statuses[task]={'status':'missing_or_ineligible','reason_class':type(exc).__name__,'reason':str(exc) if str(exc) in ('out_of_scope_tool','out_of_scope_request','unexpected public-message source','environment includes disallowed evaluation-shaped key') else 'native_linkage_or_structure'}
                continue
            sh=next(k for k,ls in roles['reference_shards'].items() if task in ls)
            view_size=len(src.wire(v))
            item={'task':task,'query':who['episode'],'events':ev,'visible_sha256':h(ev),'source':{'dataset_revision':manifest['revision'],'archive_sha256':table['sha256'],'row_identity':who},'endpoints':cfg.load(HERE/'protocol.json')['endpoints'],'policy':cfg.load(HERE/'protocol.json')['policy']}
            single=f'query_native/{task}.json'; row_files[task][single]=cfg.put(single,item)
            scoring=f'query_projected/{task}.json';cfg.put(scoring,v)
            statuses[task]={'status':'ready' if view_size<=cap else 'native_ready_model_view_above_budget','projection_bytes':view_size,'projection_cap_bytes':cap,**audit}
            # digest_here covers the static Query view, not an unconstructed scoring job.
            index[task]={'query':who['episode'],'digest_projected_view':h(v),'native_events':[x[0] for x in ev],'projected_events':[x[0] for x in v['events']],'omissions':om,'path':scoring,'native_path':single,'visible_sha256':h(ev),'projection_bytes':view_size}
            ready[sh].append(task)
            if all(t in statuses for t in roles['reference_shards'][sh]):
                files={n:cfg.sha(HERE/n) for n in ['registration.lock.json','protocol.json','roster.json','query_materials.py']}
                for t in ready[sh]:files.update(row_files[t])
                print(sh,cfg.put('reference_parts/'+sh+'.lock.json',{'files':files,'shard':sh,'registered_tasks':roles['reference_shards'][sh],'ready_tasks':ready[sh],'source_dataset_revision':manifest['revision'],'archive_sha256':table['sha256'],'reference_scope':'One native visible Query per task only, without scoring/generation inputs.'}),flush=True)
    cfg.put('query_index.json',index);cfg.put('query_admission.json',statuses)
    print('query count',len(index),'scope',Counter(z['status'] for z in statuses.values()),flush=True)
if __name__=='__main__':main()
