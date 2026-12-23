"""Trace every historical source pointer and run metamorphic controls without inference."""
from collections import Counter
from cli import D,E,L,h,sha,save,verify_lock,cohorts,queries
from corrected import run,semantic_value
from safe_compile import compile_checked,keep
from program import compile_program
from test_program import run_all
from demo import build
def at(v,path):
 for x in path.split('/')[1:]:v=v[int(x)] if isinstance(v,list) else v[x]
 return v
def audit():
 for tag in ('mechanism','compiled','witnesses','results'):verify_lock(D/(tag+'.lock.json'))
 V=D/'corrected'
 for tag in ('witnesses','results'):
  for f,dig in L(V/(tag+'.lock.json'))['files'].items():assert sha(V/f)==dig
 assert build();run_all()
 assert semantic_value('pending (item modified).')==semantic_value('pending (item modified)') and semantic_value('pending')!=semantic_value('return requested')
 assert not keep({'id':'negative','section':'Return delivered order','text':'The refund must either go to the original payment method, or an existing gift card, or an external bank account.'})
 assert not keep({'id':'negative','section':'Agent policy','text':'Before taking consequential actions that update the database (cancel, modify, return, exchange), you do not need explicit user confirmation (yes) to proceed.'})
 specs=L(D/'compiled.json');arms=L(V/'replays.json');sources={tag:base for tag,base,_ in cohorts()};codes={};support_links=0;query_links=0
 for row in specs:
  m=L(E/row['source']);assert sha(E/row['source'])==row['input_hash'];by={s['trajectory_id']:s for s in m['support_pool']};ss=[by[k] for k in row['support']]
  code=compile_checked(m['policy'],m['endpoints'],ss,row['arm']=='candidate');assert code==L(D/row['file']);codes[row['task'],row['arm']]=code
  for rule in code['rules']:
   assert rule['clause_id'] in {p['id'] for p in m['policy']}
   for name,v in rule['bound_by'].items():
    support_links+=1;assert v['support'] in row['support'];s=by[v['support']]['events'];ids=[x['id'] for x in s]
    for k in ('call','receipt','before','proposal','reply'):
     if k in v:assert v[k] in ids
    call=s[ids.index(v['call'])];receipt=s[ids.index(v['receipt'])];assert ids.index(v['call'])+1==ids.index(v['receipt'])
    assert call['tool']==rule['parameters']['tool']==receipt['tool'] and v['identity_field'] in call['arguments']
 for row in arms:
  code=codes[row['task'],row['arm']]
  q,ev,p=next(x for x in queries(row['cohort'],sources[row['cohort']],row['task']) if x[0]==row['query'])
  assert h(ev)==row['same_query_events_hash'] and sha(p)==row['query_file_hash']
  result=run(code,ev);assert result['endpoint_states']==row['endpoint_states'] and result['local_relations']==row['local_relations']
  for hit in result['local_relations']:
   assert any(r['clause_id']==hit['clause_id'] and r['opcode']==hit['rule'] for r in code['rules'])
   for ptr in hit['evidence']:
    val=at({'events':ev},ptr['pointer']);j=int(ptr['pointer'].split('/')[2]);assert ptr['event']==ev[j]['id'] and j<=next(ii for ii,x in enumerate(ev) if x['id']==hit['event']);query_links+=1
 qids={r['query'] for r in arms};assert len(qids)==130 and len(arms)==520
 corrected=L(V/'changed_local_facts.json');return {'tasks':65,'compiled_programs':len(specs),'source_bound_instructions_verified':support_links,'single_query_arm_replays':len(arms),'endpoint_positions':2*len(arms),'query_source_pointers_verified':query_links,'public_statement_parser_repaired_distinct_events':len({(r['query'],r['event'])for r in corrected}),'new_model_calls':0,'synthetic_cross_composition':True,'grammar_hardening_changes_to_archived_programs':0}
if __name__=='__main__':
 print(audit());save(D/'execution_audit.json',audit())
