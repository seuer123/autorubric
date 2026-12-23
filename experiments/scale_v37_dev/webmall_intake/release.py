"""Rebuild the four physically isolated, privacy-projected native release digests."""
from register import *
if __name__=='__main__':
 z=read(H/'native_index.json');reg=read(H/'registration.lock.json')
 for role,v in z.items():
  dest=H/'visible'/role
  for key,r in v['registered_native'].items():assert r['packet_sha256']==dig(dest/(key+'.json'))
  items={x.name:dig(x) for x in sorted(dest.glob('Webmall*.json'))};assert len(items)==6
  write(dest/'release.lock.json',{'registration_sha256':dig(H/'registration.lock.json'),'files':items,'model':reg['roles'][role]['model'],'role':role,'scope':'Six development tasks only; no official outcomes or hidden answer. Native result fields relevant to product evidence retained; customer/contact/card information and checkout free-form answer withheld. See source bindings and digests for auditable hashes.'})
