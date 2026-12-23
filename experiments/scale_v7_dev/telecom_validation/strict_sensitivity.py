"""Add the stricter source-provenance-filtered R as a separately named exploratory analysis."""
import sys
import name_sensitivity as utility
from compare_transfer import MAT,RUN,REPO,load,sha,save,check_lock
ROOT=utility.NAMES
DEST=ROOT/'strict'
SOURCE=MAT/'reference_sensitivity/strict'
def freeze():
    f=SOURCE/'sensitivity.lock.json'
    assert sha(f)=='c40718ceeeade6be208f5291c40d52a0aa7a679e386501f23cfa74bba4f30224'
    save(ROOT/'strict_addendum.lock.json',{'files':{str(p.relative_to(REPO)):sha(p)for p in [f,ROOT/'plan.lock.json',RUN/'strict_sensitivity.py']},'selection':'Source authors delivered strict verification before forecast unblinding. Report their stricter source-identity and salutation-grammar filter as the main exploratory diagnostic, alongside the earlier broad filter at its separate path. Original formal read remains primary. No changes to method, forecasts, or primary analytic specification.'})
def run():
    check_lock(ROOT/'strict_addendum.lock.json',REPO)
    for name in ('reason_inputs.lock.json','manual_coding.json'):
        save(DEST/name,load(ROOT/name))
    for name in ('blind_reasons.json','reason_crosswalk.json'):
        save(DEST/name,load(ROOT/name))
    utility.NAMES=DEST;utility.FILTER=SOURCE
    utility.analyze_names()
if __name__=='__main__':
    if sys.argv[1:] == ['freeze']:freeze()
    else:run()
