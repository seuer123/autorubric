"""Check fixed allowlists before opening any input or witness artifact."""
from hashlib import sha256
from pathlib import Path
import json
import re

here=Path(__file__).resolve().parent
lock=json.loads((here/'evidence.lock.json').read_text())
local={'check.py','cells.json','inspect_trace.py','README.md','test_check.py',
       'reviewed_reports.lock.json','visibility.py','visibility.json','verify_lock.py'}
if set(lock['artifacts']) != local: raise ValueError('artifact inventory')
inputs=lock['inputs']
if not (len(inputs)==20 and {'materials.lock.json','split.lock.json'} <= inputs.keys()
        and all(k in {'materials.lock.json','split.lock.json'} or
                re.fullmatch(r'scoring/tau-(airline|retail)-[0-9]+\.json',k) for k in inputs)):
    raise ValueError('input inventory')
for base,group in ((here,lock['artifacts']),(here.parent,inputs)):
    for filename,expected in group.items():
        if sha256((base/filename).read_bytes()).hexdigest()!=expected:
            raise ValueError('SHA-256 mismatch: '+filename)
print('Verified 20 fixed inputs and 9 evidence artifacts.')
