"""Read only immutable tree metadata, title keys and catalogue identity columns; no task bodies."""
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,hashlib,re,csv,io
H=Path(__file__).resolve().parent;repo='wbsg-uni-mannheim/WebMall-Interfaces'
REV='152b7c78258fffffccea9b38ef9210e7bcd2dfcd';BASE='https://raw.githubusercontent.com/'+repo+'/'+REV+'/'
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()
def read_web(u):
 for n in range(3):
  try:
   with urlopen(Request(u,headers={'User-Agent':'source-identity-audit'}),timeout=16) as f:return f.read()
  except OSError:
   if n==2:raise
def save(name,data):
 p=H/name;b=(json.dumps(data,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b,p
 else:p.write_bytes(b)
if __name__=='__main__':
 url='https://api.github.com/repos/'+repo+'/git/trees/'+REV+'?recursive=1';raw=read_web(url);tr=json.loads(raw);assert not tr['truncated']
 files={x['path']:{'git_blob':x['sha'],'bytes':x['size']} for x in tr['tree'] if x['type']=='blob'}
 paths={p:x for p,x in files.items() if p.startswith('results/') and not any(t in p for t in ('demo-logs','/html_agent/','.DS_Store'))}
 save('tree.json',{'source_url':url,'revision':REV,'tree_sha256':sha(raw),'paths':paths,'tree_file_count':len(files),'task_paths':{p:x for p,x in files.items() if p.startswith('task_sets/')}})
 print('mcp',[p for p in paths if p.startswith('results/mcp/')]);print('nlweb',[p for p in paths if p.startswith('results/nlweb/')])
 print('csv cols only',next(csv.reader(io.StringIO(read_web(BASE+'results/all_results.csv').decode('utf-8-sig')))))
