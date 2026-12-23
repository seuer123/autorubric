"""Verify actual requests and responses for the post-hoc replication, then lock outputs."""
from follow import *
from materials import write,rows
from collections import Counter
def const(name,rr):
 dest=ROOT/name
 if dest.exists():assert rows(dest)==[{k:str(v) for k,v in r.items()} for r in rr]
 else:write(dest,rr)
def check():
 check_start()
 for p in ['follow.lock']:
  for ln in (ROOT/p).read_text().splitlines():
   h,nm=ln.split()
   assert sha((ROOT/nm).read_bytes())==h
def extract(s,b):
 text,schema=packet(s,b);data=json.loads(text.split(BOUNDARY,1)[1]);assert set(data)==set(B[b])
 for k,row in data.items():
  if s in ['fresh','masked']:
   assert set(row)=={'task','attempts','draft','guesses','feedback'}
   assert row['draft']==stages.getchecks('D',BATCH_OF[k],k)
   idx=stages.sets(BATCH_OF[k])[k]['D'];hist=load('history')[k]
   assert row['attempts']==[hist['samples'][i] for i in idx] and len(idx)==5
   assert row['guesses']==output('genD',BATCH_OF[k])[k]['guesses']
   expected=''.join(load('history_labels')[k][i] for i in idx)
   assert row['feedback']==(expected if s=='fresh' else '?????')
  else:
   q=load('queries')[k]
   assert set(row)=={'task','execution','checklist'}
   assert row['execution']==q['obs'] and row['task']==q['goal']
   assert row['checklist']==checks(ASSIGN[s],b,k)
 prompt=POST/'attempts'/s/b
 req=read(prompt/'request.json');sign=sha(dump([text,schema,MODEL]))
 assert req=={'prompt':text,'digest':sign,'schema':schema,'model':MODEL}
 obj=read(POST/'responses'/s/(b+'.json'));assert obj['digest']==sign and obj['sha']==sha(text) and obj['model']==MODEL
 assert valid(obj['data'],schema)
 attempts=sorted(prompt.glob('??.json'))
 assert len(attempts)==obj['attempt'] and attempts
 calls=[]
 for ix,p in enumerate(attempts,1):
  x=read(p);u=x.get('usage') or {}
  assert x['requested_model']==MODEL and x['effort']=='medium' and x['sha']==sha(text)
  try:decoded=json.loads(x['raw']) if x['status']=='ok' else None
  except ValueError:decoded=None
  ok=valid(decoded,schema)
  assert bool(ok)==(ix==len(attempts))
  if ok:assert x['code']==0 and not x['tools'] and u and u==obj['usage'] and decoded==obj['data']
  calls.append(dict(stage=s,batch=b,attempt=ix,valid=int(ok),records=len(B[b]),prompt_chars=len(text),model=MODEL,effort=x['effort'],transport=x.get('transport','auto'),tools=len(x['tools']),metered=int(bool(u)),input=u.get('input_tokens',0),output=u.get('output_tokens',0),cached=u.get('cached_input_tokens',0),reasoning=u.get('reasoning_output_tokens',0),elapsed_s=x['seconds'],request_hash=sign,response_hash=sha(x['raw'])))
 return obj['data'],calls
def main():
 partial='--partial' in sys.argv
 check()
 responses={};calls=[];links=[]
 for s in TAGS:
  seen={}
  for b,ids in B.items():
   if partial and not (POST/'responses'/s/(b+'.json')).exists():continue
   obj,log=extract(s,b);calls+=log
   for k in ids:
    assert k not in seen;seen[k]=obj[k]
    links.append(dict(stage=s,batch=b,key=k,reply_hash=sha(dump(obj[k]))))
  print(s,len(seen))
  if not partial:assert len(seen)==321
  responses[s]=seen
 if partial:return
 assert len(links)==len(TAGS)*321
 assert {(p.parts[-3],p.parts[-2]) for p in POST.glob('attempts/*/*/request.json')}=={(s,b) for s in TAGS for b in B}
 assert len(calls)==len(list(POST.glob('attempts/*/*/??.json')))
 preds=[];rules=[]
 for b,ids in B.items():
  for k in ids:
   preds.append(dict(key=k,batch=b,**{s:int(responses[s][k]['passed']) for s in ASSIGN}))
   rules.append(dict(key=k,**{s:sha(dump(checks(ASSIGN[s],b,k))) for s in ASSIGN}))
 assert len(preds)==len(rules)==321
 for name,values in [('follow_predictions',preds),('follow_rules',rules),('follow_calls',calls),('follow_provenance',links)]:
  const(name+'.csv',values)
 locked={f:sha((ROOT/f).read_bytes()) for f in ['follow.lock','follow_predictions.csv','follow_rules.csv','follow_calls.csv','follow_provenance.csv','predictions.lock.json','rule_ids.csv']}
 path=ROOT/'follow_predictions.lock.json'
 if path.exists():assert read(path)==locked
 else:save(path,locked)
 print('supplemental predictions frozen',sha(dump(locked)),len(preds),len(calls),len(links))
if __name__=='__main__':main()
