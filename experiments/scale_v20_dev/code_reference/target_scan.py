"""Scan only exact URLs for the three ordinary Lite instances; no other case or trajectory is read."""
from survey import *
from listing_probe import S3
from concurrent.futures import ThreadPoolExecutor
def check(pair):
    run,task=pair; target={'11897':'test_latex_Piecewise','11870':'test_sinc','12171':'test_Derivative'}[task.rsplit('-',1)[1]]
    url=f'{S3}lite/{urllib.parse.quote(run,safe="")}/logs/{task}/report.json'
    try:
        raw=read(url,400_000); report=json.loads(raw)[task]
        tests=report['tests_status']['FAIL_TO_PASS']
        passed=target in tests['success'];failed=target in tests['failure']; assert not(passed and failed)
        return {'run':run,'task':task,'url':url,'status':'target_pass' if passed else 'target_fail' if failed else 'not_reported','sha256':sha(raw),'resolved':report.get('resolved')}
    except Exception as e:return {'run':run,'task':task,'url':url,'status':type(e).__name__+str(getattr(e,'code',''))}
def main():
    jobs=[(r,t) for r in RUNS for t in TARGETS]
    with ThreadPoolExecutor(max_workers=18) as f:rows=list(f.map(check,jobs))
    (H/'target_scan.json').write_text(json.dumps(rows,indent=2)+'\n')
    print('passes',[(r['run'],r['task'],r['resolved']) for r in rows if r['status']=='target_pass'])
if __name__=='__main__':main()
