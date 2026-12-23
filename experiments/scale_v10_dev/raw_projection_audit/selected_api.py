"""Read a frozen selected ordered pair and common context; no reference or outcome I/O."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
FORMAL=HERE.parents[1]/'formal_v1/tool/materials'

def digest(data):return hashlib.sha256(data).hexdigest()

def canon(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()

def checked(path,expected):
    data=path.read_bytes()
    if digest(data)!=expected:raise ValueError('Material digest mismatch: '+path.name)
    return json.loads(data)

def load_selected(task,arm):
    """task accepts source ID or anonymous ID; arm is original_{coverage,policy} or expanded_{coverage,policy}."""
    lock=json.loads((HERE/'selected_api.lock.json').read_bytes())['files']
    bundle=checked(HERE/'selected_pairs.json',lock['selected_pairs.json'])
    matches=[t for t in bundle['tasks'] if task in (t['task'],t['alias'])]
    if len(matches)!=1:raise ValueError('Unregistered task')
    row=matches[0];detail=row['arms'][arm];base=checked(FORMAL/row['generation']['path'],row['generation']['sha256'])
    pool=list(base['support_pool'])
    if arm.startswith('expanded'):
        delta=checked(HERE/row['delta']['path'],row['delta']['sha256'])
        if delta['base_generation_sha256']!=row['generation']['sha256']:raise ValueError('Delta/base mismatch')
        pool.extend(delta['support_additions'])
    records={r['trajectory_id']:r for r in pool}
    selected=[records[i] for i in detail['ordered_pair']]
    if [digest(canon(r)) for r in selected]!=detail['projection_sha256']:raise ValueError('Selection byte mismatch')
    return {'objective':base['objective'],'policy':base['policy'],'endpoints':base['endpoints'],'support':selected}
