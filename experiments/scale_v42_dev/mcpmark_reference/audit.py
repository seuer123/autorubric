"""Static provenance only. Fetches allowlisted implementation and public documentation; never task-record bodies."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
from pathlib import Path
from urllib.request import Request,urlopen
import gzip,json

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
OLD=EXP/'scale_v40_dev/source_gate'
E=EXP/'scale_v41_dev/exposure.lock.json'
EXPOSURE='1e5b4f6b112e2fbd304b4e0ec248aaf7d89721feea887e8829ef93817af9d3fd'
METALOCK='ad7304cdb1301fdf81146fde961a23e2fe47ba88bc8160c83654b97194a48ebb'
REPOS={'results':'eval-sys/mcpmark-experiments','benchmark':'eval-sys/mcpmark'}
REVS={'results':'b8a62a98cc3b596c9d2e8a7879478df37a582c46','benchmark':'cd45b7f57923b9b3985467f5139927575f83141c'}
ALLOW={'results':['verified/README.md','README.md'],'benchmark':['src/aggregators/aggregate_results.py','src/results_reporter.py','src/evaluator.py','src/base/task_manager.py','src/mcp_services/filesystem/filesystem_task_manager.py','src/mcp_services/notion/notion_task_manager.py','src/mcp_services/postgres/postgres_task_manager.py']}
def sha(b):return sha256(b).hexdigest()
def emit(f,obj):f.write_bytes((json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode())
def inventory():
 assert sha(E.read_bytes())==EXPOSURE and sha((OLD/'metadata.lock.json').read_bytes())==METALOCK
 files=json.loads((OLD/'metadata.lock.json').read_bytes())['files']
 trees={}
 for src in REPOS:
  p=OLD/(src+'_tree_metadata.json.gz');assert sha(p.read_bytes())==files[p.name]
  tr=json.loads(gzip.decompress(p.read_bytes())); assert tr['sha']==REVS[src] and not tr['truncated']
  trees[src]={v['path']:v for v in tr['tree'] if v['type']=='blob'}
 return trees
def fetch(src,path,entry):
 assert path in ALLOW[src]
 root=HERE/'public_code'/src/path; root.parent.mkdir(parents=True,exist_ok=True)
 url=f'https://raw.githubusercontent.com/{REPOS[src]}/{REVS[src]}/{path}'
 if root.exists(): b=root.read_bytes()
 else:
  with urlopen(Request(url,headers={'User-Agent':'MCPMark-static-scorer-provenance'}),timeout=25) as f:b=f.read(entry['size']+1)
 assert len(b)==entry['size'] and sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==entry['sha']
 if not root.exists():root.write_bytes(b)
 return {'source':src,'path':path,'bytes':len(b),'git_blob':entry['sha'],'sha256':sha(b),'url':url}
def run():
 trees=inventory(); entries=[(src,path,trees[src][path]) for src in ALLOW for path in ALLOW[src]]
 with ThreadPoolExecutor(max_workers=6) as pool:docs=list(pool.map(lambda a:fetch(*a),entries))
 emit(HERE/'documentation.lock.json',{'sources':docs,'code_execution':False})
if __name__=='__main__':run()
