"""Exploratory post-hoc comparisons using the same tasks, never added to primary arms."""
from analysis import *
from fractions import Fraction
from decimal import Decimal
FROZEN=[('Dg','J'),('Dx','J'),('Rx','J'),('Rx','R'),('Dx','Rx'),('Dx','D')]
EXTRA=[('FX','Jrep'),('FT','FM'),('FX','FD'),('FX','FR'),('FX','Grep'),('FT','Jrep'),('FT','FX'),('FM','FD')]
def tables():
 for line in (ROOT/'follow.lock').read_text().splitlines():
  h,nm=line.split();assert hashlib.sha256((ROOT/nm).read_bytes()).hexdigest()==h
 for name,h in json.loads((ROOT/'follow_predictions.lock.json').read_text()).items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h
 per={r['key']:r for r in readfile('follow_predictions.csv')};rules={r['key']:r for r in readfile('follow_rules.csv')};before={r['key']:r for r in readfile('rule_ids.csv')}
 bins=json.loads((ROOT/'replicate_batches.json').read_text());links=readfile('follow_provenance.csv');calls=readfile('follow_calls.csv')
 assert len(per)==len(rules)==len(before)==321 and len(links)==len(set((v['key'],v['stage']) for v in links))==2247
 tasks=dataset()
 for r in tasks:
  k=r['key'];b=per[k]['batch'];assert k in bins[b]
  for a in ('FX','FR','FD','FT','FM'):
   r[a]=int(per[k][a]);assert r[a] in (0,1)
  for f,a in [('FX','Dx'),('FD','D'),('FR','Rx')]:assert rules[k][f]==before[k][a]
 assert all(z['key'] in bins[z['batch']] for z in links)
 m={r['key']:r for r in readfile('rubric_audit.csv')};v={r['key']:r for r in readfile('evidence_audit.csv')}
 def extract(fn):return [z for z in tasks if fn(z['key'])]
 flags={r['key'] for r in readfile('format_check.csv') if int(r['flag'])}
 groups={'clean_text':[z for z in tasks if z['key'] not in flags],'clean_web':[z for z in tasks if z['domain']=='web' and z['key'] not in flags],'all':tasks,**{dm:[z for z in tasks if z['domain']==dm] for dm in ('tau','web','coding')},
 'strict':[z for z in tasks if z['strict']=='1'],
 'different':extract(lambda k:int(v[k]['same_delivery'])==0),
 'unflagged':[z for z in tasks if z['previous']=='0'],
 'no_answer_hint':extract(lambda k:int(m[k]['Dx_answer'])==0),
 'no_qa_flags':extract(lambda k:int(m[k]['Dx_answer'])==0 and int(m[k]['Dx_limitation'])==0)}
 pairs=[];scores=[];paths=[]
 for g,ds in groups.items():
  for c,cols in [('first',['J','D','Dx','R','Rx','Dg']),('post',['Jrep','Grep','FD','FX','FR','FT','FM'])]:
   for a in cols:scores.append(dict(group=g,phase=c,**perf(ds,a)))
   for a,b in FROZEN if c=='first' else EXTRA:
    p=compare(ds,a,b)
    p.pop('holm')
    z=dict(group=g,phase=c,left=perf(ds,a)['correct'],right=perf(ds,b)['correct'],**p)
    pairs.append(z)
    # Independent recomputation using direction of binary predictions and target.
    flip=[(r[a]-r[b])*(2*r['target']-1) for r in ds]
    assert [z['win'],z['loss'],z['tie']]==[flip.count(t) for t in (1,-1,0)]
    assert z['win']-z['loss']==z['left']-z['right']
    if g=='all':print(c,a,b,z['left'],z['right'],p['win'],p['loss'],p['delta'],p['lo'],p['hi'],round(p['p'],6))
  for a,b,x,y in [('FT','FM','FT','FM'),('FT','FX','FT','FX'),('FM','FD','FM','FD'),('FT','FD','FT','FD'),('FX','FD','FX','FD'),('FX','Dx','FX','FX'),('FR','Rx','FR','FR'),('FD','D','FD','FD')]:
   dsame=[z for z in ds if rules[z['key']][x]==rules[z['key']][y]]
   nsame=sum(z[a]!=z[b] for z in dsame);allflip=sum(z[a]!=z[b] for z in ds)
   paths.append(dict(group=g,a=a,b=b,n=len(ds),identical=len(dsame),different=len(ds)-len(dsame),changes=allflip,changed_same=nsame,changed_diff=allflip-nsame))
 totals=[]
 keys=['input','output','cached','reasoning','tools']
 for tag in ['fresh','masked','FX','FD','FR','FT','FM','all']:
  physical=[z for z in calls if tag=='all' or z['stage']==tag]
  done=[z for z in physical if int(z['valid'])]
  assert len(done)==(231 if tag=='all' else 33)==len(set((z['stage'],z['batch']) for z in done))
  assert all(z['model']=='gpt-6.3-astra' and z['effort']=='medium' and int(z['tools'])==0 and int(z['records'])==len(bins[z['batch']]) for z in done)
  assert sum(int(z['records']) for z in done)==(2247 if tag=='all' else 321)
  totals.append(dict(stage=tag,calls=len(physical),failures=len(physical)-len(done),unmetered=sum(1-int(z['metered']) for z in physical),
    **{k:sum(int(z[k]) for z in physical) for k in keys},elapsed_s=str(sum(Decimal(z['elapsed_s']) for z in physical))))
 print('follow-up usage',totals[-1])
 for name,values in [('follow_scores',scores),('follow_pairs',pairs),('follow_changes',paths),('follow_costs',totals)]:writefile(name+'.csv',values)
if __name__=='__main__':tables()
