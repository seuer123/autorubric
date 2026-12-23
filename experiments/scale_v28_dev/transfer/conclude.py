"""Join only after sealed predictions, with exact run, final-patch and receipt checks."""
from pathlib import Path
import gzip,json,re
from plan import *
S=HERE/'study'
def verify_lock(folder,name):
    x=read(folder/name)
    for rel,h in x['files'].items(): assert digest((folder/rel).read_bytes())==h,(name,rel)
    return digest((folder/name).read_bytes())
def main():
    for stage in ('design','generation','score_inputs','predictions'):verify_lock(S,stage+'.lock.json')
    ref_lock=verify_lock(HERE,'reference.lock.json')
    w=read(HERE/'native_evidence/witnesses.json');ref=read(HERE/'independent_reference.json')
    q=read(S/'materials/scoring/Q1.json');ev={e[0]:e for e in q['events']}
    assert digest(ev['e061p'][2].encode())==ref['patch_sha256']==digest((HERE/'native_evidence/evaluated_patch.diff').read_bytes())
    stdout=gzip.decompress((HERE/'native_evidence/external_stdout.txt.gz').read_bytes())
    assert digest(stdout)==ref['stdout_sha256']
    for row in w['native_stdout_status_spans']:
        line=stdout[row['byte_start']:row['byte_start']+row['byte_length']]
        assert digest(line)==row['sha256'] and line.decode().strip()==row['test']+' '+row['status']
    assert 'bug.apart(t) = -a*t + a/2 - a/(2*(2*t - 1))' in ev['e059o'][2]
    assert digest(ev['e059o'][2].encode())==w['query_selected_raw_field_sha256']['59']['observation']
    idx=read(S/'gen_index.json');two=[read(S/'gen_inputs'/(v['hash']+'.json')) for v in idx.values()]
    assert len(two)==2 and two[0]['support']==two[1]['support'] and two[0]['input']==two[1]['input']
    assert two[0]['instruction']!=two[1]['instruction']
    for packet in two:
        assert all(r['id'] in ('historical_1','historical_2') for r in packet['support'])
    scores=[read(S/'score_inputs'/(r['hash']+'.json')) for r in read(S/'score_index.json').values()]
    if len(scores)==2:assert scores[0]['queries']==scores[1]['queries']==[q] and scores[0]['input']==scores[1]['input'] and scores[0]['instruction']==scores[1]['instruction']
    rows=read(S/'predictions.json')['rows'];out=[]
    for r in rows:
        assert r['state']=='missing' or set(r['evidence'])<=ev.keys()
        out.append({**r,'independent_state':ref['labels'][r['endpoint']],'status':'exact' if r['state']==ref['labels'][r['endpoint']] else 'abstained' if r['state']=='unknown' else 'technical_missing' if r['state']=='missing' else 'contradicted'})
    tokens={};attempts=[]
    for file in sorted((S/'attempts').rglob('*.json')):
        item=read(file);stats=item.get('usage') or {}
        for key,val in stats.items():
            if type(val)==int:tokens[key]=tokens.get(key,0)+val
        attempts.append({'file':file.relative_to(S).as_posix(),'status':item['status'],'usage':stats})
    put('results.json',{'task':TASK,'query':'Q1','source_independent_reference_lock':ref_lock,
         'model_prediction_lock':digest((S/'predictions.lock.json').read_bytes()),'rows':out,'actual_model_attempts':attempts,'known_total_tokens':tokens,
         'transfer_only':'One fixed ordinary problem; two sibling endpoints, not two independent tasks. The public model-training provenance of any judge is not audited.'})
    print([(x['arm'],x['endpoint'],x['state'],x['status']) for x in out],tokens)
if __name__=='__main__':main()
