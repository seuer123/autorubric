"""Rebuild historical feedback totals from the compact released columns."""
from enumerate_sets import read,save
from collections import Counter
def main():
 signals={s['key']:s['outcomes'] for s in read('signals.csv')};sel={s['key']:s for s in read('selection5.csv')}
 logs={(z['key'],z['arm']):z for z in read('decisions.csv')}
 counts={}
 rows=read('feedback.csv')
 assert len(rows)==len({(r['key'],r['arm']) for r in rows})==963
 for r in rows:
  k=r['key'];a=r['arm']
  ids=sel[k][a+'_set'][1:] if a!='U' else '123456789'
  assert len(ids)==len(r['guesses'])
  true=''.join(signals[k][int(c)-1] for c in ids)
  assert r['domain']==sel[k]['domain']
  assert int(r['known'])==sum(t!='?' for t in true)
  fp=fn=missing=0
  for i,truth in enumerate(true):
   if truth=='?':continue
   guess=r['guesses'][i]
   if guess=='?':missing+=1
   elif truth=='1' and guess=='0':fn+=1
   elif truth=='0' and guess=='1':fp+=1
  assert [fp,fn,missing]==[int(r[x]) for x in ('fp','fn','unknown_guess')]
  changed=int(r['exact_changed']);acc=int(r['accepted']) if a!='U' else 0
  if a!='U':
   assert int(logs[k,a]['accepted'])==acc and changed>=acc
  for g in ['all',r['domain']]:
   c=counts.setdefault((g,a),Counter())
   c.update(dict(n=1,known=int(r['known']),unknown_guess=missing,fp=fp,fn=fn,rows_with_mismatch=int(fp+fn>0),changed=changed,changed_with_mismatch=int(changed and fp+fn>0),accepted=acc,accepted_with_mismatch=int(acc and fp+fn>0)))
 out=[]
 for g in ['all','tau','web','coding']:
  for a in ['R','D','U']:
   d=dict(group=g,arm=a,**counts[g,a])
   if a=='U':d['accepted']=d['accepted_with_mismatch']=''
   out.append(d)
 save('feedback_counts.csv',out)
 print('verified',len(rows),'historical revision records')
if __name__=='__main__':main()
