import sys
sys.dont_write_bytecode=True
from select_blind import HERE,load,sha,run
from reading import seal
from cases import build
from unblind import joined
from full_grid import summarize
if __name__=='__main__':
    for n,h in load(HERE/'delivery.lock.json')['files'].items():assert sha(HERE/n)==h,n
    run()
    assert load(HERE/'blind_readings.json')==build()
    seal()
    assert load(HERE/'results.json')==joined() and load(HERE/'full_grid.json')==summarize()
    assert len(joined()['records'])==6
    print('PASS: frozen extraction, 6 blind source readings and arm contrasts over all 72 endpoint cells.')
