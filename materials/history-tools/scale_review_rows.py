from pathlib import Path
import json,sys,os,re
b=Path('/Users/wangxiangyuan/Desktop/autorubric/experiments/scale_v1/tool')
tasks=json.loads((b/'development.json').read_text())
for t in tasks[int(sys.argv[1]):int(sys.argv[2])]:
 d=json.loads((b/'scoring'/f'{t}.json').read_text())
 for q in d['queries']:
  print('\n',t,q['trajectory_id'])
  for e in q['events']:
   if e.get('tool')=='think':continue
   s=e.get('text','').replace('\n',' ')
   if e['role']=='assistant' and e.get('tool'):s+=' CALL '+e['tool']+' '+json.dumps(e['arguments'],ensure_ascii=False,separators=(',',':'))[:340]
   if e['role']=='tool':
    a=e['result']
    if isinstance(a,dict):s=str({k:v for k,v in a.items() if k in ['reservation_id','status','cabin','order_id','exchange_price_difference','payment_history','ordering']})[:320]
    elif isinstance(a,list):s=(str(a)[:60]+" etc [n="+str(len(a))+"]")
    else:s=str(a)[:165]
   print(e['id'],e['role'][0],s[:int(sys.argv[3])])
