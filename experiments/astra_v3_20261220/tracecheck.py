"""Offline provenance check. Does not read evaluation outcomes or run inference."""
import json,sys,re,collections,math,os
from pathlib import Path
import inference, batchio, pipeline, small, adaptive, quality, repeat, gate, stages
from inference import PRIVATE,ROOT,MODEL,sha,dump,save,read
from batchio import BINS,output,path,load,valid
from pipeline import BATCH_OF,AREA,BOUNDARY
from materials import rows,write,V,T,RUNS,bi,support
from selectset import choose,signature
CORE=['map','ref','direct','genT']
PRIMARY=pipeline.GENERATE+pipeline.REVISE+pipeline.CALIBRATE+pipeline.JUDGE
SHORT=[p+a for p in ('pair','short') for a in 'DRC']
FIT=[p+a for p in ('fit','adapt') for a in 'DRC']
REP=['secondDirect','secondD']
ALL=CORE+PRIMARY+SHORT+FIT+REP+['quality']
class Verify:
 def __init__(self):
  self.physical=[];self.links=[];self.stages=[];self.calls=set();self.seen=set()
 def locks(self):
  out={}
  for name in ('selection','synthesis','execution','diagnostics','expanded'):
   for line in (ROOT/(name+'.lock')).read_text().splitlines():
    digest,nm=line.split()
    if name=='selection' and nm=='inference.py':nm='inference_initial.py'
    assert digest==sha((ROOT/nm).read_bytes()),(name,nm)
    out[nm]=digest
  return out
 def mapping(self):
  hist=load('history');q=load('queries');known=load('history_labels')
  batches=[k for ids in BINS.values() for k in ids]
  assert len(batches)==len(set(batches))==321
  assert set(hist)==set(q)==set(known)==set(batches)
  index={z['id']:z for z in rows(RUNS/'index.csv')}
  assert len(index)==14770
  full={r['task']:r for r in rows(V/'plan.csv')}
  identity=set()
  for meta in rows(PRIVATE/'keys.csv'):
   k=meta['key'];t=meta['task'];j=meta['query'];x=meta['jobs'].split('|');a=hist[k];b=q[k]
   assert sha('v3.20.t:'+t)[:8]==k
   assert k in BATCH_OF and k not in self.seen
   self.seen.add(k)
   assert len(x)==len(set(x))==9 and j not in x and len(a['samples'])==9
   assert set(a['single'])|set(a['multi'])==set(range(9)) and len(set(a['single'])&set(a['multi']))==1
   assert set(a['single'])=={i for i,j0 in enumerate(x) if index[j0]['alias']=='q35_35b'}
   assert len({index[x[m]]['alias'] for m in a['multi']})==5
   assert all(index[x[m]]['repeat']=='1' for m in a['multi'])
   assert index[j]['alias']=='q38_27b'
   assert a['group']==b['group']==meta['group']==AREA[k] and a['goal']==b['goal']
   assert sha(dump(a))==meta['inputs'] and sha(dump(b))==meta['evidence']
   assert len(known[k])==9 and set(known[k])<=set('01?')
   assert full[t]['query']==j and set(full[t]['A'].split('|'))==set(x[z] for z in a['multi']) and set(full[t]['B'].split('|'))==set(x[z] for z in a['single'])
   assert read(V/'private/inputs'/full[t]['token']/'query.json')['obs']==b['obs']
   for i,r in enumerate(x+[j]):
    d=read(RUNS/(r+'.json'));assert d.pop('sha256')==index[r]['sha256']==bi.checksum(d)
    assert d['job']['task_id']==index[r]['task_id']==t
    assert d['job']['role']==index[r]['role']==('support' if i<9 else 'query')
    goal,obs=support(d,meta['domain']);assert goal==a['goal']
    if i<9:assert obs==a['samples'][i]
    assert r not in identity
    identity.add(r)
  assert len(self.seen)==321 and len(identity)==3210
  return dict(task_keys=len(self.seen),distinct_runs=len(identity),historical=2889,queries=321,manifest=sha((PRIVATE/'keys.csv').read_bytes()))
 def response(self,s,name,text,sch,core=False):
  assert (s,name) not in self.calls
  self.calls.add((s,name))
  root=PRIVATE/'attempts'/s/name
  req=read(root/'request.json')
  digest=sha(dump([text,sch,MODEL]))
  assert req==dict(digest=digest,prompt=text,schema=sch,model=MODEL),(s,name,'request')
  rs=read(path(s,name) if core else PRIVATE/'responses'/s/(name+'.json'))
  assert rs['model']==MODEL and digest==rs['digest'] and rs['sha']==sha(text)
  assert valid(rs['data'],sch)
  assert len(sch['properties'])==len(rs['data'])>0
  if s!='quality':
   items=json.loads(text.split(BOUNDARY,1)[1])
   assert set(items)==set(rs['data'])
   for k,obj in items.items():
    assert not set(obj)&{'target','label','score','outcome','verdict','gold','expected','verdicts','model','query'}
    assert ('feedback' in obj)==(s in ['revR','revD'])
    assert ('execution' in obj)==(s in ['direct'] or s.startswith(('judge','short','second','adapt')))
    if 'execution' in obj:assert obj['execution']==load('queries')[k]['obs']
    if 'feedback' in obj:assert set(obj['feedback'])<=set('01?') and len(obj['feedback'])==5
    if s in pipeline.CALIBRATE:assert len(obj['attempts'])==4 and 'feedback' not in obj
    if s=='map':assert len(obj['attempts'])==9
  attempts=sorted(root.glob('??.json'))
  assert len(attempts)==rs['attempt'] and attempts
  for i,fp in enumerate(attempts,1):
   x=read(fp);u=x.get('usage') or {}
   assert x['requested_model']==MODEL and x['effort']=='medium' and x['sha']==sha(text)
   try:d=json.loads(x['raw']) if x['status']=='ok' else None
   except ValueError:d=None
   ok=valid(d,sch)
   assert bool(ok)==bool(i==len(attempts)),(s,name,'first valid')
   if ok:
    assert d==rs['data'] and u==rs['usage'] and x['code']==0 and not x['tools']
   self.physical.append(dict(stage=s,batch=name,attempt=i,valid=int(ok),records=len(rs['data']),prompt_chars=len(text),model=MODEL,effort=x['effort'],transport=x.get('transport','auto'),tools=len(x['tools']),metered=int(bool(u)),input=u.get('input_tokens',0),output=u.get('output_tokens',0),cached=u.get('cached_input_tokens',0),reasoning=u.get('reasoning_output_tokens',0),elapsed_s=x['seconds'],request_hash=digest,response_hash=sha(x['raw'])))
  return rs['data']
 def check(self,s):
  meta={};expected={};origins={};signatures={}
  if s in CORE:
   for b,ids in BINS.items():
    t,sc=batchio.packet(s,b)
    expected.update(self.response(s,b,t,sc,True))
    origins.update(dict.fromkeys(ids,b))
  elif s in PRIMARY:
   info,work=pipeline.plan(s,MODEL)
   assert read(PRIVATE/'plans'/(s+'.json'))==info
   got={name:self.response(s,name,*pair) for name,pair in work.items()}
   for k,p in info.items():
    src=p['reuse'];signatures[k]=p['digest']
    expected[k]=output(src,BATCH_OF[k])[k] if src else got[p['block']][k]
    origins[k]='reuse:'+src if src else p['block']
  elif s in SHORT:
   earlier=[s[:-1]+v for v in 'DRC'[:'DRC'.index(s[-1])]]
   for b,ids in BINS.items():
    txt,sc=small.packet(s,b);pre,raw=txt.split(BOUNDARY,1);items=json.loads(raw);new={}
    seen={a:read(path(a,b)) for a in earlier}
    for k,o in items.items():
     signatures[k]=sig=pipeline.keydigest(k,pre+BOUNDARY,o,sc['properties'][k],MODEL)
     keep=next((a for a,v in seen.items() if v['keys'][k]==sig),None)
     if keep:origins[k]='reuse:'+keep;expected[k]=seen[keep]['data'][k]
     else:new[k]=o;origins[k]=b
    if new:
     expected.update(self.response(s,b,pre+BOUNDARY+dump(new),stages.obj({k:sc['properties'][k] for k in new})))
  elif s in FIT:
   info,work=adaptive.prepare(s)
   got={name:self.response(s,name,*pair) for name,pair in work.items()}
   for k,(sig,src,name) in info.items():
    signatures[k]=sig;origins[k]='reuse:'+src if src else name
    expected[k]=output(src,BATCH_OF[k])[k] if src else got[name][k]
  elif s in REP:
   rep=repeat.blocks()
   assert read(ROOT/'replicate_batches.json')==rep
   for b,ids in rep.items():
    expected.update(self.response(s,b,*repeat.pack(s,b,ids)))
    origins.update(dict.fromkeys(ids,b))
  elif s=='quality':
   for b,ids in BINS.items():
    txt,sc,links=quality.packet(b)
    grouped=self.response(s,b,txt,sc)
    rec=read(path(s,b))
    assert rec['alias']==links and rec['digest']==sha(dump([txt,sc,MODEL]))
    for k,p in links.items():expected[k]={a:grouped[k][z] for a,z in p.items()};origins[k]=b
  else:raise ValueError(s)
  assert len(expected)==len(origins)==321,(s,len(expected))
  for b,ids in BINS.items():
   r=read(path(s,b));assert set(r['data'])==set(ids)
   for k in ids:
    assert r['data'][k]==expected[k],(s,b,k)
    if signatures:
     assert r['sources'][k]==origins[k] and r['keys'][k]==signatures[k] and r['model']==MODEL
    self.links.append(dict(stage=s,key=k,origin=origins[k],reply_hash=sha(dump(expected[k]))))
  self.stages.append(s)
 def summary(self,full):
  sums=[]
  for s in self.stages:
   z=[r for r in self.physical if r['stage']==s];cc=sum(r['valid']*r['records'] for r in z)
   reused=sum(v['origin'].startswith('reuse:') for v in self.links if v['stage']==s)
   assert cc+reused==321,(s,cc,reused)
   sums.append(dict(stage=s,records=cc,reused=reused,calls=len(z),retry=len(z)-sum(r['valid'] for r in z),unmetered=sum(not r['metered'] for r in z),
      **{k:sum(r[k] for r in z) for k in ['tools','input','output','cached','reasoning']},elapsed_s=round(sum(r['elapsed_s'] for r in z),2)))
  if full:
   assert set(ALL)==set(self.stages)
   assert self.calls=={(p.parts[-3],p.parts[-2]) for p in PRIVATE.glob('attempts/*/*/request.json')}
   assert len(self.physical)==len(list(PRIVATE.glob('attempts/*/*/??.json')))
   write(ROOT/'usage.csv',sums);write(ROOT/'call_log.csv',self.physical);write(ROOT/'provenance.csv',self.links)
  return dict(stages=len(sums),records=sum(r['records'] for r in sums),reused=sum(r['reused'] for r in sums),**{k:sum(r[k] for r in sums) for k in ['calls','retry','unmetered','tools','input','output','cached','reasoning']},elapsed_s=round(sum(r['elapsed_s'] for r in sums),2))
def main():
 v=Verify()
 files=v.locks()
 print('hashes',len(files))
 audit=v.mapping()
 print(audit)
 full='--partial' not in sys.argv
 for s in ALL:
  if not full and not all(path(s,b).exists() for b in BINS):continue
  v.check(s);print('checked',s,flush=True)
 meta=v.summary(full)
 if full:
  save(ROOT/'provenance.json',dict(dataset=audit,frozen=files,run=meta))
 print('complete' if full else 'partial',meta)
if __name__=='__main__':main()
