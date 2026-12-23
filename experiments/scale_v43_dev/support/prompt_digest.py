"""Compute exact joined-line digest for the 12 registered public task files, no other objects."""
from concurrent.futures import ThreadPoolExecutor
from project import HERE,registered,fetch,binding,immutable
from projection import sha,fmt
from verify import REG
import json

def render(t):
    case=json.loads((HERE/'cases'/(t['task']+'.json')).read_bytes());p=binding(t['task'],'prompt',t['prompt']);b=fetch(p);assert sha(b)==case['prompt_sha256']
    lines=[s.strip() for s in b.decode().splitlines() if s.strip()];assert [sha(s.encode()) for s in lines]==case['nonempty_public_line_sha256'];return t['task'],{'exact_git_blob':p['blob'],'bytes':len(b),'sha256':sha(b),'normalized_prompt_sha256':sha('\n'.join(lines).encode())}
if __name__=='__main__':
    tasks,mh=registered(REG)
    with ThreadPoolExecutor(max_workers=4) as pool:rows=dict(pool.map(render,tasks))
    immutable(HERE/'prompt_digests.json',fmt({'registration_sha256':REG,'method':'UTF-8, splitlines(), strip each line, drop empty lines, join with LF, no trailing LF','rows':rows}))
