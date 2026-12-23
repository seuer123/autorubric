"""Read-only independent acceptance. No model runners or remote clients are imported."""
import ast
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from statistics import mean
import argparse,json,re
ROOT=Path(__file__).resolve().parent;EXP=ROOT.parents[1];REPO=EXP.parent
OLD=ROOT.parent/'conditional';NEW=ROOT.parent/'conditional_v2';COHORT=EXP/'scale_v3_dev/next_cohort'
ARMS=('random','coverage','same_pair_generic','coverage_structured','candidate')
PAIRS=[('candidate','coverage'),('candidate','same_pair_generic'),('candidate','coverage_structured'),('coverage_structured','coverage'),('same_pair_generic','coverage'),('candidate','random')]
FIELDS={'trigger':24,'joint_evidence':30,'violation':40,'unknown':19}
def read(p):return json.loads(p.read_bytes())
def fsha(p):return sha256(p.read_bytes()).hexdigest()
def packed(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def key(x):return sha256(packed(x).encode()).hexdigest()
def save(name,x):
    p=ROOT/name;b=(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if p.exists():assert b==p.read_bytes(),name
    else:p.write_bytes(b)
def verify_lock(p,base,checkfiles=True):
    d=read(p);files=d['files']
    if checkfiles:
        for n,h in files.items():
            f=(base/n).resolve();assert f.is_relative_to(base.resolve()) and fsha(f)==h,n
    return fsha(p)
def old_snapshot():
    paths=list(sorted((OLD/'attempts/gen').glob('*/*.json')));outs=list(sorted((OLD/'gen_outputs').glob('*.json')))
    launched=defaultdict(list);usage=Counter();statuses=Counter();errors=Counter();missing=0
    for p in paths:
        x=read(p);launched[p.parent.name].append((p.name,x['status']));statuses[x['status']]+=1
        if not x.get('usage'):missing+=1
        else:usage.update(x['usage'])
        if x['status']!='ok':errors[x.get('error','unspecified')]+=1
    outputs={p.stem for p in outs};exhausted=[k for k,x in launched.items() if k not in outputs and len(x)==2]
    unfinished=[k for k,x in launched.items() if k not in outputs and len(x)<2]
    pending={p.stem for p in (OLD/'gen_inputs').glob('*.json')}-set(launched)
    reg=read(OLD/'gen_index.json'); pairs=read(OLD/'selection.json')
    assert not (OLD/'predictions.lock.json').exists() and not (OLD/'generation.lock.json').exists()
    old={'planned_tasks':len(reg),'planned_logical_generation':sum(map(len,reg.values())),'planned_distinct_generation_payloads':len({h for a in reg.values() for h in a.values()}),
      'attempted_distinct_payloads':len(launched),'successful_payloads':len(outputs),'distinct_exhausted_failures':len(exhausted),'interrupted_with_recorded_but_unexhausted_attempt':len(unfinished),'no_recorded_attempt':len(pending),'recorded_attempts':len(paths),'status':dict(statuses),'error_counter':dict(errors),
      'missing_usage':missing,'usage_reported':dict(usage),'score_calls':len(list((OLD/'attempts/score').glob('*/*.json'))),'published_generation_or_prediction_lock':False,
      'source_design_sha256':fsha(OLD/'design.lock.json'),'receipt_files_sha256':{str(p.relative_to(OLD)):fsha(p) for p in paths+outs},
      'stopped_run_pair_differed':sorted(k for k,x in pairs.items() if x['coverage']!=x['selected']),
      'interpretation':'Amounts represent old durable attempt receipts, including both successes and failed responses. Last unreceipted interrupted transport may incur unavailable provider usage; no extrapolation of it. No machine-readable historical score or endpoint-level result.'}
    save('historical_snapshot.json',old);return old
def align_schema_source():
    spec=ast.parse((OLD/'schema.py').read_text())
    return next(ast.literal_eval(n.value) for n in spec.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='R_SCOPE' for x in n.targets))
def render_trace(tr,alias):
    records=[];mapping={}
    for i,e in enumerate(tr['events'],1):
        v=f'v{i:03}';payload={k:t for k,t in e.items() if k not in ('id','role')};mapping[v]=e['id']
        records.append([v,e['role'],payload['text'] if set(payload)=={'text'} else packed(payload)])
    assert len(mapping)==len(set(mapping.values()))
    return {'id':alias,'events':records},mapping
def timing_provenance():
    src=read(COHORT/'split.lock.json')['selection'];spec=read(OLD/'selection.json')
    assert set(spec)=={r['task_id'] for r in src} and len(src)==18
    for x in spec.values():
        assert all(len(x[k])==len(set(x[k]))==2 for k in ('coverage','selected','random'))
    return {'tasks':18,'original_source_split_sha256':fsha(COHORT/'split.lock.json'),'old_selection_sha256':fsha(OLD/'selection.json'),'candidate_pair_different_from_coverage':sorted(k for k,x in spec.items() if x['selected']!=x['coverage']),'interpretation':'Compare procedures fixed before this repair on the same already-exposed development tasks. Selection is powered only by the handful of changed tasks. Generic vs structured additionally changes instructions, field constraints and deterministic rendering.'}
def read_plan():
    historical=old_snapshot();ctx=timing_provenance()
    save('acceptance_plan.lock.json',{'scope_stage':'Before release of conditional_v2 predictions; historical and procedure facts only','protocol_sha256':fsha(ROOT/'protocol.json'),'historical_facts_sha256':fsha(ROOT/'historical_snapshot.json'),'scope_alignment':align_schema_source(),'fixed_cohort':ctx})
    print('stopped run',historical['recorded_attempts'],historical['status'],historical['usage_reported'],'selection',ctx['candidate_pair_different_from_coverage'])
