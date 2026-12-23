import json,hashlib,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
B=HERE.parents[1]/'bfcl_batch'/'v2'
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
j=lambda p:json.loads(p.read_bytes())
LOCK='908127febacb2cf42f33073b29e247f57b159a9c3ee39f5fed30775265d9661f'
def allowed():
 l=B/'reference_last.lock.json';assert h(l)==LOCK
 m=j(l)
 assert m['available_tasks']==j(HERE/'reader_protocol.json')['allowed_task_ids']
 return m
def read(path):
 m=allowed()
 assert str(path) in m['files']
 assert h(B/path)==m['files'][str(path)]
 return j(B/path)
def episode(n):
 task='multi_turn_base_'+str(n) if not str(n).startswith('multi_turn_base_') else n
 assert task in allowed()['available_tasks']
 return read('query/'+task+'.json')
def summary(n):
 d=episode(n);print('\n###',n)
 for e in d['events']:
  kind=e['kind']
  if kind=='state':continue
  print(e['id'],kind,e.get('operation',''),end=' ')
  if kind in ('user','assistant'):print(e['text'])
  if kind=='call':print(e['args'])
  if kind=='tool':
   v=e['result'];s=str(v)
   if isinstance(v,dict):
    print('; '.join(k+'='+str(val)[:420] for k,val in v.items() if val not in ({},[]))[:1030])
   else: print(s[:950])
if __name__=='__main__':
 for i in sys.argv[1:]:summary(i)
