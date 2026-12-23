"""Unlabelled scoring packets and initial-state audit; no expert data read."""
import hashlib,json,pathlib,re
from urllib.parse import urlsplit
from freeze import ROOT,sha,write
def load(p):return json.loads(p.read_text())
def norm(text): return re.sub(r'\[\d+\]', '[]',text)
def atree(s):return norm(s['axtree']).splitlines()
def compact(task,steps):
    parts=[]; seen=set()
    for s in steps:
        i=s['num']; tree=s['axtree'].splitlines(); url=urlsplit(s['url']); action=str(s['action'])
        lines=[f'事件 {i} | 页面 {url.path}{("?" + url.query) if url.query else ""} | 动作 {action}']
        if s['last_action_error']:lines.append('上个动作错误 '+str(s['last_action_error']))
        bid=re.search(r"\(['\"](\d+)['\"]",action)
        if bid:lines.extend('动作对象 '+l.strip() for l in tree if '['+bid[1]+']' in l)
        if task.endswith('.24'):
            for n,l in enumerate(tree):
                if 'Review by' in l or 'Customer Reviews' in l or 'Reviews (' in l:
                    for x in tree[max(0,n-7):n+8]:
                        x=norm(x.strip()); key=(i,x)
                        if key not in seen:
                            lines.append(x);seen.add(key)
        else:
            for x in tree:
                if re.search(r'RootWebArea|\bFrom\b|\bTo\b|OSRM|Hobart|AMC|No results|could not find|route|distance|duration|time:|\d+\s*(?:h|min|km|mile)|directions|geocod',x,re.I):
                    x=norm(x.strip())
                    if x not in seen:
                        lines.append('新页面文本 '+x);seen.add(x)
        parts.extend(lines)
    return '\n'.join(parts)
def main():
    out=ROOT/'blind';out.mkdir(exist_ok=True)
    tasks=load(ROOT/'selection.json')['tasks']
    audit={}
    for task,roles in tasks.items():
        rows={}; firsts={}; 
        for role in roles:
            folder='support' if role.startswith('S') else 'query';d=load(ROOT/folder/f'{task}_{role}.json')
            steps=d['steps'];s=steps[0];url=urlsplit(s['url'])
            rows[role]={'goal':d['goal'],'seed':d['seed'],'host':url.hostname,'path_query_fragment':[url.path,url.query,url.fragment],'title':s['axtree'].splitlines()[0],'first_tree_no_ids_sha256':hashlib.sha256(norm(s['axtree']).encode()).hexdigest(),'step_count':len(steps),'contiguous': [x['num'] for x in steps]==list(range(len(steps))),'visible_projection_sha256':sha(ROOT/folder/f'{task}_{role}.json')};firsts[role]=set(atree(s))
            if role.startswith('Q'):
                f=out/f'{task}_{role}.txt'
                f.write_text('用户请求 '+d['goal'].strip()+'\n完整逐步观测另见 query/ 同名 JSON。以下列出全部动作和任务相关文本节选。\n'+compact(task,steps)+'\n')
        assert len({r['goal'] for r in rows.values()})==1 and len({str(r['path_query_fragment']) for r in rows.values()})==1 and len({r['seed'] for r in rows.values()})==1 and all(r['contiguous'] for r in rows.values())
        diffs=sorted(set.union(*firsts.values())-set.intersection(*firsts.values()))
        audit[task]={'rows':rows,'first_tree_unique_lines_differences_after_removing_dom_ids':diffs,'decision':'admitted as same observable task instance, not certified identical backend snapshot','evidence':'Same goal, seed, initial product path, product title, account greeting and review links; only differences in initial visible tree after node-ID normalization are navigation-cart item counts, irrelevant to this read-only question.' if task.endswith('.24') else 'Same goal, seed, initial map path/coordinates, map brand and full ID-normalized accessibility tree across all four models; different replica hosts possible. No proof of complete map backend equality.'}
    write(ROOT/'admission.json',audit)
if __name__=='__main__':main()
