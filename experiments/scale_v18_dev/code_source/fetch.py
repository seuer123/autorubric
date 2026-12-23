"""Retrieve public objects for the three registered ordinary maths fixes, as bytes only."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json,sys,urllib.request,urllib.parse,xml.etree.ElementTree as ET,time
H=Path(__file__).resolve().parent;C=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v18-code-source');P=json.loads((H/'protocol.json').read_bytes())
S='https://swe-bench-submissions.s3.amazonaws.com/';ns='{http://s3.amazonaws.com/doc/2006-03-01/}'
def digest(b):return sha256(b).hexdigest()
def get(url,cache):
    if cache.exists():return cache.read_bytes()
    for attempt in range(2):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'public-artifact-audit'})
            with urllib.request.urlopen(req,timeout=30) as f:raw=f.read(32_000_001)
            if len(raw)>32_000_000:raise ValueError('single object limit')
            cache.parent.mkdir(parents=True,exist_ok=True);cache.write_bytes(raw);return raw
        except Exception:
            if attempt:raise
def collect(params):
    task,run,role=params;base=f'lite/{run}/{role}/{task}';pref=C/run/task/role;folder=pref/'objects'
    try:
        xml=get(S+'?'+urllib.parse.urlencode({'list-type':2,'prefix':base,'max-keys':25}),pref/'listing.xml')
        root=ET.fromstring(xml);assert root.findtext(ns+'IsTruncated')=='false'
        parts=[]
        for rec in root.findall(ns+'Contents'):
            key=rec.findtext(ns+'Key');file=key.rsplit('/',1)[-1];size=int(rec.findtext(ns+'Size'))
            if size>32_000_000:continue
            if role=='trajs' and not file.endswith(('.traj','.json','.patch','.pred')):continue
            if role=='logs' and file not in ['patch.diff','report.json','test_output.txt'] and not file.endswith('.eval.log'):continue
            if not (key.startswith(base+'/') or key.startswith(base+'.')):continue
            try:
                blob=get(S+urllib.parse.quote(key,safe='/'),folder/file);assert len(blob)==size
                parts.append({'key':key,'file':file,'size':len(blob),'sha256':digest(blob),'etag':rec.findtext(ns+'ETag')})
            except Exception as e:parts.append({'key':key,'error':type(e).__name__})
        return {'task':task,'run':run,'role':role,'objects':parts,'index_sha256':digest(xml)}
    except Exception as e:return {'task':task,'run':run,'role':role,'error':type(e).__name__}
def main():
    plan=[(t,r,k) for t in P['cases'] for r in P['runs'] for k in ['trajs','logs']]
    with ThreadPoolExecutor(max_workers=12) as ex:rows=list(ex.map(collect,plan))
    dest=H/'sources.json';dest.write_text(json.dumps({'preselection_sha256':digest((H/'protocol.json').read_bytes()),'rows':rows},indent=2)+'\n')
    print([(r['task'].split('-')[-1],r['run'][:8],r['role'],[x.get('file',x.get('error')) for x in r.get('objects',[])],r.get('error')) for r in rows])
if __name__=='__main__':main()
