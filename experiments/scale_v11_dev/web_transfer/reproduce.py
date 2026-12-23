"""Replay the fixed analysis with hash-independent ordering of JSON object keys."""
import json
from obtain import HERE,read
import report
import independent
import source_check
import seal_delivery

def equal_result(path,reconstructed):
    # The locked v6 expert() traverses eligible task keys as a set. Object key
    # ordering can differ across Python seeds, whereas arrays, numbers, IDs and
    # individual states must agree exactly. Never overwrite the recorded result.
    persisted=read(path)
    def canonical(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    if canonical(persisted)!=canonical(reconstructed):raise ValueError('Content mismatch at '+str(path))

def run():
    report.save=equal_result
    report.main()
    independent.run()
    source_check.run()
    seal_delivery.run()
if __name__=='__main__':run()
