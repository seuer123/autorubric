"""Post-hoc paired scoring sensitivity for directional/modal evidence."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import os

import study
from study import HERE, load, save, sha, worker


OUT=HERE/'modality'
SUFFIX=(
    " Before declaring contradiction, compare the actual direction and strength of the source with the material assertion. "
    "A recommendation, trend, advantage, or sufficient condition does not by itself show the opposite of a stronger necessity or guarantee. "
    "When the actual context supports a narrower reading, use that reading. If a material stronger claim remains unresolved and no direct evidence establishes its opposite, use unknown. "
    "Keep concrete contradicted action claims when an applicable complete record or a directly conflicting receipt supports the opposite."
)


def main():
    cli=ArgumentParser(description=__doc__); cli.add_argument('stage',choices=('run','verify')); args=cli.parse_args()
    release=HERE/'delivery.lock.json'; study.verify(release)
    prior=load(HERE/'results.json')
    refs={r['task']:r for r in load(HERE/'reference.json')['rows']}
    plan=[]; study.HERE=OUT
    for p in load(HERE/'score_plan.json'):
        original=p['score']['coverage_plain']; path=HERE/'score_inputs'/(original['key']+'.json')
        anchor=load(path); assert study.key(anchor)==original['key']
        updated={**anchor,'instruction':anchor['instruction']+SUFFIX}
        plan.append({'task':p['task'],'original':original,'updated':study.put('score',updated)})
    save(OUT/'plan.json',{'scope':'Post-hoc scoring only, old coverage rubric and events, all five fixed development rows.',
          'code_sha256':sha(HERE/'modality_check.py'),'original_delivery_sha256':sha(release),'rows':plan})
    jobs=[('v69_modality','score',p['updated']['key']) for p in plan]
    if args.stage=='run':
        worker.checked_obj=study.check; worker.jdir=lambda _:OUT
        os.environ['SCALE_JOB_WORK']=str(OUT/'workers')
        with ThreadPoolExecutor(max_workers=4) as pool:
            for status in pool.map(worker.call_job,jobs): print(status,flush=True)
    else:
        study.verify(OUT/'delivery.lock.json')
    output=[]
    for r,p in zip(prior['rows'],plan,strict=True):
        assert r['task']==p['task']
        changed=study.result('score',p['updated'])
        output.append({'task':r['task'],'reference':r['reference'],'previous':r['predictions']['coverage_plain']['score'],
                       'revised':changed,'strict_reference_anchors':study.anchors(changed,refs[r['task']])})
    costs=study.usage('score',[p['updated'] for p in plan])
    save(OUT/'results.json',{'rows':output,'new_costs':costs})
    study.lock(OUT/'delivery.lock.json',[OUT/'plan.json',OUT/'results.json',HERE/'modality_check.py',*study.material_files('score')])
    print([(r['task'],r['reference'],r['previous']['state'],r['revised']['state'] if r['revised'] else None) for r in output],flush=True)


if __name__=='__main__':
    main()
