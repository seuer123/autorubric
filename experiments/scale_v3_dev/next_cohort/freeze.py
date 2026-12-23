"""Freeze V1 known-family reserve IDs, without reading any corpus, references or trajectories."""
import hashlib
import json
from collections import Counter,defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
V1=EXP/'scale_v1/tool';V2=EXP/'scale_v2_dev';FRESH=EXP/'scale_v3_dev/fresh'
SEED='extended-eight-v1'
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def store(p,value):
    data=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode();p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        if data!=p.read_bytes():raise ValueError('Frozen file differs: '+str(p))
    else:p.write_bytes(data)
def rank(*p):return sha('|'.join([SEED,*p]).encode())
def main():
    registry=V1/'family_registry.json';v2=V2/'materials/split.json';fresh=FRESH/'split.json';base=V1/'development.json'
    ladders=[V2/'formal_planning'/f'{domain}_candidate_ladder.json' for domain in ('tool','coding','web')]
    old={r['task_id'] for r in read(registry)['tasks'] if r['split'] in ('prior','development')}
    old.update(r['task_id'] for r in read(v2)['selection']);old.update(r['task_id'] for r in read(fresh)['tasks'])
    official={r.get('id',r.get('task_id')) for p in ladders for r in read(p)['rows']};assert None not in official
    assert len(old)==36 and not old & official
    ordered=[];eligible={};families={}
    for service in ('airline','retail'):
        raw=[x for x in read(registry)['tasks'] if x['task_id'].startswith('tau-'+service+'-') and x['split']=='reserve' and x['group_status']=='known_family' and x['task_id'] not in old|official]
        buckets=defaultdict(list)
        for x in raw:buckets[x['family_id']].append(x)
        for b in buckets.values():b.sort(key=lambda x:rank(x['task_id']))
        fs=sorted(buckets,key=lambda f:rank(service,'family',f))
        eligible[service]=len(raw);families[service]=len(fs)
        interleave=[buckets[f][i] for i in range(max(map(len,buckets.values()),default=0)) for f in fs if i<len(buckets[f])]
        ordered.extend(dict(task_id=x['task_id'],domain=service,family_id=x['family_id'],rank_in_domain=n+1,id_rank_sha256=rank(x['task_id'])) for n,x in enumerate(interleave[:9]))
    sources=[registry,base,v2,fresh,*ladders,V1/'source_manifest.json',V1/'build_sample.py',V2/'materials/build_materials.py',FRESH/'cohort.py',EXP/'scale_v3_dev/pools/build.py',EXP/'scale_v3_dev/pools/freeze.py',Path(__file__)]
    spec={'stage':'Outcome-blind next developmental cohort; queue and roles first. No replacement or scoring.','seed':SEED,'queue_rule':'Separate service. Rank family buckets by SHA256(seed|service|family|family_id). Rank tasks within family by SHA256(seed|task_id). Round-robin one per nonempty bucket per pass. Take first nine per domain, no replacement, even when recruitment fails.','roles':'Use the existing fresh/cohort role policy: confirm complete messages and a visible assistant answer; choose two Query (one per model) using prior deterministic split and its original rank. Both Query trial numbers are excluded from both Support models. Rank Support within each model with original fresh policy and interleave, deduplication by full fingerprint. Require exactly eight Support, two Query and both models on both sides. Require one identical opaque source scenario across chosen runs, no exact scenario or full-visible duplication with any old developmental task or previous new task. If insufficient log every failed task; do not redraw.','eligible_counts':eligible,'eligible_family_counts':families,'old_development_ids':sorted(old),'formal_metadata_identity_counts':{p.name:len(read(p)['rows']) for p in ladders},'selection':ordered,'inputs':{str(p.relative_to(EXP)):sha(p.read_bytes()) for p in sources}}
    store(HERE/'split.lock.json',spec);print(sha((HERE/'split.lock.json').read_bytes()),len(ordered),eligible,dict(Counter(x['family_id'] for x in ordered)))
if __name__=='__main__':main()
