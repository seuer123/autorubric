"""Strictly merge an explicitly split failed job, preserving its original output."""
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.revalidation_jobs import BASE, ROOT, load, save, sha
from lab.revalidation import STATES


def merge():
    task='pytest-dev__pytest-5809'; folder=BASE/'jobs'/task
    original_request=load(folder/'query_check/request.json')
    original_packet=load(folder/'query_check/packet.json')
    original_output=folder/'query_check/output.json'
    failed=load(original_output)
    if failed.get('status')!='failure' or failed['judgments']:
        raise ValueError('Recovery restricted to the declared empty failed attempt')
    seen, judgments, reads, output_hashes=set(),[],[],{}
    common=deepcopy(original_packet);common.pop('trajectories')
    for i in range(1,5):
        sub=folder/('query_check_retry_'+str(i))
        req,packet,result=(load(sub/f) for f in ('request.json','packet.json','output.json'))
        if result.get('status')=='failure':raise ValueError('subjob failed')
        if req['instruction']!=original_request['instruction'] or req['requested_model']!=original_request['requested_model']:
            raise ValueError('retry instructions/model changed')
        if req['input_sha256']!=sha(sub/'packet.json'):raise ValueError('retry packet changed')
        rest=deepcopy(packet);trajectories=rest.pop('trajectories')
        if rest!=common or len(trajectories)!=1:raise ValueError('unexpected retry input')
        trajectory=trajectories[0];tid=trajectory['id']
        if trajectory!=original_packet['trajectories'][i-1] or tid in seen:
            raise ValueError('Query changed or repeated')
        seen.add(tid)
        expected={(cid,tid,c['requirement_id']) for cid,cs in packet['rubrics'].items() for c in cs}
        rows=result['judgments']
        keys=[(r['candidate'],r['trajectory_id'],r['requirement_id']) for r in rows]
        if len(keys)!=len(set(keys)) or set(keys)!=expected:raise ValueError('retry grid incomplete')
        event_ids={e['id'] for e in trajectory['events']}
        if any(r['state'] not in STATES or any(e not in event_ids for e in r.get('evidence',[])) for r in rows):
            raise ValueError('invalid state or event citation')
        judgments.extend(rows);reads.append({'output_path':str(sub/'output.json'),'read_manifest':result.get('read_manifest')})
        output_hashes[str((sub/'output.json').relative_to(ROOT))]=sha(sub/'output.json')
    destination=BASE/'recoveries'/(task+'_query_check_merged.json')
    if destination.exists():raise ValueError('do not overwrite merged scoring result')
    save(destination,{'task_id':task,'status':'completed_via_split_retry','judgments':judgments,
                      'read_manifest':reads,'limitations':['Original four-Query worker failed without scores and remains preserved.',
                      'Four fresh same-model workers received one Query each; batching differs from other tasks.']})
    manifest=BASE/'execution_resolutions.json'
    resolutions=load(manifest) if manifest.exists() else {}
    key=task+'/query_check'
    if key in resolutions:raise ValueError('resolution already exists')
    resolutions[key]={'original_output_sha256':sha(original_output),
                      'resolved_output':str(destination.relative_to(ROOT)),
                      'resolved_output_sha256':sha(destination),'subjob_output_sha256':output_hashes,
                      'reason':'Documented context-capacity failure, complete fixed Query set, no outcome-dependent choice.'}
    save(manifest,resolutions)
    print('Merged',len(judgments),'judgments; original failure retained.')


if __name__=='__main__':merge()
