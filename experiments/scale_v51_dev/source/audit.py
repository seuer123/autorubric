"""Read-only metadata census: fixed Git tree, five safe task titles and writer fields."""
from collections import Counter, defaultdict
import ast
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import sys
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent
REPO='brianna-rose05/crm-agent-bench'
REV='727af961f39573ce8999cdb843e61a9b507b4f15'
BATCHES={'cheap-models','cheap-multiturn','haiku-full','haiku-multiturn','top-models','level2-extra','level3-final','level4','level5'}
FOCUS={19:'level2-extra',21:'level2-extra',25:'level2-extra',26:'level2-extra',42:'level4'}

def dump(value):return (json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode()
def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'metadata-audit'}),timeout=20) as f:return f.read()
def api(path):return json.loads(fetch('https://api.github.com/repos/'+REPO+'/'+path))
def gitblob(data):return sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()

def collect():
    root=api('git/commits/'+REV)['tree']['sha']
    tree=api('git/trees/'+root+'?recursive=1');assert not tree['truncated'] and tree['sha']==root
    objects={r['path']:r for r in tree['tree'] if r['type']=='blob'}
    by_scope=[]
    for path,o in sorted(objects.items()):
        m=re.fullmatch(r'results/([^/]+)/transcripts/([^/]+?)__task(\d+)__run(\d+)\.json',path)
        if m and m[1] in BATCHES:
            by_scope.append({'batch':m[1],'model':m[2],'task':int(m[3]),'run':int(m[4]),'blob':o['sha'],'bytes':o['size'],'path':path})
    code={}
    for name in ('tasks.py','long_tasks.py','run_bench.py','README.md'):
        data=fetch(f'https://raw.githubusercontent.com/{REPO}/{REV}/{name}')
        assert gitblob(data)==objects[name]['sha']
        code[name]=data
    titles={}
    for name in ('tasks.py','long_tasks.py'):
        for node in ast.walk(ast.parse(code[name])):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='Task' and len(node.args)>=3:
                a=node.args[:3]
                if all(isinstance(x,ast.Constant) for x in a) and a[0].value in FOCUS:
                    titles[str(a[0].value)]={'title':a[2].value,'category':a[1].value,'line':node.lineno,'source':name}
    writer=code['run_bench.py'].decode().splitlines()
    assert 'task.category == "long_job" else {}' in writer[334] and 'if task.faults:' in writer[335]
    assert all(word in '\n'.join(writer[338:341]) for word in ['"row"','"messages"','"tool_calls"','"final_reply"'])
    assert set(titles)==set(map(str,FOCUS))
    return {'repo':REPO,'revision':REV,'root_tree':root,'tree_nontruncated':True,'pinned_sources':{n:{'git_blob':objects[n]['sha'],'sha256':sha256(v).hexdigest()} for n,v in code.items()},'titles':titles,'role_index':by_scope}

def summarize(meta):
    rows=meta['role_index']; assert len(set(r['path'] for r in rows))==len(rows) and all(r['bytes']>0 for r in rows)
    tasks=sorted(set(r['task'] for r in rows))
    models=sorted(set(r['model'] for r in rows));providers=sorted({m.split('_')[0] for m in models})
    task_models={t:set(r['model'] for r in rows if r['task']==t) for t in tasks}
    candidates={}
    for t,batch in FOCUS.items():
        pool=[r for r in rows if r['task']==t and r['batch']==batch]
        assert len(set(r['blob'] for r in pool))==len(pool)
        counts=Counter(r['model'] for r in pool)
        assert set(counts)==set(models)
        candidates[str(t)]={**meta['titles'][str(t)],'batch':batch,'distinct_nonempty_blobs':len(pool),'model_run_counts':dict(counts),'published_snapshot_contract':'before and after' if t==42 else 'not written for normal multi_turn','named_trials':sorted({r['run'] for r in pool})}
    assert len(rows)==875 and tasks==list(range(1,51)) and all(len(m)==5 for m in task_models.values())
    return {'population':{'published_nonpilot_transcript_files':len(rows),'distinct_numeric_task_ids':len(tasks),'ids_with_five_named_models':sum(len(m)==5 for m in task_models.values()),'models':models,'provider_families':providers,'distinct_providers':len(providers),'unique_source_blobs':len(set(r['blob'] for r in rows))},'shortlist_metadata_only':candidates,'admitted_formal_tasks':0}

def main():
    path=HERE/'metadata.json'; output=HERE/'capacity.json'
    if '--fetch' in sys.argv:
        loaded=collect()
        if path.exists():assert dump(loaded)==path.read_bytes()
        else:path.write_bytes(dump(loaded))
    summary=summarize(json.loads(path.read_bytes()))
    if output.exists():assert output.read_bytes()==dump(summary)
    else:output.write_bytes(dump(summary))
    print(json.dumps({'population':summary['population'],'shortlist':list(summary['shortlist_metadata_only'])},ensure_ascii=False))
if __name__=='__main__':main()
