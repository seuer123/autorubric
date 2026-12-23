from obtain import *
def run(create=False):
    for n in ('source_binding','eligibility','design','generation','score_inputs','predictions','analysis_code','analysis'):
        verify(n+'.lock.json')
    files=[HERE/p for p in ('README.md','analysis.lock.json','analysis_code.lock.json','predictions.lock.json','design.lock.json','generation.lock.json','score_inputs.lock.json','source_binding.lock.json','eligibility.lock.json',
       'independent_check.json','independent.py','independent_source_check.json','source_check.py','seal_delivery.py','reproduce.py','report.py','costs.json','citation_audit.json','results.json','model_run.log')]
    files.extend(SOURCE/p for p in ('delivery.lock.json','expert_source.lock.json'))
    if create:seal('delivery.lock.json',files)
    verify('delivery.lock.json');print(sha(HERE/'delivery.lock.json'))
if __name__=='__main__':run('--create' in sys.argv)
