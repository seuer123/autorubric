"""Score locked projection and polarity controls against the same verified 20 external cells."""
from pathlib import Path
from collections import Counter
import json
import sys
import run
from run import HERE,ARMS,TASKS,old,load,save,key,need,nbytes,score_input,change,payload_bytes,strict
sys.path.insert(0,str(HERE/'direction'))
import direction as direct
from analyze import summary

def join(name,rows,labels):
    out=[]
    for r in rows:
        need((r['task'],r['query'],r['endpoint']) in labels,'label key')
        out.append({**r,'condition':name,'reference':labels[r['task'],r['query'],r['endpoint']]})
    need(len(out)==40 and len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in out})==40,'condition grid')
    return out
def summary_with_missing(rows):
    out=summary(rows)
    known=[r for r in rows if r['reference'] is not None]
    out['missing_predictions']=sum(r['state']=='missing' for r in known)
    out['returned_on_known']=len(known)-out['missing_predictions']
    return out
def table(rows,group):
    return {a:{ep:summary_with_missing([r for r in rows if r['condition']==group and r['arm']==a and r['endpoint']==ep]) for ep in ('success','side_effect')} for a in ARMS}
def bytes_and_usage(base,idx):
    per_call=[]; counts={}; virtual_totals=Counter()
    for t,projection,arm,h in idx:
        p=load(base/'score_inputs'/(h+'.json'));op=base/'score_outputs'/(h+'.json');a=[load(f) for f in sorted((base/'attempts/score'/h).glob('*.json'))]
        if op.exists():
            o=load(op)
            need(o['packet_sha256']==h==key(p) and o['output']==strict(o['raw'],'score',p) and len(a)==o['attempt'] and a[-1]['usage']==o['usage'],'bind charge to job')
        else:
            need(key(p)==h and len(a)==2 and all(x['status']=='failed' for x in a),'terminal missing accounting')
        d=Counter(physical_or_logical_requests=1,attempts=len(a),failed_attempts=sum(r['status']!='ok' for r in a),unmetered_attempts=sum(not r['usage'] for r in a),user_wire_bytes=sum(len(payload_bytes(p)) for r in a))
        for record in a:d.update(record['usage'])
        counts[h]=d;virtual_totals.update(d)
        per_call.append({'task':t,'projection':projection,'arm':arm,'packet_sha256':h,'attempts':a,'wire_bytes':len(payload_bytes(p))})
    total=Counter()
    for c in counts.values():total.update(c)
    return {'physical_totals':dict(total),'logical_totals':dict(virtual_totals),'requests':per_call}
def contrasts(rows,one,two,arm1,arm2):
    matched={}
    for ep in ('success','side_effect'):
        a={r['task']:r for r in rows if r['condition']==one and r['arm']==arm1 and r['endpoint']==ep}
        b={r['task']:r for r in rows if r['condition']==two and r['arm']==arm2 and r['endpoint']==ep}
        need(set(a)==set(b)==set(TASKS),'matched tasks')
        gain=[];loss=[];diff=[]
        for t in TASKS:
            x,y=a[t],b[t]; gold=x['reference'];need(gold==y['reference'],'consistent labels')
            if x['state']!=y['state']:
                diff.append({'task':t,'reference':gold,'before':x['state'],'after':y['state']})
                if gold is not None:
                    if x['state']==gold:loss.append(t)
                    elif y['state']==gold:gain.append(t)
        matched[ep]={'differences':diff,'gains':gain,'losses':loss,'net_correct':len(gain)-len(loss)}
    return matched
def build(full):
    old.verify('analysis.lock.json');old.verify('review.lock.json')
    run.verify('design.lock.json');run.verify('predictions.lock.json')
    fixed=load(old.HERE/'results.json');labels={(r['task'],r['query'],r['endpoint']):r['reference'] for r in fixed['reference_cells']}
    need(len(labels)==20,'external grid')
    idx=load(HERE/'score_index.json');rows=join('old_projection_old_judge',[r for r in fixed['rows'] if r['arm'] in ARMS],labels)
    rows+=join('new_projection_old_judge',load(HERE/'predictions.json')['rows'],labels)
    usage={'projection_only_new_score_jobs':bytes_and_usage(HERE,[(t,'state_changes',a,h) for t,arms in idx.items() for a,h in arms.items()])}
    visibility={}
    for t in TASKS:
        d=old.materials('web',t,query=True);raw=d['queries'][0];pold=old.projection(raw,'web',query=True);pnew,audit=change(raw)
        for a in ARMS:
            oldp=load(score_input(a,t));newp=load(HERE/'score_inputs'/(idx[t][a]+'.json'))
            need(oldp==dict(newp,queries=[pold]) and newp['queries']==[pnew] and nbytes(pnew)<=nbytes(pold) and len(payload_bytes(newp))<=len(payload_bytes(oldp)),'projection delta')
        if t=='webarena.586':
            for name,obj in [('full',[ [e['id'],e['role'],e['text']] for e in raw['events']]),('original',pold['events']),('state_changes',pnew['events'])]:
                txt=next(x for i,_,x in obj if i=='p013o');visibility[name]=dict(has_submission_ack='submitted your review for moderation' in txt.lower(),has_timeout='TimeoutError' in txt,excerpts=[s.strip()[:300] for s in txt.splitlines() if 'submitted your review for moderation' in s.lower() or 'TimeoutError' in s])
    comparisons={}
    for a in ARMS:comparisons['projection_effect_original_judge_'+a]=contrasts(rows,'old_projection_old_judge','new_projection_old_judge',a,a)
    if full:
        direct.verify('design.lock.json');direct.verify('predictions.lock.json')
        drows=load(direct.HERE/'predictions.json')['rows'];dx=load(direct.HERE/'score_index.json')
        for proj,label in [('original','old_projection_new_judge'),('state_changes','new_projection_new_judge')]:
            rows+=join(label,[r for r in drows if r['projection']==proj],labels)
            for t in TASKS:
                for a in ARMS:
                    oldp=load(score_input(a,t)) if proj=='original' else load(HERE/'score_inputs'/(idx[t][a]+'.json'))
                    explicit=load(direct.HERE/'score_inputs'/(dx[t][proj][a]+'.json'))
                    need(explicit==dict(oldp,instruction=oldp['instruction']+' '+direct.ADDITION),'only judge mapping may change')
        usage['explicit_direction_new_score_jobs']=bytes_and_usage(direct.HERE,[(t,p,a,h) for t,ps in dx.items() for p,arms in ps.items() for a,h in arms.items()])
        for a in ARMS:
            comparisons['projection_effect_explicit_judge_'+a]=contrasts(rows,'old_projection_new_judge','new_projection_new_judge',a,a)
            for p in ['old_projection','new_projection']:
                comparisons['direction_effect_'+p+'_'+a]=contrasts(rows,p+'_old_judge',p+'_new_judge',a,a)
    conditions=sorted({r['condition'] for r in rows})
    for group in conditions:comparisons['method_effect_'+group]=contrasts(rows,group,group,'coverage','evidence_stages')
    tabs={g:table(rows,g) for g in conditions}
    interactions={}
    for j in ['old_judge','new_judge'] if full else ['old_judge']:
        interactions[j]={ep:((tabs['new_projection_'+j]['evidence_stages'][ep]['correct']-tabs['new_projection_'+j]['coverage'][ep]['correct'])-(tabs['old_projection_'+j]['evidence_stages'][ep]['correct']-tabs['old_projection_'+j]['coverage'][ep]['correct'])) for ep in ('success','side_effect')}
    result={'development_only':True,'rows':rows,'metrics':tabs,'paired':comparisons,'evidence_stages_minus_coverage_projection_interaction_correct_counts':interactions,'query_586_p013o':visibility,'source_reference_cells':fixed['reference_cells'],'native_usage':usage,'original_condition_costs_path':'../web/costs.json','reference_new_calls':0}
    fname='factorial.json' if full else 'results.json'
    save(HERE/fname,result)
    paths=[HERE/fname,HERE/'compare.py',HERE/'predictions.lock.json',old.HERE/'analysis.lock.json']
    if full:paths+=[direct.HERE/'predictions.lock.json']
    name='factorial.lock.json' if full else 'results.lock.json';run.lock(name,paths);run.verify(name)
    print(json.dumps({'metrics':tabs,'new_usage':{k:v['physical_totals'] for k,v in usage.items()}},ensure_ascii=False))
if __name__=='__main__':build('--full' in sys.argv)
