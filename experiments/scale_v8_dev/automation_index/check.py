"""Offline consistency audit of pinned configuration fields and tree object references."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json
H=Path(__file__).resolve().parent
def read(f):return json.loads((H/f).read_bytes())
def h(b):return hashlib.sha256(b).hexdigest()
def write(f,d):
    b=(json.dumps(d,indent=2,sort_keys=True)+'\n').encode();p=H/f
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
def main():
    configs=read('configs.json');r=read('receipts.json');s=read('tree_slots.json')['rows'];t=read('totals.json')
    ids=defaultdict(list);paths=set()
    for x in s:
        path=x['archive']+'/'+x['run']+'/'+x['task_id']+'.json';assert path not in paths;paths.add(path)
        assert x['archive'] in configs['conditions'] and x['task_id'].startswith('operations.') and len(x['git_blob_oid'])==40 and x['bytes']>0
        ids[x['task_id']].append(x)
    assert not any(u.split('?')[0].endswith(('.json','.parquet','.zip')) for u in r['url_receipts'])
    assert all(u.split('?')[0].endswith('/config.yaml') for u,x in r['url_receipts'].items() if x['type']=='run_config')
    assert all(x['run_folders']==0 for x in configs['judge_validation'].values())
    assert set(ids)=={x['task_id'] for x in t['tasks']}
    groups=defaultdict(int); models=set(); mids=defaultdict(set); oidpairs=Counter()
    for f in t['tasks']:
        rows=ids[f['task_id']];modelset={configs['conditions'][v['archive']]['fields']['agent.model'] for v in rows};models.update(modelset)
        roots=set(v['archive'] for v in rows); runlabels=set(v['run'] for v in rows); perroot=max(sum(x['archive']==a for x in rows) for a in roots)
        seeds={configs['conditions'][v['archive']]['fields']['automationbench.seed'] for v in rows}
        oids={v['lfs_sha256'] or v['git_blob_oid'] for v in rows}; unique=len(oids)
        assert f['conditions']==len(roots) and f['max_run_labels_within_one_condition']==perroot
        assert len(rows)==f['task_file_slots'] and len(seeds)==f['distinct_declared_environment_seed_values']
        assert unique==f['unique_content_identifiers_in_tree'] and len(runlabels)==f['distinct_run_labels_across_conditions']
        groups[(len(roots),len(runlabels),perroot,len(rows),len(seeds),len(modelset))]+=1;oidpairs[unique]+=1
        for m in modelset:mids[m].add(f['task_id'])
    assert len(ids)==t['task_identifiers'] and len(s)==t['object_slots'] and sorted(models)==t['solver_models']
    assert t['task_ids_at_least_6_condition_run_slots']==sum(len(v)>=6 for v in ids.values())
    assert len(models)==1 and t['strict_two_model_4S2Q_tasks']==0
    write('check.json',{'input_sha256':{f:h((H/f).read_bytes()) for f in ['configs.json','tree_slots.json','totals.json','receipts.json','protocol.json']},
        'unique_file_paths':len(paths),'task_count_by_solver':{k:len(v) for k,v in mids.items()},
        'histogram_keys':['conditions','different_run_labels','max_same_condition_trials','object_slots','different_config_environment_seeds','solver_models'],
        'coverage_histogram':[{'counts':list(k),'tasks':v} for k,v in sorted(groups.items())],
        'unique_git_object_fingerprints_count_to_tasks':dict(sorted(oidpairs.items())),'verified_tree_or_config_only_urls':len(r['url_receipts']),'passed':True})
    print('offline checked',len(ids),'tasks',len(paths),'paths',dict(groups))
if __name__=='__main__':main()
