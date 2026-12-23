"""Read official submission *status metadata* for three fixed ordinary SymPy issues."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json,urllib.request,urllib.parse,urllib.error,sys
H=Path(__file__).resolve().parent
EXP=H.parents[1]
OLD=EXP/'scale_v18_dev/code_source'
C=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v18-code-source')
P=json.loads((OLD/'protocol.json').read_bytes())
RUNS=[r['name'] for r in json.loads((C/'lite.json').read_bytes()) if r['type']=='dir']
TARGETS=P['cases']
REV=P['submission_repository'].split('@')[1]
BASE='https://raw.githubusercontent.com/SWE-bench/experiments/'+REV+'/evaluation/lite/'
def sha(x):return sha256(x).hexdigest()
def read(url,n):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'research-artifact-integrity'}),timeout=10) as res:
            raw=res.read(n+1)
        assert len(raw)<=n
        return raw
    except urllib.error.HTTPError:raise

def inspect(run):
    url=BASE+urllib.parse.quote(run,safe='')+'/results/results.json'
    row={'run':run,'url':url}
    try:
        raw=read(url,600_000);d=json.loads(raw)
        actual=d.get('resolved', d.get('resolved_ids'))
        if not isinstance(actual,list):return {**row,'status':'no resolved id list','keys':list(d)[:15]}
        return {**row,'status':'ok','source_sha256':sha(raw),'resolved_among_three':sorted(set(actual)&set(TARGETS))}
    except Exception as e:return {**row,'status':type(e).__name__+str(getattr(e,'code',''))}
def main():
    with ThreadPoolExecutor(max_workers=16) as pool:rows=list(pool.map(inspect,RUNS))
    blob={'revision':REV,'queries':TARGETS,'rows':rows}
    p=H/'survey.json';p.write_text(json.dumps(blob,indent=2)+'\n')
    print('indexed',len(rows),'ok',sum(r['status']=='ok' for r in rows),[(r['run'],r.get('resolved_among_three')) for r in rows if r.get('resolved_among_three')],flush=True)
if __name__=='__main__':main()
