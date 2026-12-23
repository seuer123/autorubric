"""Read a common registered task object only; inspect allowed goal, agent answer and native tool evidence."""
from rangeprobe import *
import sys
sys.path.insert(0,str(H.parents[1]/'scale_v27_dev/appworld_scope'))
from explorer import field_offsets
def safe_one(pair):
 role,spec=pair
 _,b=part(pair)
 start=re.search(rb'"results"\s*:\s*\[\s*(\{)',b).start(1)
 cols,end=field_offsets(b,start); get=lambda k:json.loads(b[slice(*cols[k])])
 task=get('task_id');assert task==REG['registered_task']
 goal=get('task'); ans=get('raw_response'); calls=get('tool_calls')
 # Values from other rows, publisher evaluator fields and full raw chat repr are never accessed.
 return role,dict(start=start,end=end,calls=calls,goal=goal,answer=ans,prefix_sha256=sha(b),original_record_sha256=sha(b[start:end]),keys=sorted(cols))
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=4) as ex:d=dict(ex.map(safe_one,REG['roles'].items()))
