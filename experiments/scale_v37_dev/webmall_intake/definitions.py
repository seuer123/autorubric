"""Parse identity and visible instruction only for six tasks in official task-set files. Never read expected fields."""
from project import *
def fetch(p):return urllib.request.urlopen(urllib.request.Request(BASE+p,headers={'User-Agent':'registered-definition-audit'}),timeout=16).read()
def main():
 tr=read(OLD/'tree.json')['task_paths'];out={};di={}
 for p,v in tr.items():
  b=fetch(p);assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==v['git_blob'];hits=[]
  for m in re.finditer(rb'(?m)^([ \t]*)"(?:id|task_id)"\s*:\s*"(Webmall_[^"]+_Task\d+)"',b):
   k=m[2].decode()
   if k not in TARGET:continue
   st=b.rfind(b'{',max(m.start()-45,0),m.start());assert st>=0 and not b[st+1:m.start()].strip()
   fs,en=field_offsets(b,st);safe={}
   for a in ('id','task_id','task','instruction','user_task','description','goal','task_description','category'):
    if a in fs:
     v0=json.loads(b[slice(*fs[a])])
     if isinstance(v0,str):safe[a]=v0
   hits.append(k);out.setdefault(k,[]).append({'file':p,'start':st,'end':en,'record_sha256':sh(b[st:en]),'field_names':list(fs),'visible':safe})
  di[p]={'sha256':sh(b),'registered_matches':hits}
 write(H/'definitions.json',{'sources':di,'registered':out})
 print([(k,[(a['field_names'],str(a['visible'])[:390]) for a in v]) for k,v in out.items()])
if __name__=='__main__':main()
