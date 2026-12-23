"""TheAgentCompany 1.0.0: inspect immutable Git *tree* objects only; no trace or result reader."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256,sha1
import json
from pathlib import Path
import re
from urllib.request import Request,urlopen
from urllib.parse import quote

H=Path(__file__).resolve().parent
ORG='TheAgentCompany'
EXP='experiments'; BEN='TheAgentCompany'
E='f9b1e9411fcb554e76509a0e1bc8fe7f8b0e69d6'
B='de36f6e74da992b18b877c437d936b7cb64a8105'
SUITE='1.0.0'
LABELS={'Google':'gemini-1.5-pro','Anthropic':'sonnet-20241022','Meta':'llama-3.3-70b','OpenAI':'gpt-4o-2024-08-06'}
SUBS={k:'20241217_OpenHands-0.14.2-'+v for k,v in LABELS.items()}
# Conservative, title-only entry points for general office/project tasks. No new bodies authorized.
FAMILIES={'admin','pm','ds','research','bm'}
OMIT=re.compile(r'bank|secur|password|token|credent|secret|exploit|attack|financ|reimburse|budget|credit|refund|payroll|billing|invoice|payee|balance-sheet|terminate|delete|remove|employee-info|hiring|layoff|medical|patient|compensation|account',re.I)
def digest(b):return sha256(b).hexdigest()
def blobsha(b,kind):return sha1(kind+b' '+str(len(b)).encode()+b'\0'+b).hexdigest()
def encode(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
def store(path,b):
 if path.exists():assert path.read_bytes()==b,path.name
 else:path.write_bytes(b)
def request(url):
 with urlopen(Request(url,headers={'User-Agent':'public-archive-metadata-audit'}),timeout=27) as r:return r.read()
def tree_sha(rows):
 return blobsha(b''.join(n['mode'].lstrip('0').encode()+b' '+n['path'].encode()+b'\0'+bytes.fromhex(n['sha']) for n in sorted(rows,key=lambda t:(t['path']+('/' if t['type']=='tree' else '')).encode())),b'tree')
def acquire():
 trees={};commits={}
 def gettree(repo,oid):
  if (repo,oid) in trees:return trees[repo,oid]
  url=f'https://api.github.com/repos/{ORG}/{repo}/git/trees/{oid}'
  obj=json.loads(request(url));assert not obj['truncated'] and obj['sha']==oid and tree_sha(obj['tree'])==oid
  rows=[{k:v for k,v in t.items() if k in ('path','type','mode','size','sha')} for t in obj['tree']]
  trees[repo,oid]=rows
  return rows
 def key(rows,name):
  x,=[v for v in rows if v['path']==name];return x['sha']
 for repo,rev in [(EXP,E),(BEN,B)]:
  url=f'https://api.github.com/repos/{ORG}/{repo}/git/commits/{rev}'
  raw=request(url);doc=json.loads(raw);assert doc['sha']==rev
  commits[repo]={'revision':rev,'root_git_tree':doc['tree']['sha'],'commit_metadata_sha256':digest(raw)}
 exp_root=gettree(EXP,commits[EXP]['root_git_tree']);broot=gettree(BEN,commits[BEN]['root_git_tree'])
 exp_ver=gettree(EXP,key(gettree(EXP,key(exp_root,'evaluation')),SUITE))
 ws=gettree(BEN,key(broot,'workspaces'));tasks=gettree(BEN,key(ws,'tasks'))
 def runs_model(k):
  d=gettree(EXP,key(exp_ver,SUBS[k]))
  for n in ['trajectories','results']:gettree(EXP,key(d,n))
 with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(runs_model,LABELS))
 # Root metadata records common setup files only. An ordinary title exemplar is inspected at filename level.
 dev=next(r for r in tasks if r['path']=='admin-arrange-meeting-rooms');gettree(BEN,dev['sha'])
 docs={}
 docpaths={EXP:['README.md'],BEN:['docs/EVALUATION.md','evaluation/run_eval.py']}
 for repo,names in docpaths.items():
  rev=commits[repo]['revision']
  for filename in names:
   parent=gettree(repo,commits[repo]['root_git_tree'])
   for node in filename.split('/')[:-1]:parent=gettree(repo,key(parent,node))
   oid=key(parent,filename.split('/')[-1]);url=f'https://raw.githubusercontent.com/{ORG}/{repo}/{rev}/{filename}'
   raw=request(url);assert blobsha(raw,b'blob')==oid
   docs[repo+'/'+filename]={'url':url,'bytes':len(raw),'git_blob':oid,'sha256':digest(raw)}
 return {'commits':commits,'publisher_artifacts':docs,'trees':[{'repo':repo,'oid':oid,'children':v} for (repo,oid),v in sorted(trees.items())]}

def summarize(data):
 tables={(t['repo'],t['oid']):t['children'] for t in data['trees']}
 assert all(tree_sha(rs)==oid for (_,oid),rs in tables.items())
 def descend(repo,*nodes):
  oid=data['commits'][repo]['root_git_tree']
  for component in nodes:
   feat,=[r for r in tables[repo,oid] if r['path']==component and r['type']=='tree'];oid=feat['sha']
  return tables[repo,oid]
 assert data['commits'][EXP]['revision']==E and data['commits'][BEN]['revision']==B
 tasks={n['path']:n['sha'] for n in descend(BEN,'workspaces','tasks') if n['type']=='tree'}
 docs=descend(BEN,'workspaces','tasks','admin-arrange-meeting-rooms')
 idx={};models={}
 for vendor,sub in SUBS.items():
  model={}
  for kind,prefix,end in [('trajectories','traj_','-image.json.gz'),('results','eval_','-image.json')]:
   entries=descend(EXP,'evaluation',SUITE,sub,kind)
   subset={n['path'][len(prefix):-len(end)]:n for n in entries if n['type']=='blob' and n['size']>0 and n['path'].startswith(prefix) and n['path'].endswith(end)}
   model[kind]=subset
  idx[vendor]=model
  models[vendor]={'submission':sub,'provider':vendor,'trace_count':len(model['trajectories']),'result_count':len(model['results']),
     'both_files_count':len(model['trajectories'].keys() & model['results'].keys()),
     'range_trace_bytes':[min(x['size'] for x in model['trajectories'].values()),max(x['size'] for x in model['trajectories'].values())]}
 totals=set.intersection(set(tasks),*(set(v[k]) for v in idx.values() for k in ('trajectories','results')))
 four={t for t in totals if len({v['trajectories'][t]['sha'] for v in idx.values()})==4}
 narrow={t for t in four if t.split('-',1)[0] in FAMILIES and not OMIT.search(t)}
 byprefix=Counter(t.split('-',1)[0] for t in four)
 indices=[]
 for t in sorted(totals):
  scope=t in narrow
  indices.append({'task_identifier_sha256':digest(t.encode()),'source_task_name':t if scope else None,
    'role_prefix':t.split('-',1)[0], 'included_in_office_name_screen':scope,'definition_tree':tasks[t],
    'four_distinct_trajectory_blobs':t in four,
    'models':{k:{'trace_blob':v['trajectories'][t]['sha'],'trace_bytes':v['trajectories'][t]['size'],
                 'separate_evaluation_blob':v['results'][t]['sha'],'separate_evaluation_bytes':v['results'][t]['size']} for k,v in idx.items()}})
 return {'source':'TheAgentCompany 1.0.0','commits':data['commits'],'submissions':models,'source_task_folders':len(tasks),
    'common_ids_with_all_eight_paths_and_definition':len(totals),'four_distinct_trace_blob_ids':len(four),
    'independent_true_final_states_verified':0,'prospective_tasks_enrolled':0,
    'role_prefix_counts':dict(sorted(byprefix.items())),'preliminary_office_title_screen_count':len(narrow),
    'office_title_screen_prefixes':sorted(FAMILIES),'office_title_screen_exclusion_pattern':OMIT.pattern,
    'one_office_task_directory_file_kinds_only':[v['path'] for v in docs if v['type']=='blob'],
    'all_case_documents_or_results_opened':0,'source_code_or_archived_commands_executed':0,
    'reference_scope':'Four nonempty outcome artifacts separately addressable per task. User-visible observations, deterministic versus model-assisted checkpoint coverage, same actual initial state, catalog identity, checkpoint contents and independence from existing development remain unverified.',
    'rows':indices}
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--fetch',action='store_true');args=a.parse_args();f=H/'tree_metadata.json.gz'
 if args.fetch:
  data=acquire();store(f,gzip.compress(encode(data),mtime=0))
 data=json.loads(gzip.decompress(f.read_bytes()));out=summarize(data)
 store(H/'capacity.json',encode(out))
 print({k:out[k] for k in ('source_task_folders','common_ids_with_all_eight_paths_and_definition','four_distinct_trace_blob_ids','preliminary_office_title_screen_count','one_office_task_directory_file_kinds_only','role_prefix_counts')})
