from project import *
from collections import defaultdict
jobs=[(r,t) for r in REG['roles'] for t in sorted(TARGET) if t.startswith(('Webmall_Checkout','Webmall_EndToEnd'))]
def get(j):
 r,k=j;p=read(H/'visible'/r/(k+'.json'));v=REG['roles'][r];z=p['source_binding'];a=z['offset']
 b=getrange(v['path'],v['bytes'],a,a+z['record_bytes']-1);assert sh(b)==z['record_sha256']
 off,_=field_offsets(b,0);g=json.loads(b[slice(*off['task'])]);assert sh(g.encode())==z['goal_sha256']
 addr=re.search(r'(?i)address\s*:\s*(.+?)\s*[,.;]?\s*credit card number\s*:',g)
 parts=[v.strip(' .,').lower() for v in addr[1].strip(' .,').split(',')] if addr else []
 fields={'business_before_billing':g[:g.lower().index('address:')],'recipient_address':tuple(parts),'number':re.search(r'(?i)credit card number:\s*([0-9 -]{12,25})',g)[1].strip(),'security':re.search(r'(?i)CVV:\s*(\d{3,4})',g)[1],'expiry':re.search(r'(?i)expiry date:\s*([0-9/ -]{4,12})',g)[1].strip()}
 return r,k,fields
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:rs=list(ex.map(get,jobs))
out={}
for k in {k for _,k,_ in rs}:
 vals={r:v for r,kk,v in rs if kk==k};out[k]={n:{r:(vv[n]==vals['Q1'][n]) for r,vv in vals.items()} for n in vals['Q1']}
write(H/'goal_binding.json',{'goal_field_equal_to_q_without_private_values':out,'scope':'Cross-role same-task and input-variant diagnosis only. The map contains equality booleans; no identity or financial values or their hashes are retained.'})
print(out)
