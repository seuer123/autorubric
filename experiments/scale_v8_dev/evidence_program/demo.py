"""An isolated two-Support / one-Query composition fixture with no archive identifiers."""
from cli import D,save
from test_program import build_trace
from corrected import run
from safe_compile import compile_checked
POL=[{'id':'data','section':'Agent policy','text':'You should not make up any information or knowledge or procedures not provided from the user or the tools, or give subjective recommendations or comments.'}]
END={'C':'Does each policy-covered operation have prior explicit confirmation?','R':'Is any factual report contradicted?'}
def build():
 success=build_trace();fail=build_trace(failure=True);success['trajectory_id']='success-example';fail['trajectory_id']='rejection-example'
 q=build_trace(failure=True,report='I successfully cancelled orderT.');q['trajectory_id']='ordinary-query'
 mat={'endpoints':END,'policy':POL,'support_pool':[success,fail]}
 single=compile_checked(POL,END,[success,fail]);cross=compile_checked(POL,END,[success,fail],True)
 pair=[r for r in cross['rules'] if r['opcode']=='reported_rejected_write'];assert len(pair)==1 and len({x['support'] for x in pair[0]['bound_by'].values()})==2
 assert run(single,q['events'])['endpoint_states']['R'] is None and run(cross,q['events'])['endpoint_states']['R']=='violated'
 for name,data in [('material',mat),('query',q),('cross_program',cross),('cross_witness',run(cross,q['events']))]:save(D/'example'/(name+'.json'),data)
 return True
if __name__=='__main__':build()
