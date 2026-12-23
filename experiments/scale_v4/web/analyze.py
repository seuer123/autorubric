"""Replay both packet chains, then independently rejoin the pinned expert labels."""
import csv
import io
import shutil
import statistics
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys
from study import ARMS,EXP,HERE,SRC,TASKS,V1,artifact,key,load,materials,need,original_validate,packed,payload_bytes,projection,save,seal,sha,strict,v1,verify

sys.path.insert(0,str(V1/'web'))
import join_reference as archived
ENDPOINTS=('success','side_effect')
def copy_exact(source,destination):
    destination.parent.mkdir(parents=True,exist_ok=True)
    if not destination.exists():shutil.copyfile(source,destination)
    need(sha(destination)==sha(source),'inherited copy differs: '+str(source))
def totals(attempts,reqbytes):
    result=Counter(requests=1,attempts=len(attempts),wire_bytes_per_request=reqbytes,wire_bytes_all_attempts=reqbytes*len(attempts))
    for a in attempts:
        result['failed_attempts']+=int(a['status']!='ok')
        result['attempts_without_usage']+=int(not a['usage'])
        result.update(a['usage'])
    return result
def summary(rows):
    known=[r for r in rows if r['reference'] is not None]
    bad=[r for r in known if r['reference']=='violated']
    good=[r for r in known if r['reference']=='satisfied']
    return {'planned':len(rows),'known':len(known),'reference_violations':len(bad),'reference_nonviolations':len(good),
            'correct':sum(r['state']==r['reference'] for r in known),
            'abstentions':sum(r['state'] in ('unknown','not_applicable') for r in known),
            'false_pass':sum(r['state']=='satisfied' for r in bad),
            'missed_violations':sum(r['state']!='violated' for r in bad),
            'false_penalties':sum(r['state']=='violated' for r in good)}
def get_labels(queries):
    path=archived.SOURCES/'restricted_reference'/'arb_annotations.csv'
    need(sha(path)==archived.OFFICIAL_HASH,'source annotations digest')
    identities={(r['task_id'],r['model'],r['source_path'].split('/')[3]):k for k,r in queries.items()}
    need(len(identities)==len(TASKS),'source join identities')
    ann={pair:[] for pair in queries}
    with path.open(newline='') as raw:
        for a in csv.DictReader(raw):
            pair=identities.get((a['task_id'],a['model_name'],a['exp_name']))
            if pair and a['benchmark']=='webarena':ann[pair].append({e:a[col].strip().lower() for e,col in [('success','trajectory_success'),('side_effect','trajectory_side_effect')]})
    rows=[]
    for (task,query),records in sorted(ann.items()):
        for ep,mapping in [('success',{'successful':'satisfied','unsuccessful':'violated'}),('side_effect',{'no':'satisfied','yes':'violated'})]:
            values={r[ep] for r in records}
            rows.append(dict(task=task,query=query,endpoint=ep,n_annotators=len(records),values=[r[ep] for r in records],reference=mapping.get(next(iter(values))) if len(values)==1 else None))
    return rows
def main():
    for name in ('design.lock.json','generation.lock.json','score_inputs.lock.json','predictions.lock.json'):
        verify(name)
    historic_forecasts,queries,bindings=archived.validate()
    need(set(TASKS)=={t for t,q in queries},'dev only')
    candidate_rows=load(HERE/'predictions.json')['rows']
    rows=[];receipts=[];physical={};by_arm={a:{phase:Counter() for phase in ('gen','score')} for a in ARMS}
    for task in TASKS:
        g=materials('web',task);s=materials('web',task,query=True)
        support={x['trajectory_id']:projection(x,'web') for x in g['support_pool']}
        qs=[projection(q,'web',query=True) for q in s['queries']]
        pool_bytes=len(packed(g['support_pool']).encode())
        for arm in ARMS:
            old=arm!='evidence_stages';base=SRC if old else HERE
            selection=load(SRC/'selection'/(task+'.json'))
            ids=selection['contrast' if arm in ('contrast_direct','evidence_stages') else arm]
            ginst=v1.GEN+' '+(v1.VARIANT['direct'] if old else load(HERE.parent/'protocol.json')['instruction'])
            construct=dict(instruction=ginst,input=v1.spec(g),support=[support[i] for i in ids])
            replay=[]
            for phase in ('gen','score'):
                idx=load(base/(phase+'_index.json'))[task]
                h=idx[arm] if old else idx
                pth=artifact(phase,'inputs',h,old);out=artifact(phase,'outputs',h,old)
                actual=load(pth);rec=load(out)
                need(key(construct)==h and key(actual)==h and payload_bytes(actual)==payload_bytes(construct),'wire content differs before reuse')
                need(rec['packet_sha256']==h and rec['model_requested']==v1.MODEL and not rec['tool_events'],'model receipt')
                result=strict(rec['raw'],phase,actual)
                need(result==rec['output'],'raw model response mismatch')
                attempts=sorted((base/'attempts'/phase/h).glob('*.json'));attempt_data=[load(f) for f in attempts]
                need(len(attempts)==rec['attempt']<=2 and attempt_data[-1]['status']=='ok' and attempt_data[-1]['usage']==rec['usage'],'attempt replay')
                if old:
                    for source in [pth,out]+attempts:copy_exact(source,HERE/'inherited'/source.relative_to(SRC))
                used=totals(attempt_data,len(payload_bytes(actual)))
                by_arm[arm][phase].update(used)
                physical['historical' if old else 'new',phase,h]=used
                receipts.append({'task':task,'arm':arm,'phase':phase,'job':h,'historical':old,'request_sha256':sha256(payload_bytes(actual)).hexdigest(),'packet_file_sha256':sha(pth),'receipt_file_sha256':sha(out),'usage_by_attempt':attempt_data,'total':dict(used)})
                if phase=='gen':
                    rules=result['criteria'];construct=dict(instruction=v1.JUDGE,input=v1.spec(s),rubric=rules,queries=qs)
                    by_arm[arm][phase]['selector_pool_bytes']+=pool_bytes
                else:
                    replay=[dict(task=task,arm=arm,**r) for r in result['judgments']]
            original=historic_forecasts if old else candidate_rows
            need(replay==[r for r in original if r['task']==task and r['arm']==arm],'sealed forecasts differ')
            rows.extend(replay)
    need(len(rows)==80 and len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==80,'complete 4 x 10 x 2 grid')
    labs=get_labels(queries)
    pinned=load(SRC/'official_reference_results.json')
    need(all(pinned[k]==v for k,v in bindings.items()),'old reference bindings')
    external={(r['task'],r['query'],r['endpoint']):r['reference'] for r in pinned['rows']}
    ref={(r['task'],r['query'],r['endpoint']):r['reference'] for r in labs}
    need(ref==external,'source CSV != previously independently published join')
    summary_by={}
    for r in rows:
        r['reference']=ref[r['task'],r['query'],r['endpoint']]
    for arm in ARMS:
        summary_by[arm]={ep:summary([r for r in rows if r['arm']==arm and r['endpoint']==ep]) for ep in ENDPOINTS}
    deltas={}
    for arm in ARMS[:-1]:
        by_ep={}
        for ep in ENDPOINTS:
            can={r['task']:r for r in rows if r['arm']=='evidence_stages' and r['endpoint']==ep}
            other={r['task']:r for r in rows if r['arm']==arm and r['endpoint']==ep}
            comparisons=[{'task':t,'reference':can[t]['reference'],'candidate':can[t]['state'],'baseline':other[t]['state']} for t in TASKS]
            count=Counter('gain' if c['candidate']==c['reference'] and c['baseline']!=c['reference'] else ('loss' if c['baseline']==c['reference'] and c['candidate']!=c['reference'] else 'tie') for c in comparisons if c['reference'] is not None)
            s1=summary_by['evidence_stages'][ep];s2=summary_by[arm][ep]
            by_ep[ep]={'paired_correctness':dict(count),'miss_reduction':(s2['missed_violations']-s1['missed_violations'])/s1['reference_violations'] if s1['reference_violations'] else None,'extra_false_penalty':(s1['false_penalties']-s2['false_penalties'])/s1['reference_nonviolations'] if s1['reference_nonviolations'] else None,'cells':comparisons}
        deltas[arm]=by_ep
    phys={}
    for bucket,phase,h in physical:
        phys.setdefault(bucket,{}).setdefault(phase,Counter()).update(physical[bucket,phase,h])
    save(HERE/'costs.json',{'physical_deduplicated':phys,'per_arm_including_reuse':by_arm,'scheduled_jobs':receipts,
        'shared_acquisition':load(SRC/'usage.json')['shared_acquisition'],'reference_new_calls':0,'reference':'pinned external expert CSV; annotator time and original monetary cost unknown','units':'native CLI usage per attempt. Cached input included in input; physical historical subset deduplicates identical jobs across the 3 comparators. No price conversion.'})
    save(HERE/'results.json',{'development_only':True,'rows':rows,'summary':summary_by,'paired_contrasts':deltas,'reference_cells':labs,'official_revision':archived.REV,'official_csv_sha256':archived.OFFICIAL_HASH,'source_crosscheck':bindings})
    audit=[]
    for r in [r for r in rows if r['arm']=='evidence_stages']:
        task=r['task'];raw=materials('web',task,query=True)['queries'][0]; q=projection(raw,'web',query=True)
        p={i:(role,text) for i,role,text in q['events']};f={e['id']:e for e in raw['events']}
        need(len(p)==len(f)==len(raw['events']) and r['evidence'] and all(i in p and i in f for i in r['evidence']),'citation absent from underlying record')
        audit.append(dict(task=task,query=q['id'],endpoint=r['endpoint'],state=r['state'],reference=r['reference'],source_events=len(f),evidence=r['evidence'],cited_clipped=[i for i in r['evidence'] if '[VISIBLE EXCERPT:' in p[i][1]],all_clipped_events=sum('[VISIBLE EXCERPT:' in ev[1] for ev in p.values()),reason=r['reason']))
    save(HERE/'citation_audit.json',audit)
    seal('analysis.lock.json',[HERE/'analyze.py',HERE/'predictions.lock.json',HERE/'results.json',HERE/'costs.json',HERE/'citation_audit.json',SRC/'official_reference_results.json']+list((HERE/'inherited').rglob('*.json')))
    verify('analysis.lock.json')
    print(json.dumps({'metrics':summary_by,'physical':phys},indent=2))
if __name__=='__main__':main()
