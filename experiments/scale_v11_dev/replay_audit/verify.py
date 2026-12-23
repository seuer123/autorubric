from preflight import *
import compare_rows
import family_audit
def runall():
    verify(OUT/'audit_plan.lock.json',REPO);verify(OUT/'planned_join.lock.json',OUT)
    assert h(OUT/'family_audit.py')==read(OUT/'family_check_plan.lock.json')['file']
    compare_rows.main();family_audit.run()
    assert (OUT/'external_crosscheck.json').is_file()
    save('delivery.lock.json',{'files':{p.name:h(p) for p in sorted(OUT.iterdir()) if p.is_file() and p.name!='delivery.lock.json'},
        'predictions_sha256':h(NEW/'predictions.lock.json'),'published_analysis_sha256':h(NEW/'analysis.lock.json'),'scope':'Forty-seven previously published tasks, no new generations or model requests from the auditor.'})
    print(h(OUT/'delivery.lock.json'))
if __name__=='__main__':runall()
