from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET
import json,urllib.parse
from survey import H,read,sha
S3='https://swe-bench-submissions.s3.amazonaws.com/'
NS='{http://s3.amazonaws.com/doc/2006-03-01/}'
def inventory(prefix,delimiter=None):
    query={'list-type':2,'prefix':prefix,'max-keys':100}
    if delimiter:query['delimiter']=delimiter
    url=S3+'?'+urllib.parse.urlencode(query)
    raw=read(url,300_000);root=ET.fromstring(raw)
    return {'url':url,'sha256':sha(raw),'truncated':root.findtext(NS+'IsTruncated')=='true',
        'objects':[{'key':e.findtext(NS+'Key'),'size':int(e.findtext(NS+'Size')),'etag':e.findtext(NS+'ETag')} for e in root.findall(NS+'Contents')],
        'dirs':[e.findtext(NS+'Prefix') for e in root.findall(NS+'CommonPrefixes')]}
if __name__=='__main__':
    s=json.loads((H/'survey.json').read_bytes()); print([(r['run'],r['status']) for r in s['rows'] if r['status']!='ok'])
    run='20250619_KGCompass_claude-3.5-sonnet-20241022';task='sympy__sympy-11897'
    checks=[('lite/'+run+'/', '/'),(f'lite/{run}/trajs/{task}',None),(f'lite/{run}/logs/{task}',None)]
    with ThreadPoolExecutor(max_workers=3) as ex:rows=list(ex.map(lambda t:inventory(*t),checks))
    print(json.dumps(rows,indent=2)[:4000]);(H/'kgcompass_listing.json').write_text(json.dumps(rows,indent=2)+'\n')
