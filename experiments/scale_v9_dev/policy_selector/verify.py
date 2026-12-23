import sys
sys.dont_write_bytecode=True
from audit import HERE,load,h,run,txt
from controls import checks
if __name__=='__main__':
    locks=load(HERE/'delivery.lock.json')
    for name,checksum in locks['files'].items():assert h(HERE/name)==checksum,name
    rows,summary=run()
    assert (HERE/'audit_rows.json').read_text()==txt(rows)
    assert (HERE/'audit_summary.json').read_text()==txt(summary)
    assert load(HERE/'controls.json')==checks()
    print('PASS: 18 tasks; 504 actual pair scores; 3 coverage changes, 49 independently replayed citations, 25 controls.')
