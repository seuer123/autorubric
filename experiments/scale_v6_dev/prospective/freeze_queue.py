"""Choose whole metadata-only families; never inspect reserve text, runs, labels or predictions."""
from collections import Counter
from itertools import combinations
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
EXPOSURE=EXP/'formal_v1/exposure.json'
FAMILIES=EXP/'scale_v1/tool/family_registry.json'
PRIOR=EXP/'scale_v3_dev/development_registry.json'
FORMAL=EXP/'formal_v1/tool/materials/role_index.json'
SEED='prospective-service-and-family-v6'
def load(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def tag(*parts):return sha256('|'.join([SEED,*map(str,parts)]).encode()).hexdigest()
def write(p, data):
    blob=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists() and p.read_bytes()!=blob:raise ValueError('sealed file changed: '+str(p))
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(blob) if not p.exists() else None
def freeze():
    expo=load(EXPOSURE);eligible=set(expo['original_tool_remaining_in_previously_seen_families']); old=set(expo['original_tool_task_ids_with_prior_development_exposure']);formal=set(expo['original_tool_task_ids_consumed_for_this_frozen_comparison'])
    assert len(eligible)==50 and len(old)==54 and len(formal)==47 and (not eligible&(old|formal))
    assert old=={r['task_id'] for r in load(PRIOR)['used_tasks']} and formal=={r['source_task'] for r in load(FORMAL)['tasks']}
    reg={r['task_id']:r for r in load(FAMILIES)['tasks']}
    assert all(reg[t]['split']=='reserve' and reg[t]['group_status']=='known_family' for t in eligible)
    families={reg[t]['family_id'] for t in eligible}
    candidates=[]
    for n in range(1,len(families)+1):
        for fs in combinations(sorted(families),n):
            take=sorted(t for t in eligible if reg[t]['family_id'] in fs)
            if len(take)>12:continue
            ct=Counter(t.split('-')[1] for t in take)
            candidates.append(((-len(take),abs(ct['airline']-ct['retail']),-len(fs),tag('combo',*fs)),fs,take))
    _,fs,take=min(candidates)
    def meta(t):return dict(source_task=t,domain=t.split('-')[1],family=reg[t]['family_id'],family_seen_in_previous_development=reg[t]['family_id'] in {reg[o]['family_id'] for o in old})
    selected=[meta(t) for t in sorted(take,key=lambda t:tag('task',t))]
    holdout=[meta(t) for t in sorted(eligible-set(take),key=lambda t:tag('reserve',t))]
    assert len(selected)==12 and len(holdout)==38 and not {r['family'] for r in selected}&{r['family'] for r in holdout}
    write(HERE/'queue.lock.json',{'scope':'Development on previously seen families; reserve is never inspected. Task-disjointness verified against 54 historical development and 47 formal IDs. It cannot rule out model pretraining or human familiarity.','seed':SEED,'selection_rule':'Enumerate all whole-family assignments with at most 12 development tasks. Maximize number of tasks, then minimize absolute airline-retail difference, then maximize family diversity, then SHA256 of combo seed and sorted family IDs. No backfill on material or reader failure.','reserve_limitation':'Only six airline IDs remained across both complete airline families. Reaching six per service while preserving full-family separation uses every airline ID. The 38 remaining IDs are retail, across two families.','roles':'Original fixed v3 eight-Support/two-Query selection from two model families. Both Query trial numbers excluded from every Support, complete visible recordings only. Reject any original scene, normalized full trace or source record collision with earlier developmental/formal rosters or this queue. Redact role packets with formal v1 projector; generation objective is drawn only from first Support.','development':selected,'held_out_metadata_only':holdout,'baseline_counts':{'historical_development':54,'formal':47},'sources':{str(p.relative_to(REPO)):sha(p) for p in [EXPOSURE,FAMILIES,PRIOR,FORMAL,Path(__file__).resolve()]}})
    print('queue',sha(HERE/'queue.lock.json'))
if __name__=='__main__':freeze()
