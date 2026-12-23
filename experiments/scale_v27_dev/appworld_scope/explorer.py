"""Project the author's static Task Explorer to fixed IDs and app declarations only; no browser or script execution."""
from html.parser import HTMLParser
from urllib.request import Request,urlopen
from pathlib import Path
import base64,json,re,subprocess
from public_fields import plan,seal,D
SITE='https://appworld.dev/appworld/'
class ScriptRefs(HTMLParser):
    def __init__(self):super().__init__();self.inside=False;self.src=[];self.decoder=None
    def handle_starttag(self,t,a):
        if t=='script':
            self.inside=True;p=dict(a).get('src')
            if p:self.src.append(p)
    def handle_endtag(self,t):
        if t=='script':self.inside=False
    def handle_data(self,s):
        if self.inside and 'CryptoJS.enc.Base64.parse(encryptedTasks)' in s:
            self.decoder=re.search(r'const secretKey = "([^"]+)";',s)[1].encode()
            assert 'CryptoJS.mode.CBC' in s and 'task.apps.includes(app)' in s and 'task.apps.join' in s
def fetch(name,limit):
    with urlopen(Request(SITE+name,headers={'User-Agent':'appworld-archival-metadata-only'}),timeout=32) as r:
        assert r.geturl().startswith(SITE)
        b=r.read(limit+1);assert len(b)<=limit
        return b,{k:r.headers.get(k) for k in ('ETag','Last-Modified')}
# Skip opaque values using only JSON token boundaries. Never deserialize an instruction or program.
STR=re.compile(rb'"(?:[^"\\]++|\\.)*"')
S=re.compile(rb'\s*')
def space(data,i):return S.match(data,i).end()
def endvalue(data,i):
    i=space(data,i);c=data[i]
    if c==34:return STR.match(data,i).end()
    if c in (123,91):
        k=i+1;depth=1
        while depth:
            c=data[k]
            if c==34:k=STR.match(data,k).end();continue
            if c in (123,91):depth+=1
            elif c in (125,93):depth-=1
            k+=1
        return k
    m=re.match(rb'[^,\s\]}]+',data[i:]);return i+m.end()
def field_offsets(data,start):
    i=space(data,start);assert data[i]==123;i=space(data,i+1);fields={}
    while data[i]!=125:
        j=STR.match(data,i).end()
        name=json.loads(data[i:j]);i=space(data,j);assert data[i]==58
        a=space(data,i+1);b=endvalue(data,a);fields[name]=(a,b);i=space(data,b)
        if data[i]==44:i=space(data,i+1)
    return fields,i+1
def read_list(data,allowed,declared_keys):
    i=space(data,0);assert data[i]==91;i=space(data,i+1);rows={};seen=0
    while data[i]!=93:
        obj,i=field_offsets(data,i);seen+=1
        def read(k):
            a,b=obj[k];return json.loads(data[a:b])
        task=read('task_id')
        if task in allowed:
            v={k:read(k) for k in ('task_id','split','difficulty','apps','version','data_version','generator_id','domain','category') if k in obj}
            assert isinstance(v['apps'],list) and all(isinstance(a,str) and re.fullmatch('[a-zA-Z_0-9-]+',a) for a in v['apps'])
            assert task not in rows;rows[task]=v
            declared_keys.update(obj.keys())
        i=space(data,i)
        if data[i]==44:i=space(data,i+1)
    return rows,seen
def main():
    p=plan();ids=set(p['representative_variant'].values())
    page,pheader=fetch('task-explorer',100000)
    tags=ScriptRefs();tags.feed(page.decode());assert 'tasks.js' in tags.src and tags.decoder
    blob,bheader=fetch('tasks.js',3000000)
    token=re.fullmatch(rb'''\s*(?:var|let|const)\s+encryptedTasks\s*=\s*["']([A-Za-z0-9+/=\r\n]+)["'];?\s*''',blob)
    if not token:raise ValueError('Publisher resource shape changed')
    encrypted=base64.b64decode(token[1])
    released=subprocess.run(['openssl','enc','-d','-aes-128-cbc','-K',tags.decoder.hex(),'-iv',encrypted[:16].hex()],
                            input=encrypted[16:],stdout=subprocess.PIPE,check=True).stdout
    keys=set();rows,count=read_list(released,ids,keys)
    seal('explorer_fields.json',dict(page=SITE+'task-explorer',source=SITE+'tasks.js',html_sha256=D(page),payload_sha256=D(blob),page_headers=pheader,
         source_headers=bheader,public_ui_uses_apps_for_display_and_filter=True,artifact_task_rows_scanned_structurally=count,
         retained_task_metadata=rows,matched=len(rows),task_level_field_names_only=sorted(keys),
         selected_variant_ids=sorted(ids),private_or_task_text_deserialized=False))
    print('Matched selected IDs',len(rows),'of',len(ids),'scanned public static index slots',count)
    print('Application categories',[(k,('amazon' in x['apps']),x['apps']==['amazon'],len(x['apps']),x.get('split'),x.get('version')) for k,x in rows.items()])
if __name__=='__main__':main()
