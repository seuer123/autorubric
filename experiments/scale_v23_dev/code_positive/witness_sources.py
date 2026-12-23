"""Bounded published object authentication. Read old traces as data only; never import archived project code."""
from concurrent.futures import ThreadPoolExecutor
import json,re,subprocess,sys
from pathlib import Path
from scan import HERE,EXP,WORK,read,sha,command
from bind import TASK,STORE
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
CACHE=WORK/'v23-code-positive-public'
MAX=4*1024*1024
def fetch(args):
    tag,url,limit,h=args
    target=CACHE/tag
    assert urlsplit(url).hostname in ('raw.githubusercontent.com','swe-bench-submissions.s3.amazonaws.com')
    if not target.exists():
        r=subprocess.run(['curl','--silent','--show-error','--fail','--proxy','http://127.0.0.1:1082','--connect-timeout','9','--max-time','25','--max-filesize',str(limit),url],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if r.returncode:raise RuntimeError(f'{tag} static download failed {r.returncode}')
        assert len(r.stdout)<=limit and (not h or sha(r.stdout)==h);target.write_bytes(r.stdout)
    b=target.read_bytes();assert len(b)<=limit and (not h or sha(b)==h)
    return {'tag':tag,'url':url,'bytes':len(b),'sha256':sha(b)}
def sources():
    rs=[]
    for task,role in [(TASK,'S1'),(TASK,'S2'),(TASK,'Q1'),('matplotlib__matplotlib-22871','Q2')]:
        d=read(WORK/'formal-code-visible-cache'/task/(role+'.json'))
        rs.append((task+'-'+role+'.json',d['source_url'],d['source_bytes'],d['native_sha256']))
    rs.append(('xarray_assertions.py.txt','https://raw.githubusercontent.com/pydata/xarray/a64cf2d5476e7bbda099b34c40b7be1880dbd39a/xarray/testing.py',170000,None))
    rs.append(('xarray_dataset.py.txt','https://raw.githubusercontent.com/pydata/xarray/a64cf2d5476e7bbda099b34c40b7be1880dbd39a/xarray/core/dataset.py',520000,None))
    assert sum(r[2] for r in rs)<=MAX
    return rs
def prove(acquire=False):
    CACHE.mkdir(exist_ok=True)
    rs=sources()
    if acquire:
        with ThreadPoolExecutor(max_workers=5) as ex:list(ex.map(fetch,rs))
    entries=[fetch(r) if (CACHE/r[0]).exists() else None for r in rs]
    assert all(entries)
    sys.path.insert(0,str(EXP/'formal_v1/coding'))
    from cache_sources import Document,events,public_event
    for (name,_,__,___),hit in zip(rs[:4],entries):
        task,role=name.removesuffix('.json').rsplit('-',1)
        raw=(CACHE/name).read_bytes();doc=Document(raw);root=doc.fields();info=doc.fields(root['info'][0]);left,right=root['messages'];original,_,unknown=events(json.loads(raw[left:right]));assert not unknown
        d=read(WORK/'formal-code-visible-cache'/task/(role+'.json'))
        assert [public_event(e,i) for i,e in enumerate(original)]==d['events']
        assert doc.scalar(info['submission'])==d['submitted_patch']
        hit['all_native_events_match']=len(original)
    # Parse only static public helper source. Never import or invoke xarray.
    import ast
    helper=(CACHE/rs[4][0]).read_text()
    fn=next(n for n in ast.parse(helper).body if isinstance(n,ast.FunctionDef) and n.name=='assert_identical')
    lines=[(i,line.strip()) for i,line in enumerate(helper.splitlines(),1) if fn.lineno<=i<=fn.end_lineno and ('identical(' in line or 'Dataset' in line or 'type(' in line)]
    entries[4]['assert_identical_line_interval']=[fn.lineno,fn.end_lineno]; entries[4]['relevant_source_lines']=lines
    dataset=(CACHE/rs[5][0]).read_text(); tree=ast.parse(dataset);cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Dataset'); fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='identical');entries[5]['dataset_identical_lines']=[fn.lineno,fn.end_lineno];entries[5]['identical_documentation']=ast.get_docstring(fn)
    return entries
if __name__=='__main__':
    rows=prove('--acquire' in sys.argv);(HERE/'source_receipts.json').write_text(json.dumps(rows,indent=2)+'\n');print([(r['tag'],r['bytes']) for r in rows],rows[-1].get('relevant_source_lines'))
