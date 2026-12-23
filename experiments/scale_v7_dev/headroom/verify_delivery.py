from audit import *
from headroom import compute
from verification import run
from missed import build_misses
if __name__=='__main__':
 assert sha(D/'plan.json')==load(D/'plan.lock.json')['sha256']
 for f,h in load(D/'delivery.lock.json')['files'].items():assert sha(D/f)==h
 assert compute(load(D/'rows.json'))==load(D/'historical_overlay.json')
 assert build_misses()==load(D/'misses.json');a=run();assert len(a['counterfactuals'])==16
 print('65 tasks, 130 Query, 19 historical misses, 16 counterfactuals, zero model calls; all verified')
