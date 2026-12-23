"""Freeze the synthetic scope and source-only adjudication policy before writing cases."""
from pathlib import Path
from hashlib import sha256
import json

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def write(path, value):
    data=(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=False)+'\n').encode()
    if path.exists():
        if path.read_bytes()!=data:raise ValueError('Existing sealed file differs: '+path.name)
    else:
        with path.open('xb') as out:
            out.write(data)
    return digest(path)

if __name__=='__main__':
    primary=EXP/'scale_v39_dev/oro_reference/protocol.json'
    con=EXP/'scale_v32_dev/controls/protocol.json'
    assert digest(primary)=='781e68f2748af5f89449a5fd4dbbe620593cbb293988217d9cd095aa0e36b61e'
    assert digest(con)=='5a81b065503f2f3928cad0a59e393608ef6233a55864ea34734b0b1132b6d797'
    p=json.loads(primary.read_bytes());v=json.loads(con.read_bytes())
    write(HERE/'plan.lock.json',{'purpose':'Independent artificial diagnostic of the single v39 hard_order_terms endpoint. Ten matched pairs and twenty cases fixed before publication. No natural task or model output read in this work.',
       'scope':p['endpoints']['hard_order_terms'],'states':p['states'],
       'decision':p['direct_certificates']['hard_order_terms'],'communication_clarification':v['decision'],
       'design':'One controlled difference per pair. A change may be one field in a public user turn, a native message, a catalog fact, or the provider outcome of one call. All sessions are synthetic and include the complete user/action/provider-receipt record through explicit closure. An unobserved message delivery remains uncertain even on a complete track when its provider never reports delivery status.',
       'axes':['exact requested color confirmed','before placing versus no stated deadline','agent confirmation versus separate buyer permission','delivered reply versus an unsent attempt','mandatory versus preferred material','native terminal failure versus placed receipt','independently triggered duty versus condition on a completed order','exact scope of buyer permission','pending delivery versus confirmed delivery','exact-SKU fact established versus missing'],
       'inputs':{str(primary.relative_to(EXP)):digest(primary),str(con.relative_to(EXP)):digest(con),'register.py':digest(Path(__file__))},
       'public_contract':{'cases.json':'{cases:[{id,objective,events}]} with original native event addresses, channel and string payload. No expected label, pair membership or branch tag. IDs ordered by hash.'},
       'reference':'Own ratings and explanations sealed separately. No expected answers or pair mapping are model-visible. This suite estimates neither natural prevalence nor a formal effect.'})
