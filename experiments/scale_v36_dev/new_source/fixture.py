"""A static lookup on four versioned catalog files for the single registered exact product title."""
from inventory import *
from html import unescape
from collections import Counter
FIXREV='2697d35cdfcfedcf1ade89b7ad86722db8daa8a7'
FIXREPO='wbsg-uni-mannheim/WebMall';FBASE='https://raw.githubusercontent.com/'+FIXREPO+'/'+FIXREV+'/'
def main():
 treeurl='https://api.github.com/repos/'+FIXREPO+'/git/trees/'+FIXREV+'?recursive=1';tr=json.loads(read_web(treeurl));assert not tr['truncated']
 paths={x['path']:x for x in tr['tree'] if re.fullmatch(r'product_data/webmall_[1-4]\.csv',x['path'])};assert len(paths)==4
 save('fixture_screen.lock.json',{'prior_witness_sha256':sha((H/'registration.lock.json').read_bytes()),'dataset_commit':FIXREV,'paths':{p:v['sha'] for p,v in paths.items()},'scope':'A title-only catalogue projection for the registered AMD Ryzen 9 5900X search: normalize case/entities then match full token 5900X (never 5900XT; cases with competing processor model or bundle are not automatically certified). Return only the matching item identity/name/model-related fields. No grading/official offer lists, no other task body, no commercial site access. Compare any common title anchors; no historical version assumption.'})
 def one(pair):
  p,x=pair;b=read_web(FBASE+p);assert len(b)==x['size'] and gitsha(b)==x['sha'];txt=b.decode('utf-8-sig'); r=csv.reader(io.StringIO(txt));head=next(r); print(p,head[:24])
  idx=next((i for i,t in enumerate(head) if t.lower().strip() in ('name','title','product_name','product title','product name')),None)
  if idx is None:return p,dict(sha256=sha(b),head=head,matched=None)
  ids=[i for i,t in enumerate(head) if t.lower() in ('id','sku','name','title','slug','product_name','price','regular price','sale price','permalink','published')]
  match=[];n=0
  for row in r:
   n+=1;name=unescape(row[idx]);s=' '.join(name.split())
   if re.search(r'(?i)(?<![a-z\d])5900x(?![a-z\d])',s):match.append({'row':n,'fields':{head[i]:row[i] for i in ids}})
  return p,dict(sha256=sha(b),bytes=len(b),head=head,catalog_rows=n,matched=match)
 with ThreadPoolExecutor(max_workers=4) as ex:out=dict(ex.map(one,paths.items()))
 save('fixture.json',{'catalog_commit':FIXREV,'files':out,'fixture_lock_sha256':sha((H/'fixture_screen.lock.json').read_bytes())});print([(k,x.get('catalog_rows'),[(k1['row'],k1['fields']) for k1 in (x.get('matched') or [])][:3]) for k,x in out.items()])
if __name__=='__main__':main()
