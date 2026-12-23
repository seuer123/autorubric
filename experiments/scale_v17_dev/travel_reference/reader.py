import sys,re,json,zipfile
from pathlib import Path
H=Path(__file__).resolve().parent;S=H.parent/'source_candidate';sys.path.insert(0,str(S))
import audit as a
def allrows():
    src=json.loads((S/'sources.json').read_bytes())
    bb=(a.CACHE/'tools.py').read_bytes();assert a.h(bb)==src['domain_files']['state_bench/domains/travel/tools.py']['sha256']
    tools={x.decode() for x in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"',bb)}
    ts=json.loads((S/'audit.json').read_bytes())['tasks']
    for t in ts:
        if t['task'].split('-')[0] not in {'30','31','35','48','115'}:continue
        assert t['query']==['48-5','51-5']
        for j,z in enumerate(t['query'],1):
            r=t['roles'][z];fn=a.ZCACHE/f"submission-{r['submission']}.zip";assert a.h(fn.read_bytes())==src['archives'][str(r['submission'])]['sha256']
            with zipfile.ZipFile(fn) as zp:raw=zp.read(r['member'])
            assert a.h(raw)==r['raw_sha256'] and a.inspect(raw,tools)['visible_sha256']==r['visible_sha256']
            d=a.Document(raw);field=d.fields();out=[]
            for i,v in enumerate(d.array(field['conversation']),1):
                b=d.fields(v[0]);rol=d.scalar(b['role']);msg=d.scalar(b['content']) or '';cs=[]
                if 'tool_calls' in b and raw[b['tool_calls'][0]]==91:
                    for k,n in enumerate(d.array(b['tool_calls']),1):
                        c=d.fields(n[0]);name=d.scalar(c['name'])
                        if name in tools:cs.append({'id':f'E{i}.B{k}','tool':name,'args':a.decode(d,c['arguments']),'ret':a.decode(d,c['result'])})
                out.append({'id':f'E{i}','role':rol,'msg':msg.replace('[TASK_DONE]','').strip(),'calls':cs})
            yield t['task'],f'Q{j}',r,out
if __name__=='__main__':
 for task,q,r,turns in allrows():
  if task.split('-')[0] not in sys.argv[1:]:continue
  print('\n',task,q)
  for t in turns:
   print(t['id'],t['role'],' '.join(t['msg'].split())[:620],[(c['id'],c['tool']) for c in t['calls']])
