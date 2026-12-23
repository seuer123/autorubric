"""Read primary metadata/documents only. No archive, row, scenario, result, fixture or model call."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,urlopen
import argparse,hashlib,json,re
HERE=Path(__file__).resolve().parent
E='ccd4c607cb708b4bb9e043bdc63a9013df35a9bc';J='699dfb85d7d29ffbcadfa1bbee160443d98d078b';OLD='eb922f20204e3ed2e639699c87c6844f294d48e2';R='bf4b5aa533144bd535edf3de7d53cadd003fe9b2'
URL={'exgentic_card':f'https://huggingface.co/datasets/Exgentic/agent-llm-traces-v2/raw/{E}/README.md','exgentic_features':'https://datasets-server.huggingface.co/info?dataset=Exgentic%2Fagent-llm-traces-v2','exgentic_full_features':'https://datasets-server.huggingface.co/info?dataset=Exgentic%2Ftraces-v2','exgentic_result_features':'https://datasets-server.huggingface.co/info?dataset=Exgentic%2Fresults','japan_tree':f'https://api.github.com/repos/sbintuitions/j-tau-bench/git/trees/{J}?recursive=1','sierra_tree':f'https://api.github.com/repos/sierra-research/tau2-bench/git/trees/{OLD}?recursive=1','japan_releases':'https://api.github.com/repos/sbintuitions/j-tau-bench/releases?per_page=100','retail3i_file_index':f'https://huggingface.co/api/datasets/Ziyiii0-0/Retail-3I/revision/{R}'}

def enc(x):return (json.dumps(x,indent=2,sort_keys=True)+'\n').encode()
def fetch(k):
    with urlopen(Request(URL[k],headers={'User-Agent':'passive-source-metadata-audit'}),timeout=12) as r:return k,r.read()
def audit():
    with ThreadPoolExecutor(max_workers=8) as pool:rs=dict(pool.map(fetch,URL))
    dd={k:json.loads(v) for k,v in rs.items() if k!='exgentic_card'};counts={};model_names={}
    for line in rs['exgentic_card'].decode().splitlines():
        m=re.match(r'\| tau2_(airline|retail) \| (\d+) \|.*? \| [^|]+ \| ([^|]+) \| Customer service',line)
        if m:counts[m[1]]=int(m[2]);model_names[m[1]]=[s.strip() for s in m[3].split(',')]
    defs=('japan_tree','sierra_tree');assert all(not dd[k]['truncated'] for k in defs);objects={k:{v['path']:v['sha'] for v in dd[k]['tree'] if v['type']=='blob'} for k in defs};jr=objects['japan_tree'];old=objects['sierra_tree'];runs={p:h for p,h in jr.items() if p.startswith('data/tau2/results/final/') and re.search(r'_(airline|retail)_.*trials\.json$',p)}
    jp=[h for p,h in jr.items() if ('airline_ja' in p or 'retail_ja' in p) and any(f'/{component}/' in '/'+p for component in ('results','simulations','trajectories','runs'))];fs=[f['rfilename'] for f in dd['retail3i_file_index']['siblings']];assert dd['retail3i_file_index']['sha']==R
    idlist={'session_id','run_id','config_path','task_id','task_index','scenario_id','instance_id','harness','models','benchmark','benchmark_subset','model','subset_name','agent'};features={k:sorted(idlist&set(dd[k]['dataset_info']['default']['features'])) for k in ('exgentic_features','exgentic_full_features','exgentic_result_features')}
    return {'urls':URL,'http_response_sha256':{k:hashlib.sha256(v).hexdigest() for k,v in rs.items()},'exgentic':{'named_models':model_names,'public_reported_session_counts':counts,'identity_feature_allowlist_projection':features,'canonical_model_session_to_original_new_task_join_verified':0},'japanese':{'ordinary_source_run_files':len(runs),'source_run_blobs':sorted(runs.values()),'already_present_as_sierra_blobs':sum(h in set(old.values()) for h in runs.values()),'same_original_path_and_blob':sum(old.get(p)==h for p,h in runs.items()),'named_ja_airline_retail_run_files':len(jp),'number_public_releases':len(dd['japan_releases']),'asset_counts_by_tag':{v['tag_name']:len(v['assets']) for v in dd['japan_releases']}},'retail3i':{'test_definitions':len([p for p in fs if p.startswith('test/') and p.endswith('_tasks.json')]),'training_trajectory_files':len([p for p in fs if p.startswith('train/trajectories/')]),'all_test_files':sorted(p for p in fs if p.startswith('test/'))},'formal_new_families_confirmed':0,'new_independent_multimodel_tasks_confirmed':0,'task_and_trajectory_bodies_or_label_values_read':0}

def verify(v):
    assert v['exgentic']['public_reported_session_counts']=={'airline':957,'retail':1848} and all(len(s)==5 for s in v['exgentic']['named_models'].values());j=v['japanese'];assert j['ordinary_source_run_files']==j['already_present_as_sierra_blobs']==8 and j['named_ja_airline_retail_run_files']==0 and not any(j['asset_counts_by_tag'].values());t=v['retail3i'];assert len(t['all_test_files'])==t['test_definitions']==t['training_trajectory_files']==4 and v['new_independent_multimodel_tasks_confirmed']==0
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--fetch',action='store_true');a=p.parse_args();f=HERE/'metadata.json'
    if a.fetch:
        d=audit();verify(d)
        if not f.exists():f.write_bytes(enc(d))
        else:assert d['exgentic']==json.loads(f.read_bytes())['exgentic'] and d['japanese']==json.loads(f.read_bytes())['japanese'] and d['retail3i']==json.loads(f.read_bytes())['retail3i']
    verify(json.loads(f.read_bytes()));print('2,805 documented τ² sessions; 8 duplicate original run blobs; 4 test definition files only; 0 new formal task families verified.')
