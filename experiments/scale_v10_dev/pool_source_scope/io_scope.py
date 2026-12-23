from pathlib import Path
import hashlib,json,sys
D=Path(__file__).resolve().parent;E=D.parents[1]
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
def roster():
    p=load(D/'plan.json');assert sha(D/'plan.json')==load(D/'plan.lock.json')['sha256']
    for f,h in p['sources'].items():assert sha(E/f)==h,f
    return p['cases']
def src(r):return load(E/r['source'])
if __name__=='__main__':
    rows=roster();r=next(v for v in rows if v['query'].startswith(sys.argv[1]));q=src(r)
    for e in q['query']['events']:
        if len(sys.argv)>2 and e['id'] not in sys.argv[2:]:continue
        x=e.get('result',e.get('arguments',e.get('text','')))
        if isinstance(x,dict) and e['role']=='tool':
            x={k:(len(v) if k=='variants' else v)for k,v in x.items()if k in ('status','order_id','user_id','payment_history','exchange_payment_method_id','return_payment_method_id','variants','exchange_price_difference')}
        print(e['id'],e['role'],e.get('tool',''),x)
