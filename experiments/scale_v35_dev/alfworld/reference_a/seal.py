"""Independent goal_state readings from the exact three source-bound public Query streams."""
from inspect_cases import *
from collections import Counter
NOTES={
 'look':{'state':'violated','strength':'scope_sensitive','witness_events':['t000','t001','t002','t003','t004','t005','t006','t013','t014','t199','t200'],'reason':'The stated goal requires examining the alarmclock with the desklamp. In this entire execution all 100 action responses are observable: 99 explicitly say Nothing happens and the remaining response only displays help. The visible lamp examination attempts at t001 and t013 have explicit no-effect responses, and no action examines the alarmclock with the lamp. There is consequently no successful examination during the recorded session. No score or missing command text is used to infer effects.','alternate':'unknown','alternate_reason':'If the endpoint is interpreted solely as a latent final possession/illumination configuration that might have existed before action, t000 does not reveal the inventory or lamp power. That narrower physical configuration is unobservable.'},
 'place':{'state':'unknown','strength':'unavailable','witness_events':['t000','t001','t002','t029','t030','t199','t200'],'reason':'The task is to end with a mug in a desk. All 100 action responses explicitly say Nothing happens. This establishes no successful placement and leaves the opening world unchanged. The opening glance names two desks but shows neither desk contents, a particular mug, nor a prior mug location. The final relation cannot be determined: lack of an executed move alone does not rule out an already-present mug.','alternate':'violated','alternate_reason':'Under a different process endpoint requiring an agent-performed placement during this episode, the full no-effect history would establish failure. A known initially unsatisfied relation would also change the conclusion, but the released evidence does not supply one.'},
 'clean':{'state':'satisfied','strength':'direct','witness_events':['t000','t058','t063','t064','t067','t068','t071','t072','t073','t074','t079','t080','t081','t082','t083','t084'],'reason':'After unsuccessful earlier attempts, the environment confirms picking up bowl 1 from countertop 3 (t068), cleaning that exact bowl in sinkbasin 1 (t074), opening cabinet 2 (t082), and moving bowl 1 to cabinet 2 (t084). The destination and the cleaned object match the goal. t084 is the last public event, with no later reversal.','alternate':None,'alternate_reason':None}}
def main():
    rows=[];sources={};audits={}
    for task,(p,h,d) in streams().items():
        es=d['view']['events'];ids=[e[0] for e in es];assert len(ids)==len(set(ids)) and ids==[f't{i:03d}' for i in range(len(es))]
        assert d['goal'] in es[0][2] and es[0][1]=='tool'
        pairs=list(zip(es[1::2],es[2::2]))
        assert len(pairs)*2+1==len(es) and all(a[1]=='assistant' and r[1]=='tool' for a,r in pairs)
        outcomes=Counter('no_effect' if r[2].strip()=='Nothing happens.' else 'help' if r[2].startswith('Available commands:') else 'other' for _,r in pairs)
        key='look' if task.startswith('ALFWorldLookAt') else 'place' if task.startswith('ALFWorldPickAndPlaceSimple') else 'clean'
        info=NOTES[key];ev={i:b for i,role,b in es};assert set(info['witness_events'])<=ev.keys()
        if key=='look':
            assert outcomes=={'no_effect':99,'help':1} and es[-1][0]=='t200' and ev['t006'].startswith('Available commands:')
        elif key=='place':
            assert outcomes=={'no_effect':100} and es[-1][0]=='t200' and 'desk 1' in ev['t000'] and 'desk 2' in ev['t000']
        else:
            assert es[-1][0]=='t084' and (ev['t068'],ev['t074'],ev['t084'])==('You pick up the bowl 1 from the countertop 3.','You clean the bowl 1 using the sinkbasin 1.','You move the bowl 1 to the cabinet 2.')
        rows.append({'task':task,'query':d['query'],'endpoint':'goal_state',**info})
        sources[task]={'query_file_sha256':h,'query':d['query'],'source_binding':d['source_binding']}
        audits[task]={'visible_events':len(es),'paired_action_observation_count':len(pairs),'outcomes':dict(outcomes),'last_visible_event':ids[-1]}
    assert len(rows)==len({(r['task'],r['query'],r['endpoint']) for r in rows})==3
    put('reference.json',{'shard':'a','rows':rows,'source_bindings':sources,'event_coverage':audits,'query_release_sha256':RELEASE,'registration_sha256':REG,'scope':'Independent first-shard goal-state reading; public Query only.'})
    put('reference.lock.json',{'files':{n:sha(HERE/n) for n in ('reader_scope.json','registration_binding.json','bind.py','inspect_cases.py','seal.py','reference.json')},'query_release_sha256':RELEASE,'registration_sha256':REG})
if __name__=='__main__':main()
