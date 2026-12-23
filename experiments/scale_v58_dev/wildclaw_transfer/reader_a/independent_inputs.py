from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from urllib.request import urlopen
import hashlib
from pathlib import Path
import lane

def read_registered(task,relative):
    row=lane.allowed()[task]
    r=next(x for x in row['expected_files'] if x['relative_path']==relative)
    folder,suffix=task.split('_task_')
    path=f'workspace/{folder}/task_{suffix}/{relative}'
    url='https://huggingface.co/datasets/internlm/WildClawBench/resolve/9de43d88f7ccba3a246d61b38f05a5a4e4d95ccf/'+quote(path)
    with urlopen(url,timeout=30) as res:b=res.read(r['bytes']+1)
    assert len(b)==r['bytes'] and hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==r['git_blob']
    return b,{'relative_path':relative,'source_bytes':len(b),'git_blob':r['git_blob'],'sha256':lane.sha(b)}
