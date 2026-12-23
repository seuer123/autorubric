"""Independent assertions for the compact result bundle; needs no private recordings."""
import math,collections,statistics,hashlib,json,csv,itertools,sys
from pathlib import Path
from fractions import Fraction
from decimal import Decimal
from statistics import mean
BASE=Path(__file__).resolve().parent
def read(fn):
 with (BASE/fn).open(newline='') as f:return list(csv.DictReader(f))
def keyed(fn):
 v=read(fn);idx={r['key']:r for r in v};assert len(v)==len(idx);return idx
def close(a,b,t=0.000052):assert abs(float(a)-float(b))<t,(a,b)
def sum_paired(x,y):
 n=x+y;return min(1,Fraction(sum(math.comb(n,z) for z in range(n+1) if z<=min(x,y) or z>=max(x,y)),2**n))
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def locks():
 files={}
 for name in ['selection','synthesis','execution','diagnostics','expanded','audit','dp','evidence']:
  for line in (BASE/(name+'.lock')).read_text().splitlines():
   sha,nm=line.split()
   if name=='selection' and nm=='inference.py':nm='inference_initial.py'
   assert dig(BASE/nm)==sha,nm
   files[nm]=sha
 for fn,h in json.loads((BASE/'predictions.lock.json').read_text()).items():
  if fn not in ('gate.json','final_rules.json'):assert dig(BASE/fn)==h
  elif (BASE/'private'/fn).exists():assert dig(BASE/'private'/fn)==h
 return len(files)
def validate():
 assert __debug__,'Run without -O'
 print('verified protocol and implementation digests',locks())
 refs=keyed('references.csv');pr=keyed('predictions.csv');ra=keyed('rubric_audit.csv')
 assert set(refs)==set(pr)==set(ra)==set(keyed('selection5.csv'))==set(keyed('signals.csv'))
 assert len(refs)==321 and len({r['task'] for r in refs.values()})==321
 assert all(hashlib.sha256(('v3.20.t:'+r['task']).encode()).hexdigest()[:8]==k for k,r in refs.items())
 arms=list(next(iter(pr.values())));arms.remove('key');assert len(arms)==22
 assert all(v[a] in ('0','1') for a in arms for v in pr.values())
 counts=collections.Counter((r['domain'],r['target']) for r in refs.values())
 assert counts=={('tau','1'):45,('web','1'):61,('coding','1'):30,('tau','0'):60,('web','0'):75,('coding','0'):50}
 def subset(group):
  return [k for k,r in refs.items() if group in ('all',r['domain'],r['detail']) or group=='unflagged' and r['previous']=='0' or group=='strict' and r['strict']=='1']
 scores=read('scores.csv')
 assert len(scores)==len(set((s['method'],s['group']) for s in scores))
 for r in scores:
  a=r['method'];keys=subset(r['group']);assert len(keys)==int(r['n'])>0
  tp=tn=fp=fn=0
  for k in keys:
   if refs[k]['target']=='1':
    if pr[k][a]=='1':tp+=1
    else:fn+=1
   elif pr[k][a]=='1':fp+=1
   else:tn+=1
  assert [tp,tn,fp,fn,tp+tn]==[int(r[y]) for y in ('tp','tn','fp','fn','correct')]
  close(r['accuracy'],(tp+tn)/len(keys)*100)
  for num,den,z in [(fn,tp+fn,'reject'),(fp,tn+fp,'miss')]:
   if den:close(r[z],num/den*100)
   else:assert not r[z]
  if (tn+fp)*(tp+fn):close(r['balanced'],(tp/(tp+fn)+tn/(tn+fp))*50)
  else:assert r['balanced']==''
 def pair(r,keys):
  a,b=r['a'],r['b'];win=loss=tie=0
  for k in keys:
   if pr[k][a]==pr[k][b]:tie+=1
   elif pr[k][a]==refs[k]['target']:win+=1
   else:loss+=1
  assert [win,loss,tie,len(keys)]==[int(r[x]) for x in ('win','loss','tie','n')]
  close(r['delta'],100*(win-loss)/len(keys));close(r['p'],sum_paired(win,loss),1e-12)
  assert -100<=float(r['lo'])<=float(r['hi'])<=100 and -100<=float(r['family_lo'])<=float(r['family_hi'])<=100
 comps=read('comparisons.csv')
 for r in comps:pair(r,subset(r['group']))
 for name in {r['group'] for r in comps}:
  sec=sorted([r for r in comps if r['group']==name and r['kind']=='secondary'],key=lambda r:float(r['p']))
  assert len(sec)==4
  for i in range(4):close(sec[i]['holm'],min(1,max(float(sec[j]['p'])*(4-j) for j in range(i+1))),1e-12)
 for r in read('rubric_scores.csv'):
  keys=subset(r['group']);a=r['method']
  def total(k):return sum(int(ra[z][a+'_'+k]) for z in keys)
  assert int(r['unsupported'])==total('limitation') and int(r['answer'])==total('answer')
  assert total('covered')==int(r['explicit']) and sum(int(ra[z]['obligations']) for z in keys)==int(r['obligations'])
  cover=[Fraction(int(ra[z][a+'_covered']),int(ra[z]['obligations'])) for z in keys]
  assert min(cover)>=0 and max(cover)<=1 and cover.count(1)==int(r['complete'])
  close(r['macro'],mean(cover)*100);close(r['coverage'],100*int(r['explicit'])/int(r['obligations']))
  close(r['words'],total('words')/len(keys),0.005001);close(r['checks'],total('items')/len(keys),.00051)
 decisions=read('decisions.csv');assert len(decisions)==642
 s=keyed('signals.csv');ix=keyed('selection5.csv')
 for r in decisions:
  k=r['key'];a=r['arm'];q=ra[k];actual=s[k]['outcomes']
  other=''.join(actual[i] for i in range(9) if str(i+1) not in ix[k][a+'_set'])
  assert other.count('1')==int(r['pos']) and other.count('0')==int(r['neg'])
  n=int(r['n']);assert n==4-other.count('?')
  x,y=int(r['orig_fp']),int(r['orig_fn']);u,v=int(r['rev_fp']),int(r['rev_fn'])
  assert 0<=max(x,u)<=int(r['neg']) and 0<=max(y,v)<=int(r['pos'])
  reason='insufficient' if n<2 else 'same_counts' if (x,y)==(u,v) else 'improved' if x>=u and y>=v else 'worse' if x<=u and y<=v else 'tradeoff'
  assert r['reason']==reason
  def score(tag,fp,fn):
   return (35*Fraction(int(q[tag+'_covered']),int(q['obligations']))-30*Fraction(fp,max(1,int(r['neg'])))-30*Fraction(fn,max(1,int(r['pos'])))-5*min(1,Fraction(int(q[tag+'_words']),120)))/100
  p0,p1=score(a,x,y),score(a+'x',u,v)
  close(p0,r['score0'],1e-8);close(p1,r['score1'],1e-8)
  for z,flag,ok in [('g','accepted',reason=='improved'),('w','weighted',n>=2 and p1>p0)]:
   source=a+('x' if ok else '');assert int(r[flag])==ok
   assert pr[k][a+z]==pr[k][source]
   assert all(q[a+z+'_'+suffix]==q[source+'_'+suffix] for suffix in ('covered','answer','limitation','words','items'))
 changed=read('changed.csv')
 assert {r['key'] for r in changed}=={k for k in pr if pr[k]['Dg']!=pr[k]['J']}
 print('verified',len(pr),'tasks',len(arms),'arms',len(scores),'scores',len(comps),'pairs',len(decisions),'gate decisions')
 calls=read('call_log.csv');usage=read('usage.csv');provenance=read('provenance.csv')
 assert len(provenance)==len(usage)*321
 assert len(set((r['stage'],r['key']) for r in provenance))==len(provenance)
 assert all(r['model']=='gpt-6.3-astra' and r['effort']=='medium' and (not int(r['tools']) or not int(r['valid'])) for r in calls)
 trace={(r['stage'],r['key']):r for r in provenance}
 for r in provenance:
  if r['origin'].startswith('reuse:'):
   src=trace[r['origin'][6:],r['key']];assert r['reply_hash']==src['reply_hash']
 for r in usage:
  items=[v for v in calls if v['stage']==r['stage']]
  assert sum(int(t['valid'])*int(t['records']) for t in items)==int(r['records'])==321-int(r['reused'])
  assert sum(int(t['valid']) for t in items)==len(items)-int(r['retry'])
  for col in ('input','output','cached','tools','reasoning'):assert sum(int(v[col]) for v in items)==int(r[col])
 print('verified',len(usage),'stages,',len(calls),'calls',len(trace),'lineage entries')
if __name__=='__main__':validate()
