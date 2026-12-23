"""Stream pinned multirecord JSON; skip foreign records as opaque bytes and parse visible fields only for six registered tasks."""
from register import *
from privacy import project as sanitize
import sys,os,hashlib,re,urllib.request,urllib.parse,concurrent.futures,io
sys.path.insert(0,str(E/'scale_v27_dev/appworld_scope'))
from explorer import field_offsets
REG=read(H/'registration.lock.json');assert dig(H/'registration.lock.json')=='4baf3dc03f8ab45a3f1c4bc6a716572b3105ea37c321552f936e31ff3607d118'
TARGET={r['task'] for r in REG['registered']};BASE='https://raw.githubusercontent.com/wbsg-uni-mannheim/WebMall-Interfaces/'+REG['source_revision']+'/'
ID=re.compile(rb'(?m)^[ ]{0,12}"task_id"\s*:\s*"(Webmall_\w+_Task\d+)"\s*,')
def getrange(path,size,a,b):
 url=BASE+urllib.parse.quote(path,safe='/')+'?v37source_range='+str(a)+'-'+str(b)
 for i in range(4):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'registered-evidence-source','Accept-Encoding':'identity','Range':f'bytes={a}-{b}'}),timeout=28) as r:
    assert r.status==206 and r.headers['Content-Range']==f'bytes {a}-{b}/{size}'
    d=r.read(b-a+2); assert len(d)==b-a+1
    return d
  except (AssertionError,OSError):
   if i==3:raise
def obtain(role,v):
 size=v['bytes']; chunk=2*1024*1024; offsets=range(0,size,chunk)
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool: parts=list(pool.map(lambda a:getrange(v['path'],size,a,min(size,a+chunk)-1),offsets))
 buf=b''.join(parts); assert len(buf)==size and hashlib.sha1(b'blob '+str(size).encode()+b'\0'+buf).hexdigest()==v['git_blob']
 native={}; identity=[]
 for mt in ID.finditer(buf):
  key=mt[1].decode();identity.append(key)
  if key not in TARGET:continue
  assert key not in native
  st=buf.rfind(b'{',max(0,mt.start()-40),mt.start());assert st>=0 and not buf[st+1:mt.start()].strip()
  fs,en=field_offsets(buf,st);get=lambda k:json.loads(buf[slice(*fs[k])]); assert get('task_id')==key
  native_calls=[]
  for t in get('tool_calls'):
   val=t.get('tool_output_raw');raw=t.get('tool_arguments');native_calls.append({'call_id':t.get('tool_call_id'),'operation':t.get('tool_name'),'server':t.get('mcp_server'),'arguments':raw,'result_text':val})
  goal=get('task');public=get('raw_response')
  packet={'task':key,'role':role,'model':v['model'],'query_goal':goal,'calls':native_calls,'final_public':public,'source_binding':{'source_path':v['path'],'file_git_blob':v['git_blob'],'offset':st,'record_bytes':en-st,'record_sha256':sh(buf[st:en]),'goal_sha256':sh(goal.encode())}}
  dest=H/'visible'/role
  dest.mkdir(parents=True,exist_ok=True);write(dest/(key+'.json'),sanitize(packet))
  native[key]={'packet_sha256':dig(dest/(key+'.json')),'calls':len(native_calls),'goal_sha256':packet['source_binding']['goal_sha256']}
 return role,{'file_sha256':sh(buf),'source_git_blob':v['git_blob'],'transferred_bytes':size,'identity_count':len(identity),'distinct_identity_count':len(set(identity)),'registered_native':native,'missing_registered':sorted(TARGET-set(native)),'nonregistered_records_decoded':0}
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:ret=dict(ex.map(lambda pair:obtain(*pair),REG['roles'].items()))
 write(H/'native_index.json',ret);print([(k,len(z['registered_native']),z['missing_registered']) for k,z in ret.items()])
