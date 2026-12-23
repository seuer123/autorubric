from listing_probe import *
from concurrent.futures import ThreadPoolExecutor
import urllib.request,re
rows=json.loads((H/'kgcompass_listing.json').read_bytes())
def ranged(obj,start,end):
    url=S3+urllib.parse.quote(obj['key'],safe='/')+f'?audit_range={start}-{end}'
    req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}','If-Match':obj['etag'],'Accept-Encoding':'identity'})
    with urllib.request.urlopen(req,timeout=14) as res:
        assert res.status==206 and res.headers['Content-Range']==f"bytes {start}-{end}/{obj['size']}" and res.headers['ETag']==obj['etag'],(res.status,res.headers)
        b=res.read(end-start+2)
    assert len(b)==end-start+1
    return b
def raw_obj(obj):
    return ranged(obj,0,obj['size']-1)
def main():
    goal='sympy__sympy-11897'
    targets=[rows[1]['objects'][0]]+[o for o in rows[2]['objects'] if o['key'].endswith(('patch.diff','report.json','test_output.txt'))]
    with ThreadPoolExecutor(max_workers=4) as p:raw=dict(zip([o['key'].split('/')[-1] for o in targets],p.map(raw_obj,targets)))
    traj=json.loads(raw[targets[0]['key'].split('/')[-1]]);print('trajectory schema:',list(traj) if isinstance(traj,dict) else (type(traj),len(traj),[list(x) for x in traj[:1]]));print('info',list(traj.get('info',{})) if isinstance(traj,dict) else '')
    report=json.loads(raw['report.json'])[goal];print('pass',report['resolved'],report['tests_status']['FAIL_TO_PASS'])
    for n,l in enumerate(raw['test_output.txt'].splitlines(),1):
        if re.fullmatch(b'test_latex_Piecewise\s+(ok|F)',l.strip()):print(n,l)
    if isinstance(traj,dict):print('patch unescaped',len(str(traj.get('info',{}).get('submission',''))),sha(raw['patch.diff']))
if __name__=='__main__':main()
