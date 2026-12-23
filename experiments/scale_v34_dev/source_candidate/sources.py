"""Rebuild static official tree and access evidence. No conversation or judgment is fetched."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib,json,urllib.request,urllib.error
HERE=Path(__file__).resolve().parent
repos={'Apple_ToolSandbox':('apple-aiml-research/ToolSandbox','c8571d7854316d2e1c5f288e59fe1e34e53f6dd1'),'Microsoft_ToolTalk':('microsoft/ToolTalk','e05f4ce6132c80ed33392b81535b077d56ab28fd'),'Apple_MMToolSandbox':('apple-aiml-research/ml-mmtoolsandbox','6397aba7b6ba90114c6cdc38a183128a606ecf45')}
def digest(b):return hashlib.sha256(b).hexdigest()
def fetch(u):return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'v34-public-catalog'}),timeout=16).read()
def node(kv):
    k,(repo,rev)=kv;u=f'https://api.github.com/repos/{repo}/git/trees/{rev}?recursive=1'
    b=fetch(u);d=json.loads(b);assert not d['truncated']
    files=[x['path'] for x in d['tree'] if x['type']=='blob']
    return k,dict(url=u,commit=rev,tree_bytes_sha256=digest(b),file_count=len(files),cleaned_native_trace_paths=[x for x in files if x.endswith(('/execution_context.json','/conversation.json','/result_summary.json')) or '/predictions/' in x],has_tracked_data_directory=any(x.startswith('data/') for x in files),data_subdirectories=sorted({x.split('/')[1] for x in files if x.startswith('data/')}))
def hf(k,repo,rev):
    u=f'https://huggingface.co/api/datasets/{repo}/revision/{rev}'
    b=fetch(u);d=json.loads(b);assert d['sha']==rev
    return dict(url=u,revision=rev,gated=d['gated'],filenames=[f['rfilename'] for f in d['siblings']])
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=3) as ex:out=dict(ex.map(node,repos.items()))
    coll='CollovLabs/mm-toolsandbox-traces';rev='d2d9bf6c26fb16246992a65a78174fc8f1fdb943'
    out['Collov_MMToolSandbox']=hf('Collov',coll,rev)
    target=f'https://huggingface.co/datasets/{coll}/resolve/{rev}/index/runs.csv';r=urllib.request.Request(target,method='HEAD')
    try:
        with urllib.request.urlopen(r,timeout=12) as f:code=f.status
    except urllib.error.HTTPError as e:code=e.code
    out['Collov_MMToolSandbox']['anonymous_authored_runs_index']={'url':target,'head_status':code}
    cfg=json.loads((HERE/'prereg.json').read_bytes())
    out['TaleSuite']=hf('TaleSuite',cfg['source'],cfg['revision'])
    u=f"https://huggingface.co/api/datasets/{cfg['source']}/tree/{cfg['revision']}/data/alfworld?expand=true"
    item=json.loads(fetch(u))[0];assert item['lfs']['oid']==cfg['artifact_sha256_publisher'] and item['size']==cfg['artifact_bytes'];out['TaleSuite']['artifact']={'tree_url':u,'sha256':item['lfs']['oid'],'bytes':item['size']}
    path=HERE/'catalogue.json';b=(json.dumps(out,sort_keys=True,indent=2)+'\n').encode()
    if path.exists():assert path.read_bytes()==b
    else:path.write_bytes(b)
