from pathlib import Path
import sys, json
from tables import transform, restore as unpack, wire, size
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
sys.path.append(str(EXP/'scale_v30_dev/compare_compaction'))
from audit import ROOT, INTAKE, read, digest, restore, store, objhash
TASKS=['TF8-composed-504221','TF8-composed-506082','TF8-composed-504741']
def main(tasks=TASKS):
    old_results=read(ROOT/'compare_compaction/results.json');old_lock=read(ROOT/'compare_compaction/delivery.lock.json')
    assert digest(ROOT/'compare_compaction/results.json')==old_lock['files']['results.json']
    inputs=read(INTAKE/'delivery.lock.json');slots=[];details=[]
    for t in tasks:
        pn=[INTAKE/f'query_{z}/{t}.json' for z in ('projected','native')]
        assert all(inputs['files'][str(p.relative_to(INTAKE))]==digest(p) for p in pn)
        original=restore(*map(read,pn));view=transform(original);back=unpack(view)
        assert wire(original)==wire(back),t
        target=HERE/'query'/f'{t}.json';target.parent.mkdir(exist_ok=True);store(target,view)
        past=next(row for row in old_results['tasks'] if row['task']==t)
        assert objhash(original)==past['original_query_sha256']
        values=[]
        for p in old_results['positions']:
            if p['task']!=t:continue
            after=p['before']-size(original)+size(view)
            values.append(after);slots.append({'task':t,'arm':p['arm'],'before':p['before'],'v30_factored':p['after'],'v31_readable':after,'cap':p['limit']})
        details.append({'task':t,'before_view':size(original),'readable_view':size(view),'original_sha256':objhash(original),'decoded_sha256':objhash(back),'readable_sha256':objhash(view),'rows':past['row_occurrences'],'events':past['events'],'ranges':[min(values),max(values)]})
        print(t,details[-1])
    return slots,details
if __name__=='__main__':
    slots,details=main()
    store(HERE/'results.json',{'positions':slots,'tasks':details,'fully_fits':sum(x['v31_readable']<=x['cap'] for x in slots),'models_run':0,'estimator':'Native locked full prompt prior size minus old query UTF-8 bytes plus new query UTF-8 bytes. Same position-specific unmodified rubric and instruction overhead.'})
