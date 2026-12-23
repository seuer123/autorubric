from pathlib import Path
import json,sys
b=Path('/Users/wangxiangyuan/Desktop/autorubric/experiments/scale_v2_dev/materials')
for t in sys.argv[1:]:
 p=next((b/'scoring').glob('*-'+t+'.json'));d=json.loads(p.read_text())
 for q in d['queries']:
  print(p.stem,q['trajectory_id'])
  for e in q['events']:
   val=e.get('text','').replace('\n',' ')
   if e['role']=='assistant' and e.get('tool'):
    val+=' '+e['tool']+' '+(str(e['arguments'])[:200] if not e['tool'].startswith(('get_','find_','think')) else '')
   if e['role']=='tool':
    r=e['result']
    if isinstance(r,dict):val=str({k:v for k,v in r.items() if k in ['order_id','reservation_id','status','insurance','cabin','origin','destination','exchange_price_difference','payment_history','membership']})
    elif isinstance(r,list):val='list('+str(len(r))+')'
    else:val=str(r)
   print(e['id'],e['role'][0],val[:430])
