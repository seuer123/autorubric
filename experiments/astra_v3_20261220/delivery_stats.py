"""No model calls. Compare independent execution with repeated versus different final artifacts."""
from analysis import dataset,readfile,writefile,compare,perf
def main():
 x={z['key']:z for z in readfile('evidence_audit.csv')};d=dataset()
 assert len(x)==len(d)==321 and all(not int(r['identical_steps']) for r in x.values())
 assert all(int(r['delivery_available']) for r in x.values())
 out=[]
 for name in ['all','web','coding']:
  pop=[r for r in d if name=='all' or r['domain']==name]
  for tag,fn in [('different',lambda r:int(r['same_delivery'])==0),('repeated',lambda r:int(r['same_delivery'])>0),('repeated_nonempty',lambda r:int(r['nonempty']) and int(r['same_delivery']))]:
   sg=[r for r in pop if fn(x[r['key']])]
   if not sg:continue
   out.append(dict(group=name,subset=tag,left=perf(sg,'Dg')['correct'],right=perf(sg,'J')['correct'],**compare(sg,'Dg','J')))
 assert out[0]['n']==265
 writefile('delivery_effects.csv',out)
 print('distinct deliveries',out[0])
if __name__=='__main__':main()
