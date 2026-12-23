"""Preserve originally scheduled denominators when both registered attempts returned no score."""
from run import HERE,TASKS,ARMS,load,key,need,strict,lock,verify,save
import sys
sys.path.insert(0,str(HERE/'direction'))
import direction
def seal_terminal(explicit=False):
    folder=direction.HERE if explicit else HERE; validate=direction.verify if explicit else verify
    seal=direction.lock if explicit else lock;validate('design.lock.json')
    idx=load(folder/'score_index.json')
    rows=[];failed=[]
    for t in TASKS:
        for projection,methods in (idx[t].items() if explicit else [(None,idx[t])]):
            for a in ARMS:
                h=methods[a];p=load(folder/'score_inputs'/(h+'.json'));need(key(p)==h,'bad request')
                out=folder/'score_outputs'/(h+'.json')
                if out.exists():
                    r=load(out);need(r['packet_sha256']==h and r['output']==strict(r['raw'],'score',p) and not r['tool_events'],'successful receipt')
                    judgments=r['output']['judgments']
                else:
                    paths=sorted((folder/'attempts'/'score'/h).glob('*.json'));need(len(paths)==2 and all(load(f)['status']=='failed' for f in paths),'unfinished or undocumented job')
                    failed.append(h)
                    judgments=[dict(query=q['id'],endpoint=ep,state='missing',evidence=[],reason='Both registered attempts ended without an accepted response.') for q in p['queries'] for ep in p['input']['endpoints']]
                for j in judgments:
                    row=dict(task=t,arm=a,**j)
                    if explicit:row['projection']=projection
                    rows.append(row)
    need(bool(failed),'use original freeze for fully returned grid')
    save(folder/'predictions.json',{'rows':rows,'failed_jobs':sorted(set(failed))})
    seal('predictions.lock.json',[folder/'predictions.json',folder/'design.lock.json',HERE/'freeze_complete_grid.py']+list((folder/'score_outputs').glob('*.json'))+list((folder/'attempts/score').glob('*/*.json')))
    print('Sealed terminal jobs with missing predictions',failed)
if __name__=='__main__':seal_terminal('--explicit' in sys.argv)
