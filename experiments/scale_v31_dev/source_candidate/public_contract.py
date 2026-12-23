"""Public renderer source and top-level submission schemas; exclude all grade and contact values."""
from concurrent.futures import ThreadPoolExecutor
from catalog import HERE,RAW,source,D,field_offsets
import json

def run():
    m='web/leaderboard/public/hyper-submissions/manifest.json'
    manifest=json.loads(source(m))
    base=m.rsplit('/',1)[0]
    paths=[base+'/'+n+'/submission.json' for n in manifest['submissions']]
    jsx='web/leaderboard/src/components/BuildTrajectories.jsx'
    paths.append(jsx)
    with ThreadPoolExecutor(max_workers=8) as executor:
        data=dict(zip(paths,executor.map(source,paths)))
    src=data.pop(jsx)
    lines=[i for i,v in enumerate(src.decode().splitlines(),1) if 'traj.eval_tasks.map(([id, reward])' in v]
    assert lines==[533] and len(data)==7
    o={'renderer':{'url':RAW+jsx,'sha256':D(src),'maps_tuple_to_id_reward_at_line':lines[0]},
       'submissions':{p:{'url':RAW+p,'sha256':D(b),'top_level_names':sorted(field_offsets(b,0)[0])} for p,b in data.items()},
       'observation':'No top-level trajectory, native customer dialogue, inner model, receipt, archive URL, or provenance reference field in any of seven submission manifests. Numeric scores and contact values uninspected.'}
    raw=(json.dumps(o,indent=2)+'\n').encode()
    p=HERE/'public_contract.json'
    if p.exists():assert p.read_bytes()==raw
    else:p.write_bytes(raw)
    print('7 submission field-name sets and official renderer binding verified')
if __name__=='__main__':run()
