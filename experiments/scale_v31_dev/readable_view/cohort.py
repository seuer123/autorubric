"""Apply the same transformation to the full preregistered set, including initial over-limit positions."""
from measure import HERE,INTAKE,read,main,store,digest
from verify import verify
def build():
    roster=read(INTAKE/'roster.json')['source_order'];assert len(roster)==len(set(roster))==8
    slots,tasks=main(roster)
    store(HERE/'cohort_results.json',{'positions':slots,'tasks':tasks,'fully_fits':sum(s['v31_readable']<=s['cap'] for s in slots),'model_calls':0,'codec_sha256':digest(HERE/'tables.py'),'registered_order':roster})
    validation=verify(roster,'cohort_results.json')
    store(HERE/'cohort_validation.json',validation)
    return validation
if __name__=='__main__':
    for r in build():print(r['task'],r['roundtrip_same'],r['verified_native_rows'])
