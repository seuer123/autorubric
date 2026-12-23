"""Run only those audit packets for which all unlabelled inputs have been generated."""
from quality import *
from batchio import path
if __name__=='__main__':
 bins=[b for b in BINS if not path('quality',b).exists() and all(path(s,b).exists() for s in ['genT','ref','genD','genM','genC','genR','genU','genS','revD','revR','revU'])]
 log('ready',len(bins),bins)
 with ThreadPoolExecutor(int(os.getenv('WORKERS',1))) as pool:
  futures=[pool.submit(one,b) for b in bins]
  try:
   for f in as_completed(futures):log('quality matched',f.result())
  except Exception:
   for f in futures:f.cancel()
   raise
