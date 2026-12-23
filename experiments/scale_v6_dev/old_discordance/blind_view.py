from pathlib import Path
import sys,json
D=Path(__file__).resolve().parent
def load(n):
 rows=json.loads((D/'blind_manifest.json').read_text())['cases'];spec=rows[n-1];p=D/'blind_inputs'/(spec['blind']+'.json')
 import hashlib
 assert hashlib.sha256(p.read_bytes()).hexdigest()==spec['sha256']
 return spec['blind'],json.loads(p.read_text())
if __name__=='__main__':
 for n in map(int,sys.argv[1:]):
  bid,d=load(n);print('CASE',n)
  for e in d['events']:
   print(e['id'],e['role'],e.get('tool',''),e.get('text',''),e.get('arguments',''),str(e.get('result',''))[:90])
