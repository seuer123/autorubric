"""Isolated Support-only 3-choose-2 replay; no Query bodies or archived outcomes decoded."""
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
EXP=BASE.parents[1]
REG='444ae9ab3d85b6bb01d9995c5380bf7bd65ddfaa00eecf9ee5f6cfeff3fe40ba'
DEPEND=['scale_v24_dev/cross_source/airline/build_support.py','scale_v21_dev/airline_prospective/support.py',
        'scale_v21_dev/airline_pool_extension/check.py','scale_v21_dev/airline_pool_extension/pair_selector.py',
        'scale_v14_dev/goalshift_admission/support_check/replay.py','scale_v14_dev/goalshift_admission/catalog.py',
        'scale_v15_dev/goalshift/term_contrast.py','scale_v2_dev/source_expansion/project_json.py','scale_v1/select_pairs.py']
def h(b):return sha256(b).hexdigest()
def enc(v):return (json.dumps(v,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode()
def saved(n,v,verify=False):
    p=HERE/n;b=enc(v)
    if p.exists() or verify:assert p.read_bytes()==b,n
    else:p.write_bytes(b)
def read(p):return json.loads(p.read_bytes())
def plan():
    assert h((BASE/'registration.lock.json').read_bytes())==REG
    lock=read(BASE/'registration.lock.json')
    assert h((BASE/'registration.json').read_bytes())==lock['files']['registration.json']
    reg=read(BASE/'registration.json');by={r['task']:r for r in reg['tasks']};slots=[]
    for t in reg['audit_tasks']:
        r=by[t]
        for s in ('S1','S2','S3'):
            v=r['roles'][s]
            assert v['agent']!=r['roles']['Q1']['agent'] and v['user_model']!=r['roles']['Q1']['user_model']
            assert v['record_id']!=r['roles']['Q1']['record_id'] and v['visible_sha256']!=r['roles']['Q1']['visible_sha256']
            slots.append(dict(task=t,slot=s,role=v,goal_sequence_sha256=r['goal_sequence_sha256']))
    assert len(slots)==len({(r['role']['file'],r['role']['position']) for r in slots})==18
    return dict(registration_sha256=REG,seed=reg['prior_seed'],tasks=reg['audit_tasks'],rows=slots,
        runtime_objects_by_commit=reg['runtime_objects_by_commit'],previous_eligible_scenes=6,
        access='Decode only these 18 visible message arrays and their bound identity, trial, termination field, native policy and metadata. All Query episodes, other scenario task documents, hidden intent, system private thoughts and evaluator fields remain outside this scanner. No model scores or fixture actions.',
        output='Strict v21 selection and v24 roles. Persist only identity hashes, selection, coverage counts, source/event positions, no raw conversation, unredacted terms or passenger data. Retain failed slots; no substitution.')
def freeze(verify=False):
    p=plan();saved('plan.json',p,verify)
    item={'registration_sha256':REG,'files':{n:h((HERE/n).read_bytes()) for n in ['plan.json','audit.py']},
          'source_implementation':{n:h((EXP/n).read_bytes()) for n in DEPEND}}
    saved('plan.lock.json',item,verify)
def run(verify=False):
    freeze(True)
    p=read(HERE/'plan.json');spec=importlib.util.spec_from_file_location('v24_airline_bounded',EXP/DEPEND[0])
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old);s=old.s; select,_,_=old.prior.exact_selector()
    by_file=defaultdict(dict); mats=defaultdict(dict); roles=[]; af=[]
    for x in p['rows']:by_file[x['role']['file']][x['role']['position']]=x
    for file,targets in by_file.items():
        cache=s.CACHE/file;raw=cache.read_bytes();source_id=h(raw)
        assert all(source_id==r['role']['archive_sha256'] and len(raw)==r['role']['archive_bytes'] for r in targets.values())
        doc=s.Document(raw);root=doc.fields();e=doc.fields(doc.fields(root['info'][0])['environment_info'][0])
        policy=s.digest(doc.scalar(e['policy']));assert doc.scalar(e['domain_name'])=='airline'
        af.append(dict(archive=file,source_sha256=source_id,bytes=len(raw),registered_positions=len(targets)))
        for i,span in enumerate(doc.array(root['simulations'])):
            if i not in targets:continue
            x=targets[i];r=x['role'];t=x['task'];sl=x['slot'];f=doc.fields(span[0])
            assert doc.scalar(f['id'])==r['record_id'] and doc.scalar(f['task_id'])==t and doc.scalar(f['trial'])==r['trial']
            assert policy==r['policy_sha256']
            assert s.runtime(s.CACHE,r['runtime_git_commit'])==p['runtime_objects_by_commit'][r['runtime_git_commit']]
            done=doc.scalar(f['termination_reason']) if 'termination_reason' in f else None
            role,m,projection=old.role_mats(doc,span,t,r,sl)
            assert role['visible_sha256']==r['visible_sha256']
            assert len(projection['events'])==r['events']
            mats[t][sl]=m
            roles.append(dict(task=t,slot=sl,source_record=r['record_id'],source_sha256=source_id,source_offset=i,
                              visible_sha256=r['visible_sha256'],view_sha256=h(s.packed(projection).encode()),events=r['events'],
                              feature_count=len(m['features']),verified_policy_sha256=policy,
                              seven_runtime_objects_match=True,termination_reason=done,selected_activity_only=True))
    assert len(roles)==18
    results={}
    for t in p['tasks']:
        assert set(mats[t])=={'S1','S2','S3'}
        d=select(t,mats[t],p['seed'])
        assert len(d['options'])==3
        # A normalized per-task scope digest and local event addresses support inspection without disclosing identifiers or business terms.
        trimmed=[]
        for v in d['options']:
            w=[{k:ref[k] for k in ('operation','scope_sha256','feature','subcategory','left','right')} for ref in v['pair_only_witnesses']]
            trimmed.append({k:v[k] for k in ('pair','coverage_rank','evidence_rank','within_singleton_also_count')}|{'pair_only_witnesses':w})
        results[t]={k:v for k,v in d.items() if k!='options'}|{'options':trimmed}
    counts={'planned_tasks':6,'planned_supports':18,'verified_supports':len(roles),'source_archive_bytes_scanned_for_digest_and_offsets':sum(a['bytes'] for a in af),
            'source_archives':len(af),'pairs_examined':sum(len(v['options']) for v in results.values()),'tasks_evidence_strictly_changed':sum(v['changed'] for v in results.values()),'tasks_with_any_pair_exclusive_witness':sum(any(x['pair_only_witnesses'] for x in v['options']) for v in results.values()),'new_model_calls':0,'queries_decoded':0,'scores_decoded':0}
    saved('sources.json',{'roles':roles,'archives':af},verify);saved('selection.json',{'tasks':results,'summary':counts},verify)
    saved('delivery.lock.json',{'files':{n:h((HERE/n).read_bytes()) for n in ('plan.lock.json','sources.json','selection.json')},'summary':counts},verify)
    print(counts,h((HERE/'delivery.lock.json').read_bytes()))
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=('freeze','run','verify'));mode=ap.parse_args().mode
    if mode=='freeze':freeze();print(h((HERE/'plan.lock.json').read_bytes()))
    else:run(mode=='verify')
