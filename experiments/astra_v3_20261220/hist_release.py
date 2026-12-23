"""Extract label-free selector features and historical audit columns for offline verification."""
from batchio import BINS,output,load,ROOT
from materials import write
def release():
 h=load('history');signals=load('history_labels');sub=load('submitted');report=[]
 for b,ids in BINS.items():
  m=output('map',b)
  for k in ids:
   x=h[k];votes=[z['votes'] for z in m[k]['criteria']]
   report.append(dict(key=k,votes='|'.join(votes),outcomes=signals[k],nonempty=sub[k],
     lengths='|'.join(str(len(z)) for z in x['samples']),M='t'+''.join(str(i+1) for i in x['multi']),S='t'+''.join(str(i+1) for i in x['single'])))
 assert len(report)==321
 write(ROOT/'signals.csv',report)
if __name__=='__main__':release()
