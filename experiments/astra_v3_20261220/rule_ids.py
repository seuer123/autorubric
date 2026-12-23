"""Hash the exact ordered checklist only, without the provisional historical predictions."""
from batchio import BINS,output,ROOT,PRIVATE,sha,dump,load
from materials import write
def main():
 records=[]
 for b,ids in BINS.items():
  cache={a:output(arm,b) for a,arm in {'R':'genR','C':'genC','D':'genD','S':'genS','M':'genM','U':'genU','Ux':'revU','Dx':'revD','Rx':'revR','Da':'fitD','Ca':'fitC','Ra':'fitR','R2':'pairR','C2':'pairC','D2':'pairD'}.items()}
  for k in ids:
   row=dict(key=k)
   for name,results in cache.items():row[name]=sha(dump(results[k]['checks']))
   for a in ['D','R']:row[a+'g']=row[a+'x' if load('gate')[k][a]['accept'] else a]
   records.append(row)
 write(ROOT/'rule_ids.csv',records)
 print('number of different lists',[(a,b,sum(t[a]!=t[b] for t in records)) for a,b in [('D','R'),('D','C'),('M','S'),('D2','C2'),('D2','R2'),('D','Da'),('D','Dg')]])
if __name__=='__main__':main()
