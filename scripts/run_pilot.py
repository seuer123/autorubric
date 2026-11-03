#!/usr/bin/env python3
"""Auditable, resumable pilot runner; all paid calls share the application's ledger."""
import argparse
import json
import math
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import load_local_env
from lab.service import Lab,digest,timestamp
from lab.engine import selection_material,estimate_tokens


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    temp.replace(path)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--split',choices=['dev','test'],default='dev')
    p.add_argument('--task',action='append',default=[])
    p.add_argument('--methods',nargs='+',default=['rules','random','coverage','combined','relations'])
    p.add_argument('--budget-ratio',type=float,default=0.6)
    p.add_argument('--repeat-id',type=int,default=0)
    p.add_argument('--seed',type=int,default=17)
    p.add_argument('--allow-unverified',action='store_true',help='Exploratory only; never a main result')
    p.add_argument('--plan-only',action='store_true',help='No model calls; show data and split readiness')
    p.add_argument('--query-limit',type=int,default=0,help='0=all; nonzero is smoke test only')
    args=p.parse_args()
    if not math.isfinite(args.budget_ratio) or not 0<args.budget_ratio<=1:p.error('budget-ratio must be within (0,1]')
    if args.repeat_id<0 or args.query_limit<0:p.error('repeat-id/query-limit must be nonnegative')
    allowed={'rules','random','coverage','combined','relations','prompt','relations_no_contrast','relations_no_alternative','relations_single'}
    if not set(args.methods)<=allowed:p.error('Unknown method')
    load_local_env();lab=Lab(ROOT)
    tasks=[t for t in lab.list_tasks() if t['provenance'].get('kind')=='public' and t['split']==args.split and (not args.task or t['id'] in args.task)]
    if not tasks:raise SystemExit('No matching public tasks. Inspect data audit; fixtures are excluded.')
    source={t['id']:digest(lab.tasks()[t['id']]) for t in tasks}
    plan=dict(schema_version=1,split=args.split,task_ids=[t['id'] for t in tasks],source_digests=source,methods=args.methods,
              budget_ratio=args.budget_ratio,budget_unit='UTF-8 bytes conservative token estimate',repeat_id=args.repeat_id,seed=args.seed,
              model=lab.model.config()['model'],exploratory=args.allow_unverified,query_limit=args.query_limit,
              reference_status='not_yet_verified',protocol_version='pilot-v1',code_files={})
    for f in ['lab/engine.py','lab/service.py','lab/model.py']:
        plan['code_files'][f]=digest((ROOT/f).read_text())
    exp_id='pilot_'+digest(plan)[:16]
    plan['experiment_id']=exp_id
    path=ROOT/'experiments'/exp_id/'manifest.json'
    if args.plan_only:
        print(json.dumps(dict(plan=plan,task_inventory=tasks,api_status={k:v for k,v in lab.model.status().items() if k!='base_url'}),ensure_ascii=False,indent=2))
        return
    if not lab.model.status()['live_configured']:raise SystemExit('Model configuration incomplete; no call made.')
    # Verify the gate before any preprocessing/call, not after results exist.
    for row in tasks:
        provenance=row['provenance']
        if provenance.get('version_alignment')!='verified' and not args.allow_unverified:
            raise SystemExit('Task '+row['id']+' has unverified version alignment. Only explicit exploratory runs are permitted.')
    if args.split=='test' and not (ROOT/'experiments/development_freeze.json').exists():
        raise SystemExit('Freeze development choices in experiments/development_freeze.json before test runs.')
    manifest=json.loads(path.read_text()) if path.exists() else dict(plan=plan,started_at=timestamp(),status='running',tasks={})
    save(path,manifest)
    for row in tasks:
        tid=row['id'];result=manifest['tasks'].setdefault(tid,{'methods':{}})
        print('Task '+tid,flush=True)
        try:
            t=lab.task(tid)
            if not t.get('requirements') or any(not tr.get('features') for tr in t['trajectories'] if tr['role']=='support'):
                lab.annotate(tid)
            t=lab.task(tid)
            ids=[tr['id'] for tr in t['trajectories'] if tr['role']=='support']
            full=estimate_tokens(selection_material(t,ids));base=estimate_tokens(selection_material(t,[]))
            budget=base+math.floor((full-base)*args.budget_ratio)
            result.update(annotation_digest=digest(t),budget=budget,full_material_estimate=full,context_estimate=base)
            queries=[tr['id'] for tr in t['trajectories'] if tr['role']=='query']
            if args.query_limit:queries=queries[:args.query_limit]
            result['query_ids']=queries
            for method in args.methods:
                group=result['methods'].setdefault(method,{'runs':{},'failures':[]})
                rubric=lab.store.get('rubric',group.get('rubric_id',''))
                try:
                    if not rubric:
                        rubric=lab.rubric(tid,method,budget,args.seed,'live',repeat_id=args.repeat_id,experiment_id=exp_id)
                        group['rubric_id']=rubric['id'];save(path,manifest)
                    for qid in queries:
                        if qid in group['runs']:continue
                        try:
                            run=lab.evaluate(tid,rubric['id'],qid,'live')
                            group['runs'][qid]=run['id']
                        except Exception as e:
                            group['failures'].append({'stage':'evaluation','query_id':qid,'type':type(e).__name__,'message':str(e),'at':timestamp()})
                        save(path,manifest)
                except Exception as e:
                    group['failures'].append({'stage':'rubric','type':type(e).__name__,'message':str(e),'at':timestamp()})
                    save(path,manifest)
                print('  '+method+': '+str(len(group['runs']))+' scored, '+str(len(group['failures']))+' recorded failures',flush=True)
        except Exception as e:
            result.setdefault('preprocessing_failures',[]).append({'type':type(e).__name__,'message':str(e),'at':timestamp()})
        manifest['spent_usd']=lab.store.spent();save(path,manifest)
    # Completion refers to attempted orchestration only, not scientific validity.
    manifest['status']='attempted';manifest['finished_at']=timestamp();save(path,manifest)
    save(path.parent/'calls.json',lab.store.calls())
    print(json.dumps({'experiment_id':exp_id,'manifest':str(path),'spent_usd':lab.store.spent(),'reference_status':'requires_independent_review'},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
