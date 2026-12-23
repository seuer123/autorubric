"""Register only WorkArena identity metadata. Opens no run body or label."""
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter,defaultdict

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
SRC=EXP/'revalidation_20261117/new_task_audit'
TASK='workarena.servicenow.sort-service-catalog-item-list'
REV='b6d17e646009d6cb63d5dd7be78807b680693f61'
D=lambda b:hashlib.sha256(b).hexdigest()
def write(name,d):
    p=HERE/name;b=(json.dumps(d,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
def register():
    data=json.loads((SRC/'sources/arb_cleaned_paths.json').read_bytes());assert data['revision']==REV
    with (SRC/'sources/arb_splits.csv').open() as f:
        split={r['task_id']:r for r in csv.DictReader(f) if r['benchmark'] in ('workarena_l1','workarena_l2')}
    runs=defaultdict(dict)
    for path in data['paths']:
        if not path.startswith('cleaned/workarena/'):continue
        _,domain,model,exp,filename=path.split('/')
        task=filename[:-5];assert filename.endswith('.json') and task in split and model not in runs[task]
        runs[task][model]=dict(model=model,exp_name=exp,path=path)
    assert len(runs)==118 and {len(x) for x in runs.values()}=={4}
    fields=['benchmark','task_id','model_name','exp_name']
    # Official label store is represented by its already published, outcome-free metadata index here.
    metadata=json.loads((SRC/'run_metadata_without_labels.json').read_bytes())
    keyset={(r['benchmark'],r['task_id'],r['model_name'],r['exp_name']) for r in metadata}
    for task in runs:
        for model,r in runs[task].items():assert ('workarena',task,model,r['exp_name']) in keyset
    roles={r:spec for r,spec in zip(('S1','S2','S3','Q1'),[runs[TASK][m] for m in sorted(runs[TASK])])}
    source_files=['sources/arb_cleaned_paths.json','sources/arb_splits.csv','sources/arb_complete_task_ids.csv','run_metadata_without_labels.json','source_manifest.json']
    out={'scope':'One development-only WorkArena read-only task-template witness, selected by fixed ordinary title before accessing any trace. Full native bodies for other 117 classes, official labels and model judgments remain unopened. WorkArena backend not contacted. All source bytes are treated as inert.',
         'dataset':'McGill-NLP/agent-reward-bench','revision':REV,'task':TASK,'official_split':split[TASK],
         'role_assignment':'Alphabetical archive model names; first three Support roles, last disjoint model as Query. Check only structural identity, sanitized goal/starting-object agreement and state evidence availability. Do not grade the held-out action or unblind experts.',
         'roles':roles,'prior_local_indices':{p:D((SRC/p).read_bytes()) for p in source_files},
         'candidate_counts_by_level_split':{f'{a}.{b}':v for (a,b),v in Counter((r['benchmark'],r['split']) for r in split.values()).items()},
         'metadata_four_distinct_model_ids':len(runs),'current_research_overlap':'Earlier case bodies used webarena.<number>, not workarena.servicenow.*; previous Nov 17 source-level inventory covers WorkArena identity metadata. Shared publisher, browsers and source-specific expert protocol. No claim of independent archive or unrelated model training.',
         'predeclared_evidence':'Same concrete task requires archived seed, normalized user-visible goal and bound requested field/direction plus comparable initial page. Successful native evidence, if possible, must be a later page state for the actual requested sort columns/directions rather than merely a click. Use protected grading keys as presence only. Record missing proof; a template name alone cannot establish common instantiation.',
         'allowed':'up to four fixed task files, <=64 MiB each, versioned source code/doc and no service calls. Local analytical projections only; no screenshots or raw browser text retained.',
         'remaining_body_access':0}
    write('registration.lock.json',out)
    print(D((HERE/'registration.lock.json').read_bytes()),out['candidate_counts_by_level_split'])
if __name__=='__main__':register()
