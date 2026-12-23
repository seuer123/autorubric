"""Only historical endpoints. Query outcomes live in a separate scoring stage."""
import sys
from materials import ROOT,PRIVATE,V,T,RUNS,rows,save
from collections import defaultdict,Counter
def make():
 actual={};idx=defaultdict(list)
 for r in rows(RUNS/'index.csv'):
  if r['role']=='support' and r['domain']=='web':idx[r['task_id']].append(r)
 for r in rows(T/'web/samples.csv'):
  if r['role']!='support':continue
  j=idx[r['task_id']][int(r['sample'][1:])-1]
  assert (j['repeat']=='1')==(r['multi']=='1') and (j['alias']=='q35_35b')==(r['repeats']=='1')
  actual[j['id']]=r['result']
 for r in rows(T/'tau_outcomes.csv'):
  if r['role']=='support' and r['main']=='1':
   actual[r['job_id']]=r['outcome'] if r['normal_end']=='1' and r['transfer']=='0' else '?'
 nonempty={}
 for r in rows(V/'support_tests.csv'):
  actual[r['job']]=r['status'];nonempty[r['job']]=int(r['nonempty'])
 mapping={'pass':'1','fail':'0'}
 labels={}; submitted={}
 for x in rows(PRIVATE/'keys.csv'):
  jobs=x['jobs'].split('|')
  assert x['query'] not in actual and x['query'] not in jobs
  labels[x['key']]=''.join(mapping.get(actual[j],'?') for j in jobs)
  submitted[x['key']]=''.join(str(nonempty.get(j,1)) for j in jobs)
 assert len(labels)==321 and all(len(s)==9 for s in labels.values())
 save(PRIVATE/'history_labels.json',labels)
 save(PRIVATE/'submitted.json',submitted)
 print('historical signals',Counter(''.join(labels.values())))
if __name__=='__main__':make()
