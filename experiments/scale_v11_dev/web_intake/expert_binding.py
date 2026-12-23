"""Verify an opaque official annotation-file checksum and label-free run keys; never decode CSV values."""
from intake import *
def bind():
    verify('eligibility.lock.json');verify('source_plan.lock.json')
    org=EXP/'revalidation_20261117/new_task_audit'
    manifest=load(org/'source_manifest.json')
    origin,=[r for r in manifest['sources'] if r.get('saved_path')=='restricted_reference/arb_annotations.csv' and r.get('status')=='ok']
    ref=load(V6/'reference_keys.json')
    csvpath=org/origin['saved_path']
    with csvpath.open('rb') as f:
        raw=hashlib.file_digest(f,'sha256').hexdigest()
    assert raw==origin['sha256']==ref['official_source_sha256'] and sc.REV==origin['revision']==ref['dataset_revision']
    inventory=Counter()
    for row in load(org/'run_metadata_without_labels.json'):
        assert set(row)=={'benchmark','task_id','model_name','exp_name'}
        inventory[row['benchmark'],row['task_id'],row['model_name'],row['exp_name']]+=1
    accepted={r['task'] for r in load(HERE/'eligibility.json')['tasks'] if r['admitted']}
    def key(r):return ('webarena',r['task'],r['model'],r['exp_name'])
    columns=['benchmark','task_id','model_name','exp_name']
    bindings=[dict(zip(columns,key(r))) for r in load(HERE/'reference_keys.json')['records'] if r['role']=='Q1' and r['task'] in accepted]
    assert len(bindings)==7 and all(inventory[tuple(r[k] for k in columns)]==1 for r in bindings)
    result={'dataset_revision':sc.REV,'official_annotation_source_url':origin['url'],'official_csv_sha256':raw,'csv_relative_to_experiments':str(csvpath.relative_to(EXP)),
            'opaque_file_size_bytes':csvpath.stat().st_size,'local_file_present':True,'local_trajectory_files_present':True,
            'key_fields':columns,'admitted_q1_keys':bindings,'unique_label_free_catalog_keys':len(bindings),
            'annotation_values_decoded':0,'scope':'Key presence and file identity only; independent judge rows may be multiple and may disagree. Resolve after final predictions lock using unchanged v6 reference rules.'}
    save(HERE/'expert_source.json',result)
    lock('expert_source.lock.json',[HERE/'expert_binding.py',HERE/'expert_source.json',HERE/'eligibility.lock.json',HERE/'reference_keys.json',org/'run_metadata_without_labels.json',org/'source_manifest.json',V6/'reference_keys.json'])
if __name__=='__main__':bind();print(sha(HERE/'expert_source.lock.json'))
