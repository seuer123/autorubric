"""Evaluate each distinct item once, caching at task + input + condition level.
The fixed blocks are coarsened only for sparse conditions with duplicate materials omitted.
No block ever contains the same task twice or two different groups of prompts.
"""
from batchio import BINS,PRIVATE,ROOT,sha,dump,read,save,path,load,valid,output,MODEL,run
from transport import request
import stages,datetime,json,os,sys,re,time,collections,math
from concurrent.futures import ThreadPoolExecutor,as_completed
def log(*a):print(datetime.datetime.now().isoformat(timespec='seconds'),*a,flush=True)
BOUNDARY='Independent problems as JSON data. Return one result for each key in this order.\n'
BATCH_OF={k:b for b,g in BINS.items() for k in g}
AREA={k:re.sub('[0-9]','',b) for k,b in BATCH_OF.items()}
GENERATE=['genD','genR','genC','genM','genS','genU']
REVISE=['revD','revR','revU']
CALIBRATE=['calD','calDx','calR','calRx']
JUDGE=['judgeD','judgeR','judgeC','judgeM','judgeS','judgeUx','judgeT','judgeDx','judgeRx']
def collection(s):
 return next(z for z in [GENERATE,REVISE,CALIBRATE,JUDGE] if s in z)
def decompose(stage,b):
 txt,sc=stages.pack(stage,b,BINS[b]);pre,part=txt.split(BOUNDARY,1)
 return pre+BOUNDARY,json.loads(part),sc['properties']
def prior(stage):
 z=collection(stage);return z[:z.index(stage)]
def keydigest(k,pre,item,schema,model):
 return sha(dump([k,pre,item,schema,model]))
def plan(stage,model):
 blocks={};templates={};todo=collections.defaultdict(list)
 for b in BINS:
  pre,items,sc=decompose(stage,b)
  group=AREA[BINS[b][0]]
  assert templates.setdefault(group,pre)==pre
  candidates={s:read(path(s,b)) for s in prior(stage)}
  for k,o in items.items():
   digest=keydigest(k,pre,o,sc[k],model)
   matches=[]
   # Match full per-case material and schema, never a prediction value.
   for s in prior(stage):
    u=candidates[s]
    if u['keys'][k]==digest:
     matches.append(s);break
   blocks[k]=dict(digest=digest,reuse=matches[0] if matches else '')
   if not matches:todo[group].append((k,o,sc[k]))
 chunks={}
 for group,entries in todo.items():
  # Dense conditions preserve original matched batches. Compact sparse conditions
  # deterministically in case order to avoid paying for mostly empty batches.
  whole=[b for b in BINS if AREA[BINS[b][0]]==group]
  maxn=max(len(BINS[b]) for b in whole)
  sparse=len(entries)<0.80*sum(len(BINS[b]) for b in whole)
  bybin=collections.defaultdict(list)
  for i,(k,o,sc) in enumerate(entries):
   name=group+'x%02d'%(i//maxn) if sparse else BATCH_OF[k]
   bybin[name].append((k,o,sc))
  for name,rr in bybin.items():
   txt=templates[group]+dump({k:o for k,o,_ in rr});sch=stages.obj({k:s for k,_,s in rr})
   chunks[name]=(txt,sch)
   for k,_,_ in rr:blocks[k]['block']=name
 assert len(blocks)==321
 return blocks,chunks
def infer(stage,name,text,schema,model,tries=3):
 out=PRIVATE/'responses'/stage/(name+'.json')
 digest=sha(dump([text,schema,model]))
 if out.exists():
  z=read(out);assert z['digest']==digest and valid(z['data'],schema)
  return z
 root=PRIVATE/'attempts'/stage/name;root.mkdir(parents=True,exist_ok=True)
 sp=root/'request.json'
 if sp.exists():assert read(sp)['digest']==digest
 else:save(sp,dict(digest=digest,prompt=text,schema=schema,model=model))
 for i in range(1,tries+1):
  rec=root/('%02d.json'%i)
  if rec.exists():z=read(rec)
  else:
   if (PRIVATE/'PAUSE').exists():raise RuntimeError('paused')
   z=request(text,schema,model,limit=700);save(rec,z)
  try:val=json.loads(z['raw']) if z['status']=='ok' else None
  except ValueError:val=None
  if valid(val,schema):
   obj=dict(digest=digest,data=val,attempt=i,usage=z['usage'],model=model,sha=sha(text))
   save(out,obj)
   log(stage,name,'ok',len(val),'attempt',i,z['seconds'],'tokens',z['usage'].get('input_tokens'),z['usage'].get('output_tokens'))
   return obj
  errors=str(z['errors'])+' '+z.get('stderr','')
  log(stage,name,'invalid',i,z['status'],errors[-260:])
  if any(word in errors.lower() for word in ('usage limit','rate limit','quota','billing','out of credits','usage_limit_reached','model is not supported','invalid schema','unsupported parameter')):
   (PRIVATE/'PAUSE').write_text(errors[-400:]);break
 raise RuntimeError('no valid result '+stage+' '+name)
def process(stage,n,model=MODEL,dry=False):
 blocks,chunks=plan(stage,model)
 log(stage,'batches',len(chunks),'new items',sum(not g['reuse'] for g in blocks.values()),'reused',sum(bool(g['reuse']) for g in blocks.values()),'chars',sum(len(z) for z,_ in chunks.values()))
 if dry:return
 save(PRIVATE/'plans'/(stage+'.json'),blocks)
 results={}
 with ThreadPoolExecutor(n) as pool:
  work={pool.submit(infer,stage,name,t,s,model):name for name,(t,s) in chunks.items()}
  for f in as_completed(work):
   try:results[work[f]]=f.result()
   except Exception:
    for v in work:v.cancel()
    raise
 for b,ids in BINS.items():
  vals={}; sources={}
  for k in ids:
   planrow=blocks[k];p=planrow['reuse']
   if p:vals[k]=output(p,b)[k];sources[k]='reuse:'+p
   else:
    vals[k]=results[planrow['block']]['data'][k];sources[k]=planrow['block']
  out=path(stage,b)
  result=dict(keys={k:blocks[k]['digest'] for k in ids},model=model,data=vals,sources=sources)
  if out.exists():assert read(out)==result
  else:save(out,result)
 log('completed',stage)
def main():
 n=int(os.getenv('WORKERS',2))
 stageset=GENERATE+REVISE+CALIBRATE+JUDGE
 if len(sys.argv)>1:stageset=sys.argv[1].split(',')
 for s in stageset:
  if (PRIVATE/'PAUSE').exists():break
  if all(path(s,b).exists() for b in BINS):continue
  process(s,n,dry=bool(os.getenv('DRY_RUN')))
if __name__=='__main__':main()
