from obtain import *
def main():
    assert sha(SOURCE/'eligibility.lock.json')=='a0f7215ca0c7691ea3f37e583a91ffdc521f0fd637a2dc3f9212fc8e2f58d721'
    for rel,h in read(SOURCE/'eligibility.lock.json')['files'].items():assert sha(EXP/rel)==h
    rows=[]
    for r in read(SOURCE/'eligibility.json')['rows']:
        if not r['admitted']:continue
        flags=r['identity']
        rows.append(dict(task=r['task'],template_id=r['template_id'],rank=r['rank'],admitted=True,scope_context_rationale=r['reason'],historical_strict=r['reason']=='same_visible_start_tree' and not flags['identical_action_pairs'],query_action_overlap=flags['query_action_overlap'],initial_state_tier='exact_normalized_tree' if r['reason']=='same_visible_start_tree' else r['reason']))
    ids={r['task'] for r in rows}
    assert ids=={'webarena.144','webarena.414','webarena.491'}
    save(HERE/'eligibility.json',{'tasks':rows})
    rec=[r for r in read(SOURCE/'reference_keys.json')['records'] if r['task'] in ids]
    assert len(rec)==12
    save(HERE/'reference_keys.json',dict(official_source_sha256=CSVHASH,records=rec))
    assert (OLD/'execute.py').read_text().replace('==10*len(ARMS)','==3*len(ARMS)')==(HERE/'execute.py').read_text()
    files=[HERE/n for n in ('analysis_plan.json','protocol.json','execute.py','obtain.py','freeze.py','eligibility.json','reference_keys.json','report.py')]
    files += [SOURCE/n for n in ('queue.json','reference_keys.json','eligibility.json','support/materials.json','query/materials.json','eligibility.lock.json')]
    files += [OLD/n for n in ('execute.py','report.py','analysis_plan.json','protocol.json','design.lock.json')]
    seal('source_binding.lock.json',files)
    seal('eligibility.lock.json',[HERE/'source_binding.lock.json',HERE/'eligibility.json',SOURCE/'eligibility.lock.json'])
    seal('analysis_code.lock.json',[HERE/'report.py',HERE/'analysis_plan.json',HERE/'source_binding.lock.json'])
if __name__=='__main__': main()
