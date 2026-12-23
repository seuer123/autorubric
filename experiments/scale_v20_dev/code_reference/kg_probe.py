from examine import rows,ranged,raw_obj
from survey import *
from concurrent.futures import ThreadPoolExecutor
import re
def main():
    t='sympy__sympy-11897';p=rows[0]['objects'][0]
    offsets=[int(f*(p['size']-65536)) for f in (0,.25,.5,.75,1)]
    with ThreadPoolExecutor(max_workers=8) as ex:
        trx=ex.submit(raw_obj,rows[1]['objects'][0])
        outs={o['key'].split('/')[-1]:ex.submit(raw_obj,o) for o in rows[2]['objects'] if o['key'].endswith(('report.json','patch.diff','test_output.txt'))}
        windows={off:ex.submit(ranged,p,off,off+65535) for off in offsets}
        for off,f in windows.items():
            try:
                data=f.result()
                print('window',off,[(m.start(),m.group(1).decode()) for m in re.finditer(rb'"instance_id"\s*:\s*"([^"\n]{3,90})"',data)][:2],flush=True)
            except Exception as e:print('range error',type(e).__name__,flush=True)
        data=trx.result();print('traj header classification',data[:42],'literal info key',b'"info"' in data,'diff markers',len(re.findall(rb'diff --git',data)),flush=True)
        x={k:f.result() for k,f in outs.items()};z=json.loads(x['report.json'])[t];print('target',z['resolved'],z['tests_status']['FAIL_TO_PASS'], 'patch bytes verbatim in traj', x['patch.diff'] in data)
        print('target lines',[(i,l.strip()) for i,l in enumerate(x['test_output.txt'].splitlines(),1) if re.fullmatch(rb'test_latex_Piecewise\s+(ok|F)',l.strip())])
if __name__=='__main__': main()
