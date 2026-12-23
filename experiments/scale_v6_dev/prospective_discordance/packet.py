from pathlib import Path
import hashlib,json,sys
D=Path(__file__).resolve().parent
def load(n):
 row=json.loads((D/'blind_manifest.json').read_text())['rows'][n-1];p=D/'packets'/(row['blind']+'.json')
 assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256'];return row['blind'],json.loads(p.read_text())
if __name__=='__main__':
 for v in sys.argv[1:]:
  n=int(v);bid,d=load(n);print(n,bid,d['endpoint'])
  for e in d['events']:
   if e['role']=='tool':
    r=e['result'];print(e['id'],'return', (r if isinstance(r,str) else {k:r[k] for k in ('order_id','status','reservation_id','payment_history') if isinstance(r,dict) and k in r}))
   else:print(e['id'],e['role'],e.get('text','') if not e.get('tool') else '',e.get('tool',''),e.get('arguments','') if e.get('tool')!='think' else '')
