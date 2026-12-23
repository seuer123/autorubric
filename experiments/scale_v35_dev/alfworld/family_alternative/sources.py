"""Verify official publication metadata and exact public reference links; read no rollout files."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen,Request
import hashlib,json,re
H=Path(__file__).resolve().parent
def fetch(url):
 req=Request(url,headers={'User-Agent':'public-source-manifest-check'});return urlopen(req,timeout=14).read()
def digest(b):return hashlib.sha256(b).hexdigest()
def write(p,data):
 b=(json.dumps(data,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
commit='bb7255e2daf1989069a186dad9e53f70680961db';rev='d84d6454fc5fcc337e2527533f484b79cf6f0872'
urls={'agent_tree':f'https://api.github.com/repos/hkust-nlp/AgentBoard/git/trees/{commit}?recursive=1','agent_readme':f'https://raw.githubusercontent.com/hkust-nlp/AgentBoard/{commit}/README.md','agent_issue':'https://api.github.com/repos/hkust-nlp/AgentBoard/issues/15/comments','matm_tree':f'https://huggingface.co/api/datasets/toeunkim/matm-trajectories/tree/{rev}/alfworld?expand=true','matm_card':f'https://huggingface.co/datasets/toeunkim/matm-trajectories/resolve/{rev}/README.md'}
with ThreadPoolExecutor(max_workers=5) as ex:raw=dict(zip(urls,ex.map(fetch,urls.values())))
tr=json.loads(raw['agent_tree']);assert not tr['truncated']
paths=[f['path'] for f in tr['tree'] if f['type']=='blob']
agent_read=raw['agent_readme'].decode(); comments=json.loads(raw['agent_issue'])
comment=next(c for c in comments if c['author_association'] in ('MEMBER','COLLABORATOR','OWNER') and "don't currently release" in c['body'])
w_links=sorted(set(re.findall(r'https://wandb\.ai/agentboard/[^)\s\">]+',agent_read)))
tr_m=json.loads(raw['matm_tree']);prec=next(r for r in tr_m if r['path']=='alfworld/population_runs.parquet')
assert prec['lfs']['oid']=='626e2e6351d763739b0e2695a1bc442e1c851c1153c44301017739e3bd1155aa'
out={'urls':urls,'source_content_sha256':{k:digest(v) for k,v in raw.items()},'agentboard':{'commit':commit,'tree_file_count':len(paths),'tree_truncated':False,'tracked_alfworld_json':sorted(p for p in paths if 'alfworld' in p.lower() and p.endswith(('.json','.jsonl','.parquet'))),'tracked_top_level_run_logs':[p for p in paths if p.startswith(('logs/','results/','outputs/'))],'official_author_response_url':comment['html_url'],'official_author_comment_date':comment['created_at'],'maintainer_said_complete_trajectories_not_released_as_data':True,'readme_wandb_links':w_links},'matm':{'commit':rev,'allowed_artifact_path':prec['path'],'artifact_bytes':prec['size'],'artifact_publisher_sha256':prec['lfs']['oid'],'prepopulation_and_other_domains_opened':False}}
write(H/'sources.json',out)
print('author comment',comment['html_url'],'panels',w_links)
