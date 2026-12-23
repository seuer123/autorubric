from pathlib import Path
import hashlib,json
from checks import run as synthetic
from audit import audit
from study_io import load,sha
D=Path(__file__).resolve().parent
def verify():
 for f,v in load(D/'delivery.lock.json')['files'].items():assert sha(D/f)==v
 synthetic();assert audit()==load(D/'execution_audit.json')
 print('Delivery and artifact chain verified.')
if __name__=='__main__':verify()
