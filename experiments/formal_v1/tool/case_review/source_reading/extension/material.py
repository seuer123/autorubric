import json,sys,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
def get(n):
    assert 9<=n<=21
    row=json.loads((BASE/'blind_manifest.json').read_text())['cases'][n-1]
    raw=(BASE/'inputs'/(row['id']+'.json')).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==row['sha256']
    return row,json.loads(raw)
if __name__=='__main__':
    for n in map(int,sys.argv[1:]):
        row,d=get(n)
        print(n,row['id'],d['endpoint'],len(d['events']))
        for e in d['events']:
            print(e['id'],e['role'],e.get('tool',''),e.get('text',''),e.get('arguments',''),[k for k in e['result']] if isinstance(e.get('result'),dict) else (len(e['result']) if isinstance(e.get('result'),list) else e.get('result','')))
