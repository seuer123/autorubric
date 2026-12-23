from common import *
from metrics import analyze
from extensions import extra
from case_facts import main as facts
def run(create=False):
    gate()
    assert h(OUT/'plan.lock.json')=='cec1e7fc1561297bbfbf0160195095ee97699237e4fed898c01ccaf1e54ac27d'
    lock(OUT/'plan.lock.json',REPO)
    lock(OUT/'code_before_predictions.lock.json',OUT)
    ext=read(OUT/'additional_reader_check.lock.json');assert h(OUT/ext['file'])==ext['sha256']
    t,r,v=analyze();extra(t,r,v);facts()
    files={p.name:h(p) for p in sorted(OUT.iterdir()) if p.is_file() and p.name!='delivery.lock.json'}
    tag={'files':files,'source_analysis_lock':h(RUN/'analysis.lock.json'),'source_predictions_lock':h(RUN/'predictions.lock.json')}
    save('delivery.lock.json',tag);return h(OUT/'delivery.lock.json')
if __name__=='__main__':print(run())
