"""Measured model usage. Stage totals count real calls only, including retries."""
from pathlib import Path
import csv,math,json
from collections import Counter
from analysis import readfile,writefile,ROOT
from decimal import Decimal as D
def main():
 m={t['stage']:t for t in readfile('usage.csv')}
 log=readfile('call_log.csv')
 assert len(log)==sum(int(v['calls']) for v in m.values())
 # The D steps run first in their respective families. The only permissible
 # reuse in this composite is calDx -> calD on a truly unchanged checklist.
 setup=['map','genD','revD','calD','calDx']
 for key in setup+['direct','secondDirect','secondD','pairD','genU']:
  if key!='calDx':assert int(m[key]['reused'])==0,(key,m[key]['reused'])
 for z in readfile('provenance.csv'):
  if z['stage']=='calDx' and z['origin'].startswith('reuse:'):assert z['origin']=='reuse:calD'
 def subtotal(name,stages):
  assert len(stages)==len(set(stages))
  selected=[r for r in log if r['stage'] in stages]
  out={k:sum(int(a[k]) for a in selected) for k in ['input','cached','output','reasoning','tools']}
  seconds=sum(D(r['elapsed_s']) for r in selected);calls=len(selected);retry=sum(int(r['valid'])==0 for r in selected)
  assert sum(int(m[key]['calls']) for key in stages)==calls
  assert all(val==sum(int(m[key][k]) for key in stages) for k,val in out.items())
  assert out['cached']<=out['input'] and out['reasoning']<=out['output']
  return dict(name=name,calls=calls,invalid=retry,unmetered=sum(1-int(a['metered']) for a in selected),**out,serial_s=str(seconds),stages='+'.join(stages))
 rows=[subtotal(k,[k]) for k in ['map','genD','revD','pairD','genU','direct','secondDirect','secondD']]
 rows.extend([subtotal('internal',['calD','calDx']),subtotal('prep',setup),subtotal('prep_plus_joint_assessment',setup+['secondD']),
             subtotal('study_all',sorted(m))])
 writefile('costs.csv',rows)
 for r in rows:print(r['name'],r['calls'],r['input'],r['output'],r['invalid'],r['unmetered'])
if __name__=='__main__':main()
