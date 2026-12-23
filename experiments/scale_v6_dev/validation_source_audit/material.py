from pathlib import Path
from decimal import Decimal
import hashlib,json
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'field_audit'
SRC=HERE.parent/'prospective'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text(),parse_float=Decimal)
ROWS=load(HERE/'sources.lock.json')['rows']
def material(n):
    r=ROWS[n-1];p=SRC/r['path'];assert p.parent==SRC/'reference' and sha(p)==r['sha256']
    d=load(p);assert set(d)=={'query','policy','endpoints'}
    return r,d
