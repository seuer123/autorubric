from collections import Counter
from sampling import D,V,REPO,read,sha,write,t,outcome
from qc_sensitivity import audit
def locked(path):
 for f,h in read(D/path)['files'].items():assert sha(D/f)==h
def matches(s,v):
 if s is None or v not in ('violated','satisfied','not_applicable'):return 'unresolved'
 return 'supported' if s==v else 'contradicted'
def report():
 locked('stage1.lock.json');locked('reading.lock.json')
 labelpath=V/'prospective/reference_study/labels.json';key=str(labelpath.relative_to(REPO));assert sha(labelpath)==read(V/'prospective/reference_study/reference.lock.json')['files'][key]
 refs={t(r):r for r in read(labelpath)['rows']};selections=read(D/'crosswalk.json')['rows'];blind={r['blind']:r for r in read(D/'blind_readings.json')['rows']};qc=audit()
 rows=[]
 for x in selections:
  ref=refs[t(x)];b=blind.get(x['blind']);assert (b is None)==(x['sealed'] is not None)
  primary=x['sealed'] if b is None else b['state'];sensitivity=qc['sensitivity'].get(x['blind'],primary)
  row={k:x[k] for k in ('task','query','endpoint','blind','candidate','coverage','disagree','sealed','sealed_basis')}
  row.update(source_primary=primary,source_conservative=sensitivity,reference=ref['state'],reader_states=ref['reader_states'],reference_resolution=ref['resolution'],
    stage1_binary=outcome(x,x['sealed']),primary_binary=outcome(x,primary),conservative_binary=outcome(x,sensitivity),
    primary_reference=matches(primary,ref['state']),conservative_reference=matches(sensitivity,ref['state']),
    exact_source_match={arm:(None if sensitivity is None else x[arm]==sensitivity) for arm in ('candidate','coverage')},
    basis=('blind_readings.json#'+x['blind'] if b else '../validation_source_audit/'+x['sealed_basis']),boundary=(b['boundary'] if b else 'Prior sealed same-query source witness; no secondary reading.'))
  rows.append(row)
 def summarize(s):
  return {'n':len(s),'tasks':len({r['task'] for r in s}),'stage1_binary':dict(Counter(r['stage1_binary'] for r in s)),'primary_binary':dict(Counter(r['primary_binary'] for r in s)),'conservative_binary':dict(Counter(r['conservative_binary'] for r in s)),'primary_source_known':sum(r['source_primary'] is not None for r in s),'conservative_source_known':sum(r['source_conservative'] is not None for r in s),'conservative_exact_agreement_with_resolved_reference':dict(Counter(r['conservative_reference'] for r in s))}
 return {'frame':{'tasks':12,'queries':24,'cells':48},'selected':{k:summarize([r for r in rows if r['disagree']==flag]) for k,flag in [('disagreements',True),('controls',False)]},'overall':summarize(rows),'rows':rows,'post_unblind_qc':qc}
if __name__=='__main__':write(D/'results.json',report())
