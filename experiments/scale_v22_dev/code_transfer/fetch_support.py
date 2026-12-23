"""Reconstruct the two allowed public target histories using verified immutable byte ranges."""
import hashlib,json,subprocess,tempfile,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE=Path(__file__).resolve().parent
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v22-code-transfer')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def fetch():
    snap=json.loads((HERE.parents[1]/'scale_v19_dev/code_source/claim_scan.json').read_bytes())
    for r in snap['rows']:
        if r['task']!='sympy__sympy-11897':continue
        cache=CACHE/(r['run']+'.traj')
        if cache.exists() and sha(cache.read_bytes())==r['whole_sha256']:continue
        spool=CACHE/(r['run']+'-chunks');spool.mkdir(parents=True,exist_ok=True)
        original=cache.read_bytes() if cache.exists() else b''
        def get(s):
            begin,end=s['start'],s['stop']
            part=spool/str(begin)
            if not part.exists() and sha(original[begin:end+1])==s['sha256']:part.write_bytes(original[begin:end+1])
            if part.exists() and sha(part.read_bytes())==s['sha256']:return part
            for t in range(3):
                dest=spool/(str(begin)+'.tmp')
                u=s['object_url']+f'?audit_range={begin}-{end}'
                cp=subprocess.run(['curl','--proxy','http://127.0.0.1:1082','--range',f'{begin}-{end}','--header','If-Match: '+s['etag'],'--max-filesize',str(end-begin+1),'--max-time','25','-fLsS',u,'-o',str(dest)],capture_output=True)
                if cp.returncode==0 and dest.exists() and sha(dest.read_bytes())==s['sha256']:
                    dest.replace(part);return part
            raise RuntimeError('Missing verified range '+str(begin))
        with ThreadPoolExecutor(max_workers=10) as ex:parts=list(ex.map(get,r['interval_hashes']))
        data=b''.join(f.read_bytes() for f in parts);assert sha(data)==r['whole_sha256'];cache.write_bytes(data);print(r['run'],len(data),flush=True)
if __name__=='__main__':fetch()
