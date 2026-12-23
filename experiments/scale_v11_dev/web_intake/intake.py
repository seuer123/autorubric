"""Frozen cohort and offline/online source-only interface. Never loads expert values or runs a website."""
from collections import Counter
import hashlib,json,os,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V6=EXP/'scale_v6_dev/web_extension'
REG=EXP/'scale_v11_dev/admission_notes'
sys.path.insert(0,str(V6))
import obtain as old
from obtain import sc
load,save,sha=old.load,old.save,old.sha
CAP=600*1024**2
PROXY=os.getenv('WEB_ARCHIVE_PROXY','http://127.0.0.1:1082')

def lock(name,files):
    save(HERE/name,{'files':{str(p.relative_to(EXP)):sha(p) for p in sorted(set(files))}})
def verify(name):
    for p,h in load(HERE/name)['files'].items():assert sha(EXP/p)==h,p

def freeze():
    audit=load(REG/'delivery.lock.json')
    for p,h in audit['output_sha256'].items():assert sha(REG/p)==h
    src=load(REG/'inventory.json')['available_external_route']
    cand=[r for r in src['source'] if r['first_id_per_new_template']]
    assert len(cand)==29 and [r['task_id'] for r in cand]==src['prospective_one_per_template_queue']
    picked=cand[:10];which={r['task_id'] for r in picked}
    assert len(which)==len({r['template_id'] for r in picked})==10
    rows=[];roles=[]
    for x in picked:
        t=x['task_id']; rank=x['rank']
        rows.append(dict(id=t,rank=rank,template_id=x['template_id'],sites=x['sites']))
        for role,model in sc.modelroles(rank).items():
            record=x['public_path_index_and_annotation_keys'][model]
            assert record['unique_label_free_annotation_key']
            path=record['path'];roles.append(dict(task=t,rank=rank,template=x['template_id'],role=role,model=model,path=path,
                                exp_name=path.split('/')[3],archive_key_count=1,expert_key_rows=1))
    save(HERE/'queue.json',{'tasks':rows,'prior_eligible_template_count':len(cand),'unopened_template_count':len(cand)-len(picked),
                            'selection':'first ID per remaining template in frozen admission_notes order, first ten, no replacement'})
    save(HERE/'reference_keys.json',{'dataset_revision':sc.REV,'records':roles,'opened_reference_values':0})
    save(HERE/'protocol.json',{'scope':'Read-only acquisition of archived regular website interactions only. No browser execution, labels, model or scoring.',
        'roster':'Ten unique templates in prior locked order. Do not open unselected task bodies. Machine project selected task ID/intent/template from the official config; do not decode sibling task definitions. Restrictive/ambiguous or high-risk requests excluded from archive acquisition, routine navigation/shopping/map/community or project business only.',
        'budget':'600 MiB including authoritative metadata body; whole quartets in rank order, preserve cap block and failures without replacing. Maximum two retrievals per object. HEAD metadata contains no response body. Check locally available pinned object before transfer.',
        'role_scope':'S1,S2,S3,Q1 as in v6; four named sources, independent identity and matching label-free key for each. No expert judgments.',
        'eligibility':'All four complete observable records, identical goal/seed/normalized starting URL/tabs/title, four distinct native and normalized visible records. Exact normalized starting tree, or identical normalized line multiset, or conservative case-specific replay of target-state equality and only irrelevant differences supported by archived observations. Unknown case state or unverifiable external destination -> keep unadmitted. Flag duplicate action sequences and all overlap with Q. Never infer backend identity from URL or screenshot.',
        'delivery':'Same role/per-task visible and source_receipts JSON interface as v6. Record reserved-only, excluded and partial separately; projection may contain ordinary site text and synthetic identifiers. No inference or original site execution.'})
    lock('source_plan.lock.json',[HERE/n for n in ('intake.py','queue.json','reference_keys.json','protocol.json')]+[REG/'delivery.lock.json',REG/'inventory.json',
         V6/'protocol.json',V6/'obtain.py',V6/'inventory.py',V6/'acquire_archives.py',
         EXP/'scale_v1/web/template_audit.json',EXP/'scale_v2_dev/admission/web/structural_check.py'])
if __name__=='__main__':
    freeze();print(sha(HERE/'source_plan.lock.json'))
