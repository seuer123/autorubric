from obtain import *
import ast
def main():
    assert sha(SOURCE/'eligibility.lock.json')=='85a62aeffb08390d40eee7e267aab7c3fcc4ee2f9c61380a51d4ad92d7f715d7'
    assert sha(SOURCE/'source_projections.lock.json')=='969c9921af02aedf4aa19c8328624edf93759bd5d628bd8b2e88c67edc08476e'
    for n in ('eligibility.lock.json','source_projections.lock.json'):
        for p,x in read(SOURCE/n)['files'].items():assert sha(EXP/p)==x
    elig=read(SOURCE/'eligibility.json');queue=read(SOURCE/'queue.json')['tasks']
    assert len(queue)==len(elig['tasks'])==10 and len(set(r['template_id'] for r in queue))==10
    assert [r['id'] for r in queue]==[r['task'] for r in elig['tasks']] and sum(r['admitted'] for r in elig['tasks'])==7
    rows=[]
    for r in elig['tasks']:
        identity=r.get('initial_and_run_identity') or {}
        rows.append({'task':r['task'],'template_id':r['template_id'],'rank':r['rank'],'admitted':r['admitted'],
         'scope_context_rationale':r['eligibility_reason'],'historical_strict':r.get('historical_strict',False),
         'query_action_overlap':identity.get('query_action_overlap'),'initial_state_tier':r.get('initial_state_tier')})
    save(HERE/'eligibility.json',{'tasks':rows})
    keys=read(SOURCE/'reference_keys.json');assert len(keys['records'])==40 and not keys['opened_reference_values']
    save(HERE/'reference_keys.json',{'official_source_sha256':CSVHASH,'records':keys['records']})
    original=(OLD/'execute.py').read_text();new=(HERE/'execute.py').read_text()
    assert original.replace('len(result)==96','len(result)==10*len(ARMS)*len(EP)')==new
    files=[HERE/p for p in ('analysis_plan.json','protocol.json','execute.py','obtain.py','freeze.py','eligibility.json','reference_keys.json')]
    files.extend(SOURCE/p for p in ('queue.json','reference_keys.json','eligibility.json','support_materials.json','query_materials.json','source_projections.lock.json','eligibility.lock.json','acquisition.json'))
    files.extend(OLD/p for p in ('execute.py','report.py','verify_metrics.py','analysis_plan.json','delivery.lock.json'))
    seal('source_binding.lock.json',files)
    seal('eligibility.lock.json',[HERE/'source_binding.lock.json',HERE/'eligibility.json',SOURCE/'eligibility.lock.json'])
if __name__=='__main__':main()
