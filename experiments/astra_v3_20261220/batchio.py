from inference import ROOT,PRIVATE,save,read,dump,sha,request,MODEL
from prompts import build
from pathlib import Path
import re,os,sys,time,json,datetime
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor,as_completed
@lru_cache(None)
def load(stem):return read(PRIVATE/(stem+'.json'))
BINS=read(ROOT/'batches.json')
def path(stage,batch):return PRIVATE/'results'/stage/(batch+'.json')
def output(stage,batch):
 p=path(stage,batch)
 if not p.exists():raise FileNotFoundError(p)
 return read(p)['data']
def valid(d,s):
 if s['type']=='object':
  if not isinstance(d,dict) or set(s['properties'])!=set(d):return False
  return all(valid(d[k],a) for k,a in s['properties'].items())
 if s['type']=='array':
  return isinstance(d,list) and s['minItems']<=len(d)<=s['maxItems'] and all(valid(e,s['items']) for e in d)
 if s['type']=='string':
  return isinstance(d,str) and d.strip() and (not s.get('pattern') or bool(re.fullmatch(s['pattern'],d))) and ('enum' not in s or d in s['enum'])
 if s['type']=='boolean':return isinstance(d,bool)
 if s['type']=='integer':return type(d)==int and s.get('minimum',-1)<=d<=s.get('maximum',9999)
 raise ValueError(s)
def packet(stage,b):
 ids=BINS[b]
 if stage=='map':
  h=load('history')
  x={k:{'task':h[k]['goal'],'attempts':h[k]['samples']} for k in ids}
  return build('map',h[ids[0]]['group'],load('policies')[h[ids[0]]['group']],x)
 from stages import pack
 return pack(stage,b,ids)
def run(stage,b,tries=2,model=MODEL):
 out=path(stage,b)
 text,schema=packet(stage,b)
 digest=sha(dump([text,schema,model]))
 if out.exists():
  obj=read(out);assert obj['digest']==digest and valid(obj['data'],schema), (stage,b)
  return 'kept'
 if os.getenv('DRY_RUN'):return [stage,b,len(text),len(dump(schema))]
 root=PRIVATE/'attempts'/stage/b;root.mkdir(parents=True,exist_ok=True)
 sp=root/'request.json'
 if sp.exists():assert read(sp)['digest']==digest
 else:save(sp,dict(digest=digest,prompt=text,schema=schema,model=model))
 for i in range(1,tries+1):
  rec=root/('%02d.json'%i)
  if rec.exists():z=read(rec)
  else:
   if (PRIVATE/'PAUSE').exists():return 'paused'
   z=request(text,schema,model,limit=640);save(rec,z)
  try:val=json.loads(z['raw']) if z['status']=='ok' else None
  except ValueError:val=None
  ok=valid(val,schema)
  if ok:
   save(out,dict(data=val,digest=digest,attempt=i,usage=z['usage'],model=model,sha=sha(text)))
   return ('ok',i,z['seconds'],z['usage'].get('input_tokens'),z['usage'].get('output_tokens'))
  errors=str(z['errors'])+' '+z.get('stderr','')
  print('nonresult',stage,b,i,z['status'],errors[-350:],flush=True)
  if any(word in errors.lower() for word in ('usage limit','rate limit','quota','billing','out of credits','usage_limit_reached','model is not supported','invalid schema','unsupported parameter')):
   (PRIVATE/'PAUSE').write_text(errors[-400:]);break
 return 'failed'
def runset(stages,bins=None,n=1,trials=2,model=MODEL):
 if bins is None:bins=list(BINS)
 jobs=[(s,b) for b in bins for s in stages if not path(s,b).exists()]
 print('start',datetime.datetime.now().isoformat(),len(jobs),'requests',stages,flush=True)
 with ThreadPoolExecutor(n) as pool:
  ff={pool.submit(run,s,b,trials,model):(s,b) for s,b in jobs}
  for f in as_completed(ff):
   print(datetime.datetime.now().isoformat(timespec='seconds'),*ff[f],f.result(),flush=True)
if __name__=='__main__':runset(sys.argv[1].split(','),sys.argv[2:] or None,int(os.environ.get('WORKERS',1)),int(os.environ.get('ATTEMPTS',2)))
