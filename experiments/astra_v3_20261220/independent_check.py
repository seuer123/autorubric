"""Secondary offline checks for numerical claims, case mapping and subset arithmetic."""
import csv,hashlib,json,math
from fractions import Fraction
from collections import Counter
from pathlib import Path
BASE=Path(__file__).resolve().parent
def rd(n):
 with (BASE/(n+'.csv')).open(newline='') as f:return list(csv.DictReader(f))
def lookup(f):
 v=rd(f);p={z['key']:z for z in v};assert len(v)==len(p)
 return p
def main():
 fin=lookup('predictions');post=lookup('follow_predictions');true=lookup('references')
 cert=lookup('certificates');signals=lookup('signals')
 assert len(fin)==321 and set(fin)==set(post)==set(true)==set(signals)==set(cert)
 for k,c in cert.items():
  v=signals[k]['votes'].split('|');selected=list(map(int,c['selected'][1:]))
  def active(j):
   d=set()
   for i,s in enumerate(v,1):
    if s[j-1]=='?':continue
    d.add('S%d=%s'%(i,s[j-1]))
    for b in range(i+1,len(v)+1):
     if v[b-1][j-1] in '01' and v[b-1][j-1]!=s[j-1]:d.add('P%d.%d'%(i,b))
   return d
  allinfo=set.union(*[active(j) for j in range(1,10)])
  assert set.union(*[active(j) for j in selected])==allinfo
  assert ''.join(str(j) for j in range(1,10) if active(j)==allinfo)==c['singleton']
  weight={f:int(a) for sub in c['features'].split('|') if sub for f,a in [sub.split(':')]}
  assert set(weight)<=allinfo and all(x>0 for x in weight.values())
  load=[sum(weight.get(t,0) for t in active(j)) for j in range(1,10)]
  assert ''.join(map(str,load))==c['load'] and max(load)<=int(c['cap']) and sum(weight.values())==int(c['total'])
  assert len(set(selected))==int(c['minimum'])==max(2,math.ceil(Fraction(sum(weight.values()),int(c['cap']))))
 print('independently checked 321 per-item lower bound certificates')
 records=lookup('case_evidence');assert set(records)=={k for k in fin if fin[k]['Dg']!=fin[k]['D']}
 for k,z in records.items():
  assert z['task']==true[k]['task'] and z['target']==true[k]['target']==z['to_passed']==fin[k]['Dg']!=fin[k]['D']==z['from_passed']
 det={d['key']:d for d in rd('decisions') if d['arm']=='D'}
 moves=Counter((det[k]['reason'],fin[k]['Dx']==true[k]['target']) for k in fin if fin[k]['Dx']!=fin[k]['D'])
 assert moves==Counter({('same_counts',True):10,('improved',True):7,('insufficient',True):1,('same_counts',False):1})
 raw=lookup('format_check');assert set(raw)=={k for k in fin if true[k]['domain']=='web'}
 for k,z in raw.items():
  assert z['task']==true[k]['task'] and z['original']==true[k]['target']
  assert int(z['flag'])==(z['original']=='0' and z['normalized_match']=='1')
 print('verified case mappings, changed decisions and format sensitivity')
 for f in (BASE/'follow_predictions.lock.json',):
  for n,h in json.loads(f.read_text()).items():assert hashlib.sha256((BASE/n).read_bytes()).hexdigest()==h
 r=lookup('rubric_audit');q=lookup('evidence_audit')
 y={k:{**fin[k],**post[k]} for k in fin};groups={}
 for k in y:
  a=true[k]
  subset=['all',a['domain']]
  if a['previous']=='0':subset+=['unflagged']
  if a['strict']=='1':subset+=['strict']
  if q[k]['same_delivery']=='0':subset+=['different']
  if r[k]['Dx_answer']=='0':
   subset+=['no_answer_hint']
   if r[k]['Dx_limitation']=='0':subset+=['no_qa_flags']
  if k not in raw or raw[k]['flag']=='0':
   subset+=['clean_text']
   if k in raw:subset+=['clean_web']
  for g in subset:groups.setdefault(g,[]).append(k)
 for x in rd('follow_pairs'):
  sub=groups[x['group']];a=x['a'];b=x['b']
  n=len(sub);same=sum(y[k][a]==y[k][b] for k in sub)
  left=sum(y[k][a]==true[k]['target'] for k in sub);right=sum(y[k][b]==true[k]['target'] for k in sub)
  wins=sum(y[k][a]==true[k]['target']!=y[k][b] for k in sub)
  loss=n-same-wins
  assert [n,left,right,wins,loss,same]==[int(x[j]) for j in ['n','left','right','win','loss','tie']]
  p=min(1.,2*sum(math.comb(wins+loss,z) for z in range(min(wins,loss)+1))/(2**(wins+loss)))
  assert abs(p-float(x['p']))<1e-11 and abs(float(x['delta'])-100*(left-right)/n)<0.000051
  assert -100<=float(x['lo'])<=float(x['hi'])<=100 and -100<=float(x['family_lo'])<=float(x['family_hi'])<=100
 for x in rd('follow_scores'):
  sub=groups[x['group']];a=x['method']
  fp=sum(y[k][a]=='1' and true[k]['target']=='0' for k in sub)
  fn=sum(y[k][a]=='0' and true[k]['target']=='1' for k in sub)
  assert [fp,fn,len(sub)-fp-fn]==[int(x[k]) for k in ['fp','fn','correct']]
 assert sum(z['stage']=='all' for z in rd('follow_costs'))==1
 print('verified',len(groups),'subsets',len(rd('follow_pairs')),'diagnostic comparisons')
if __name__=='__main__':main()
