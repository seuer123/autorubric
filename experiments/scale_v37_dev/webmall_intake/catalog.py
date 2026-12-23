"""Screen the public product fixtures independently of agent answers for the six registered needs."""
from register import *
from urllib.request import urlopen,Request
from html import unescape
from concurrent.futures import ThreadPoolExecutor
import io,csv
FIXREV='2697d35cdfcfedcf1ade89b7ad86722db8daa8a7';BASE='https://raw.githubusercontent.com/wbsg-uni-mannheim/WebMall/'+FIXREV+'/'
def scrub(s):return ' '.join(unescape(re.sub('<[^>]+>',' ',s or '')).split())
def rows_for(p):
 i=int(re.search(r'webmall_(\d)',p)[1]);src=read(OLD/'fixture.json')['files'][p];u=BASE+p
 with urlopen(Request(u,headers={'User-Agent':'registered-target-catalogue-audit'}),timeout=25) as res:b=res.read()
 assert sh(b)==src['sha256']
 vals=[];n=0
 for n,r in enumerate(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))),1):
  title=scrub(r['Name']);name=title.lower();desc=' '.join(scrub(r.get(k)) for k in ('Short description','Description'));t=(title+' '+desc).lower()
  kinds=[]
  if 'bose' in name and ('quietcomfort' in name or 'quiet comfort' in name):kinds.append('cheapest')
  if 'watch' in name and (re.search(r'\b(strap|band|loop|bracelet)\b',name) or 'watchband' in name) and ('orange' in t):kinds.append('strap')
  if 'keyboard' in name or 'corsair' in name and '5000d' in name:kinds.append('visual')
  if 'gamemax' in name and re.search('iceb[ue]rg',name):kinds.append('cart')
  if ('trust' in name or 'tk-350' in name) and re.search(r'tk.?350',name):kinds.append('checkout')
  if ('asrock' in name or 'phantom gaming' in name) and 'b550' in name and 'phantom' in name:kinds.append('end_to_end')
  if not kinds:continue
  if ('strap' in kinds or 'visual' in kinds): snippets=[m.group().strip()[:200] for m in re.finditer(r'(?i).{0,45}\b(?:series\s*6|watch\s*6|orange|white|black)\b.{0,40}',desc)][:12]
  else:snippets=[]
  vals.append(dict(shop=i,row=n,id=r['ID'],title=title,price=r.get('Regular price'),sale_price=r.get('Sale price'),published=r.get('Published'),in_stock=r.get('In stock?'),families=kinds,description_evidence=snippets))
 return p,dict(sha256=sh(b),catalog_rows=n,selected=vals)
if __name__=='__main__':
 spec={'previous_fixture_sha256':dig(OLD/'fixture.json'),'rules':'Frozen before scanning source CSV. Find published name candidates for named models by brand and distinctive part-family token, retaining nearby models to inspect overmatching. Build a broad keyboard/case title set for visual matching; search product title and public description for orange for the watch band/strap family. Store native item/price and short source snippets. No benchmark gold lists, images or customer/payment fields. Confirm source item, variant and stock scope; unresolved aliases or stylistic best-fit explicitly unknown.','subsets':['cheapest','strap','visual','cart','checkout','end_to_end']}
 write(H/'catalog_screen.lock.json',spec)
 ps=sorted(read(OLD/'fixture.json')['files'])
 with ThreadPoolExecutor(max_workers=4) as pool:rs=dict(pool.map(rows_for,ps))
 write(H/'catalog.json',{'release':FIXREV,'sources':rs,'screen_sha256':dig(H/'catalog_screen.lock.json')})
 print([(k,x['catalog_rows'],len(x['selected'])) for k,x in rs.items()])
