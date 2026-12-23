from listing_probe import *
import urllib.request,re
rows=json.loads((H/'kgcompass_listing.json').read_bytes())
def ranged(obj,start,end):
    url=S3+urllib.parse.quote(obj['key'],safe='/')+f'?audit_range={start}-{end}'
    req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}','If-Match':obj['etag'],'Accept-Encoding':'identity'})
    with urllib.request.urlopen(req,timeout=14) as res:
        assert res.status==206 and res.headers['Content-Range']==f"bytes {start}-{end}/{obj['size']}" and res.headers['ETag']==obj['etag'],(res.status,res.headers)
        b=res.read(end-start+2)
    assert len(b)==end-start+1
    return b
def raw_obj(obj):
    return ranged(obj,0,obj['size']-1)
