"""Where did the examples, checklists and final decisions change?"""
from enumerate_sets import read,save
def main():
 pred={z['key']:z for z in read('predictions.csv')};ref={z['key']:z for z in read('references.csv')}
 by5={z['key']:z for z in read('selection5.csv')};by2={z['key']:z for z in read('selection2.csv')};ada={z['key']:z for z in read('adaptive_selection.csv')}
 rules={z['key']:z for z in read('rule_ids.csv')}
 fb={(x['key'],x['arm']):x for x in read('feedback.csv')}
 for k,r in rules.items():
  for a in 'DRU':
   assert (r[a]!=r[a+'x'])==bool(int(fb[k,a]['exact_changed']))
   if a!='U':assert r[a+'g']==r[a+'x' if fb[k,a]['accepted']=='1' else a]
 groups=[]
 for a,b,br,ar in [('D','C',by5,by5),('D','R',by5,by5),('M','S',by5,by5),('D2','C2',by2,by2),('D2','R2',by2,by2),('Da','Ca',ada,ada),('Da','Ra',ada,ada),('Da','D',by5,ada),('Dg','D',by5,by5),('Dg','Rg',by5,by5)]:
  for dm in ['all','tau','web','coding']:
   keys=[k for k in ref if dm in ('all',ref[k]['domain'])]
   chosen={k for k in keys if ar[k][a[0]+'_set']!=br[k][b[0]+'_set']}
   rewritten={k for k in keys if rules[k][a]!=rules[k][b]}
   changed={k for k in keys if pred[k][a]!=pred[k][b]}
   if (a,b) not in [('Dg','D'),('Dg','Rg')]:assert rewritten<=chosen
   # Separate budgets may have separate cache namespaces. Check matched groups.
   if (a,b)!=('Da','D'):assert changed<=rewritten
   w=sum(ref[k]['target']==pred[k][a] for k in changed)
   record=dict(group=dm,a=a,b=b,n=len(keys),different_selection=len(chosen),different_rules=len(rewritten),different_predictions=len(changed),corrected=w,spoiled=len(changed)-w,changed_with_same_text=len(changed-rewritten))
   groups.append(record)
   if dm=='all':print(a,b,record['different_selection'],record['different_rules'],record['different_predictions'],w,len(changed)-w)
 save('propagation.csv',groups)
if __name__=='__main__':main()
