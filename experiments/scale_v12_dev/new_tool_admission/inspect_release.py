"""Hash pinned source bytes and compare directory/split affiliation. No task gold or metric field is decoded."""
import hashlib,json
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request
from case_probe import HERE,S,T,h,section
rawroot=f'https://raw.githubusercontent.com/microsoft/STATE-Bench/{S}/'
prefix='state_bench/domains/customer_support/'
def get(url):
    with urlopen(Request(url,headers={'User-Agent':'customer support metadata audit'}),timeout=35) as fp:
        body=fp.read(4_000_001)
    assert len(body)<4_000_001
    return body
def gh_sha(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest()
def main():
    tree_url='https://api.github.com/repos/microsoft/STATE-Bench/git/trees/'+S+'?recursive=1'
    tree=json.loads(get(tree_url));assert tree['sha']==S and not tree['truncated']
    paths={e['path']:e['sha'] for e in tree['tree']}
    cat=json.loads((HERE/'state_metadata.json').read_text())
    urls={'split':rawroot+prefix+'splits/train_test.json','customer_environment':rawroot+prefix+'environment.py','customer_calculation_policy':rawroot+prefix+'policies.py','fixture_sample':rawroot+prefix+'task_envs/'+T+'.json','sample_task_header_only':rawroot+prefix+'tasks/'+T+'.json','user_simulator_rules':rawroot+prefix+'prompts/user_sim_base.md','agent_policy_config':rawroot+prefix+'config.py','public_tools':rawroot+prefix+'tools.py','schema':rawroot+'state_bench/schemas.py','runner':rawroot+'state_bench/scripts/run_batch.py','env_loader':rawroot+'state_bench/env_loader.py','agent_submission_48':'https://github.com/user-attachments/files/30870951/SUBMISSION_ISSUE.md','agent_submission_51':'https://github.com/user-attachments/files/31454603/final_run_manifest.md','harness_51':'https://github.com/user-attachments/files/31454599/harness_integrity.md','resolve_card':'https://huggingface.co/datasets/Hubble42/ResolveBench/raw/6e8f58fd29aa794d8b8eb9e3e01ffe44b48f4b0e/README.md','resolve_lfs':'https://huggingface.co/api/datasets/Hubble42/ResolveBench/tree/6e8f58fd29aa794d8b8eb9e3e01ffe44b48f4b0e?expand=true'}
    with ThreadPoolExecutor(max_workers=5) as p:docs=dict(zip(urls,p.map(get,urls.values())))
    res={}
    for k,b in docs.items():
        res[k]={'url':urls[k],'sha256':h(b),'bytes':len(b)}
        if urls[k].startswith(rawroot):
            oid=paths[urls[k].removeprefix(rawroot)];assert gh_sha(b)==oid;res[k]['git_blob']=oid
    ds=json.loads(docs['split'])['splits'];ids={r['task'] for r in cat['catalog']}
    assert ids==set(ds['test']) and ids.isdisjoint(ds['train'])
    train_stems={q.split('/')[-1][:-5] for q in paths if q.startswith('datasets/train_task_trajectories/customer_support/') and q.endswith('.json')}
    catalog={t:{typ:paths[prefix+typ+'/'+t+'.json'] for typ in ('tasks','task_envs')} for t in sorted(ids)}
    out={'revision':S,'accessed_sources':res,'identical_release_test_ids':len(ids),'task_ids_present_in_split_train':len(ids.intersection(ds['train'])),'same_filenames_in_bundled_training_trajectories':len(ids & train_stems),'bundled_training_task_filename_count':len(train_stems),'release_test_task_and_fixture_git_blob_pins':catalog,'resolve_publisher_digest':{x['path']:{'bytes':x['size'],'sha256':x['lfs']['oid']} for x in json.loads(docs['resolve_lfs']) if 'lfs' in x},'sample_source_input_fixture_top_level_fields':list(json.loads(docs['fixture_sample']))}
    header=docs['sample_task_header_only']
    out['sample_task_public_identity_header']={k:json.loads(section(header,k)) for k in ['task_id','task_env_path']}
    assert out['sample_task_public_identity_header']=={'task_id':T,'task_env_path':prefix+'task_envs/'+T+'.json'}
    (HERE/'release_sources.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
