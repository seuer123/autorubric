"""Feasibility on already-enrolled queries. Reads only materials, preflight sizes and slot IDs."""
from hashlib import sha256
from pathlib import Path
import json
from codec import packed,nbytes,encode,decode,receipt
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent;INTAKE=ROOT/'oro_intake'
def read(p):return json.loads(p.read_bytes())
def digest(p):return sha256(p.read_bytes()).hexdigest()
def objhash(x):return sha256(packed(x).encode()).hexdigest()
def store(path,x):
    b=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists():assert path.read_bytes()==b,path
    else:path.write_bytes(b)

def restore(projected,native):
    by_id={e:v for e,r,v in native['events'] if r=='tool' and v.get('tool')=='compare' and isinstance(v.get('result'),dict) and isinstance(v['result'].get('compared'),list)}
    out=[]; used=set()
    for eid,role,text in projected['events']:
        if eid in by_id:
            prior=receipt(role,text);full=by_id[eid]
            assert prior['for']==full['for']
            if len(prior['result']['compared'])<len(full['result']['compared']):text=packed(full)
            assert json.loads(text)['result']['compared']==full['result']['compared']
            used.add(eid)
        out.append([eid,role,text])
    assert used==by_id.keys()
    return {**projected,'events':out}

def run():
    indices=read(ROOT/'score_index.json');roster=read(INTAKE/'roster.json')['source_order']
    check=read(INTAKE/'delivery.lock.json')['files']
    stage=read(ROOT/'scoring.lock.json')
    assert set(roster)=={s['task'] for s in indices} and len(roster)==8 and len(indices)==32
    table=[]; positions=[];bound={};native_rows=unique=0
    for t in roster:
        paths=[INTAKE/f'query_{kind}/{t}.json' for kind in ('projected','native')]
        for p in paths:assert digest(p)==check[str(p.relative_to(INTAKE))]
        old=restore(*map(read,paths));new=encode(old);back=decode(new)
        assert packed(old).encode()==packed(back).encode(),t
        assert [r[:2] for r in old['events']]==[r[:2] for r in new['events']]
        (HERE/'query').mkdir(exist_ok=True);store(HERE/f'query/{t}.json',new)
        bundle=[v for e,r,x in old['events'] if (v:=receipt(r,x))]
        rows=[x for b in bundle for x in b['result']['compared']]
        n=len(rows);u=len({packed(i) for i in rows});native_rows+=n;unique+=u
        item={'task':t,'events':len(old['events']),'compare_receipts':len(bundle),'row_occurrences':n,'distinct_rows':u,'shape_count':len(new['compare_dictionary']['fields']),'shared_nodes':len(new['compare_dictionary']['shared']),'string_values':len(new['compare_dictionary']['strings']),'query_before':nbytes(old),'query_after':nbytes(new),'original_query_sha256':objhash(old),'recovered_query_sha256':objhash(back),'factored_query_sha256':objhash(new)}
        for pos in [z for z in indices if z['task']==t]:
            pf_path=ROOT/'preflight/score'/f"{pos['score_id']}.json"; p=read(pf_path)
            assert p['packet_sha256']==pos['score_id'];bound[str(pf_path.relative_to(ROOT))]=digest(pf_path)
            before=p['prompt_utf8_bytes'];after=before-nbytes(old)+nbytes(new)
            positions.append({'task':t,'arm':pos['arm'],'old_packet_sha256':pos['score_id'],'before':before,'after':after,'limit':p['limit_bytes'],'fits_before':before<=p['limit_bytes'],'fits_after':after<=p['limit_bytes']})
        setrows=[x for x in positions if x['task']==t]
        item.update(before_prompt_range=[min(x['before'] for x in setrows),max(x['before'] for x in setrows)],after_prompt_range=[min(x['after'] for x in setrows),max(x['after'] for x in setrows)])
        table.append(item)
    return {'tasks':table,'positions':positions,'rows':native_rows,'task_local_distinct_rows':unique,'before_fits':sum(x['fits_before'] for x in positions),'after_fits':sum(x['fits_after'] for x in positions),'binding':{'scoring_lock':digest(ROOT/'scoring.lock.json'),'intake_delivery_lock':digest(INTAKE/'delivery.lock.json'),'score_index':digest(ROOT/'score_index.json'),'preflights':bound},'model_calls':0}
if __name__=='__main__':
    result=run();store(HERE/'results.json',result)
    for row in result['tasks']:print(row['task'],row['before_prompt_range'],row['after_prompt_range'])
    print('fits',result['before_fits'],result['after_fits'])
