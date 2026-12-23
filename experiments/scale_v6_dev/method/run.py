"""Four arms, locked Support-only learning, exact legacy reuse, one common per-Query judge."""
import argparse
from collections import Counter
import importlib.util
import os
from pathlib import Path
import sys
import time
from reconcile import candidate_packet,select_pair

RUN=Path(__file__).resolve().parent;EXP=RUN.parents[1];REPO=EXP.parent
V1=EXP/'scale_v1';V2=EXP/'scale_v2_dev';V3=EXP/'scale_v3_dev';BASE=V3/'next_cohort';OLD=BASE/'study'
# Import old executor without the local run.py shadowing its scale_v2_dev/run.py.
s=importlib.util.spec_from_file_location('historical_left_unchanged',OLD/'execute.py')
old=importlib.util.module_from_spec(s);s.loader.exec_module(old)
from study_io import key,load,packed,save,sha
from select_pairs import choose
wk=old.wk;shared=old.shared;old.RUN=shared.RUN=RUN;wk.jdir=lambda _:RUN;wk.checked_obj=shared.checked
P=load(RUN/'protocol.json');ARMS=P['arms'];old.arms=ARMS
def require(ok,why):
    if not ok:raise ValueError(why)
def copy(file,out):
    raw=file.read_bytes();out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():require(out.read_bytes()==raw,'historical copied bytes differ')
    else:out.write_bytes(raw)
def lock(name,paths):old.register0(RUN/(name+'.lock.json'),list(paths))
def verify(name):shared.verify(RUN/(name+'.lock.json'))
def freeze():
    past=[('materials',BASE/'materials.lock.json'),('old_design',OLD/'design.lock.json'),
          ('old_generation',OLD/'generation.lock.json'),('old_predictions',OLD/'predictions.lock.json')]
    require(all(sha(p)==P['lineage'][label] for label,p in past),'upstream release identity')
    paths=[Path(__file__).resolve(),RUN/'reconcile.py',RUN/'test_reconcile.py',RUN/'protocol.json',OLD/'execute.py',
           BASE/'split.lock.json',V3/'fresh/method.py',V2/'run.py',V1/'run_study.py',V1/'study_io.py',V1/'select_pairs.py',
           REPO/'lab/coding_method.py',*[p for _,p in past]]
    lock('method',paths);verify('method')
    print('Method pre-Support lock:',sha(RUN/'method.lock.json'),flush=True)

def source(phase,t):
    p=BASE/phase/(t+'.json');require(sha(p)==load(BASE/'materials.lock.json')['files'][str(p.relative_to(BASE))],'source material hash')
    return load(p)
def get_legacy(phase,packet,lockfiles):
    h=old.submit(phase,packet);name=h+'.json';dest=RUN/(phase+'_inputs')/name
    src=OLD/(phase+'_inputs')/name
    record={'id':h,'origin':'new','phase':phase}
    if src.exists() and dest.exists():
        require(str(src.relative_to(REPO)) in lockfiles and sha(src)==lockfiles[str(src.relative_to(REPO))] and
                src.read_bytes()==dest.read_bytes() and key(load(src))==h,'historical input hash or bytes')
        inherited=[OLD/(phase+'_outputs')/name,*sorted((OLD/'attempts'/phase/h).glob('*.json')),OLD/'exceptions'/phase/name]
        inherited=[p for p in inherited if p.exists()]
        require(inherited,'existing job without visible lineage')
        for p in inherited:
            require(sha(p)==lockfiles[str(p.relative_to(REPO))],'historical receipt/attempt unbound')
            copy(p,RUN/p.relative_to(OLD))
        record.update(origin='historical_exact',source_input_sha256=sha(src),
                      inherited_files={str(p.relative_to(OLD)):sha(p) for p in inherited})
    save(RUN/'job_source'/phase/name,record)
    return h
def material_spec(data):return {f:data[f] for f in ('objective','policy','endpoints')}
def design():
    verify('method')
    past_design=load(OLD/'design.lock.json')['files'];old_gen=load(OLD/'generation.lock.json')['files']
    # These file checks touch historical generation materials only.
    gi=OLD/'gen_index.json';require(sha(gi)==past_design[str(gi.relative_to(REPO))],'old gen index')
    historical=load(gi);tasks=[r['task_id'] for r in load(BASE/'split.lock.json')['selection']]
    require(len(tasks)==len(set(tasks))==18,'task census')
    idx={};rows={};paths=[RUN/'method.lock.json',BASE/'materials.lock.json',gi]
    for t in tasks:
        d=source('generation',t);pool=d['support_pool'];by={r['trajectory_id']:r for r in pool}
        require(len(by)==len(pool)==8 and 'queries' not in d and len(packed(pool).encode())<=P['limits']['pool_utf8_bytes_max'],'support-only pool')
        start=time.process_time_ns();oldchoice=choose(t,pool);baseline_cpu=time.process_time_ns()-start
        start=time.process_time_ns();extract=select_pair({'policy':d['policy'],'support_pool':pool},oldchoice['coverage']);select_cpu=time.process_time_ns()-start
        pair=extract['selected'];group={};direct_in=None
        for arm in ARMS:
            ids=oldchoice[arm] if arm in ('random','coverage') else pair
            raw=[by[i] for i in ids]
            exemplars=[old.frozen.evidence(v,'example_'+str(n))[0] for n,v in enumerate(raw,1)]
            packet={'instruction':wk.GEN+' '+shared.BASELINE_TEXT,'input':material_spec(d),'support':exemplars}
            if arm=='reconcile_direct':direct_in=packet
            if arm=='reconcile_evidence':
                require(packed(packet)==packed(direct_in),'same-pair cut')
                start=time.process_time_ns();packet=candidate_packet(packet,pair,raw,extract);index_cpu=time.process_time_ns()-start
                require(packet['support']==direct_in['support'] and packet['input']==direct_in['input'],'index modified common sources')
            h=get_legacy('gen',packet,{**past_design,**old_gen})
            if arm in ('random','coverage'):require(h==historical[t][arm],'baseline packet changed')
            group[arm]=h
        timing=RUN/'timing'/(t+'.json')
        if not timing.exists():save(timing,{'baseline_and_coverage_cpu_ns':baseline_cpu,'new_extract_and_select_cpu_ns':select_cpu,'new_index_cpu_ns':index_cpu})
        rows[t]={'random':oldchoice['random'],'coverage':oldchoice['coverage'],'selection':extract,
                 'index_present':'reconciliation_examples' in packet,'index_blocks':len(packet.get('reconciliation_examples',[])),
                 'index_serialized_bytes':len(packed(packet.get('reconciliation_examples',[])).encode()) if 'reconciliation_examples' in packet else 0,
                 'pool_bytes':len(packed(pool).encode()),'pool_executions':len(pool),'timing':load(timing)}
        idx[t]=group;paths.extend([BASE/'generation'/(t+'.json'),timing])
    save(RUN/'gen_index.json',idx);save(RUN/'selection.json',rows)
    lock('design',paths+[RUN/'gen_index.json',RUN/'selection.json',*old.documents('gen'),*(RUN/'job_source/gen').glob('*.json'),*(RUN/'preflight/gen').glob('*.json')])
    print('Design sealed:',len(idx)*4,'positions;',len(old.documents('gen')),'distinct eligible;',flush=True)
def stage_paths(ph):return [*old.stage_files(ph),*(RUN/'job_source'/ph).glob('*.json')]
def do_gen():
    verify('design');old.call_all('gen',P['limits']['workers']);rows=[]
    for t,grid in load(RUN/'gen_index.json').items():
        for a,h in grid.items():
            rule,fail=old.outcome('gen',h);rows.append({'task':t,'arm':a,'gen_id':h,'missing_reason':fail})
    require(len(rows)==72,'generation grid')
    save(RUN/'generation_status.json',{'rows':rows});lock('generation',[RUN/'design.lock.json',RUN/'generation_status.json',*stage_paths('gen')])
    print('Generation sealed; missing',sum(bool(r['missing_reason'])for r in rows),flush=True)
def score_inputs():
    verify('generation')
    legacy={**load(OLD/'evaluation_inputs.lock.json')['files'],**load(OLD/'predictions.lock.json')['files']}
    oi=OLD/'score_index.json';require(sha(oi)==legacy[str(oi.relative_to(REPO))],'historical evaluator index')
    original={(r['task'],r['query'],r['arm']):r for r in load(oi)}
    positions=[];paths=[RUN/'generation.lock.json',oi];common={}
    for t,grid in load(RUN/'gen_index.json').items():
        d=source('scoring',t);require(len(d['queries'])==2,'Query count');paths.append(BASE/'scoring'/(t+'.json'))
        for q in d['queries']:
            qid=q['trajectory_id'];tr,lookup=old.frozen.evidence(q,'current');master={'instruction':wk.JUDGE,'input':material_spec(d),'queries':[tr]}
            common[t+'|'+qid]=key(master)
            for a,h in grid.items():
                out,fail=old.outcome('gen',h);sh=None
                if out:
                    packet={'instruction':wk.JUDGE,'input':master['input'],'rubric':out['criteria'],'queries':[tr]}
                    require(key({k:v for k,v in packet.items() if k!='rubric'})==common[t+'|'+qid],'grader privilege')
                    sh=get_legacy('score',packet,legacy)
                if a in ('random','coverage'):
                    previous=original[t,qid,a];require(previous['score_id']==sh and lookup==previous['event_lookup'],'changed historical score or event map')
                positions.append(dict(task=t,query=qid,arm=a,gen_id=h,score_id=sh,event_lookup=lookup,generation_missing_reason=fail))
    require(len(common)==36 and len(positions)==144,'score grid')
    save(RUN/'query_material_hashes.json',common);save(RUN/'score_index.json',positions)
    lock('evaluation_inputs',paths+[RUN/'query_material_hashes.json',RUN/'score_index.json',*old.documents('score'),*(RUN/'job_source/score').glob('*.json'),*(RUN/'preflight/score').glob('*.json')])
    print('Score inputs sealed;',len(positions),'positions;',len(old.documents('score')),'distinct eligible.',flush=True)

def costs(gens,scores):
    grids={'gen':[(t,None,a,h)for t,grid in gens.items()for a,h in grid.items()],
           'score':[(r['task'],r['query'],r['arm'],r['score_id'])for r in scores]}
    sums={};position=[];unique=[]
    for ph,items in grids.items():
        job={}
        for h in sorted({h for _,_,_,h in items if h}):
            origin=load(RUN/'job_source'/ph/(h+'.json'))['origin']
            pf=load(RUN/'preflight'/ph/(h+'.json'));count=Counter();usage=Counter()
            for f in sorted((RUN/'attempts'/ph/h).glob('*.json')):
                x=load(f);count['attempts']+=1;count['failures']+=x['status']!='ok';count['usage_missing']+=not x.get('usage')
                count['with_tool_events']+=bool(x.get('tool_events'));count['actual_prompt_utf8_bytes']+=pf['prompt_utf8_bytes'];usage.update(x.get('usage',{}))
            job[h]={'phase':ph,'id':h,'origin':origin,'counts':dict(count),'usage':dict(usage),'prompt_utf8_bytes':pf['prompt_utf8_bytes'],'status':pf['status']}
            unique.append(job[h])
        for t,q,a,h in items:position.append({'task':t,'query':q,'arm':a,'phase':ph,'id':h,'origin':job[h]['origin']if h else 'missing_generation'})
        sums[ph]={}
        for a in [*ARMS,'physical_union','new_physical','inherited_physical']:
            hs=[h for _,_,arm,h in items if h and (a not in ARMS or a==arm)]
            if a not in ARMS:hs=sorted(set(hs))
            if a=='new_physical':hs=[h for h in hs if job[h]['origin']=='new']
            if a=='inherited_physical':hs=[h for h in hs if job[h]['origin']=='historical_exact']
            c=Counter();u=Counter()
            for h in hs:c.update(job[h]['counts']);u.update(job[h]['usage'])
            sums[ph][a]={'positions_or_unique_jobs':len(hs),'counts':dict(c),'usage':dict(u),
                         'origins':dict(Counter(job[h]['origin'] for h in hs))}
    selections=load(RUN/'selection.json')
    fixed={}
    for a in ARMS:
        fixed[a]={'source_pool_bytes':sum(x['pool_bytes']for x in selections.values()),
                  'selector_cpu_ns':sum(x['timing']['baseline_and_coverage_cpu_ns']+(x['timing']['new_extract_and_select_cpu_ns'] if a.startswith('reconcile_') else 0)+
                                        (x['timing']['new_index_cpu_ns'] if a=='reconcile_evidence' else 0) for x in selections.values())}
    return {'per_phase':sums,'position_jobs':position,'unique_jobs':unique,'fixed_per_arm':fixed,
            'accounting':'Observed provider usage incl. failed attempts and fields for cached and reasoning tokens. Per-arm counts amortize reused inputs. New physical and inherited physical are deduplicated separately; login receipts have no currency price.'}
def do_score():
    verify('evaluation_inputs');old.call_all('score',P['limits']['workers']);rows=[]
    slots=load(RUN/'score_index.json')
    for r in slots:
        result,fail=old.outcome('score',r['score_id']);base={k:r[k]for k in ('task','query','arm','gen_id','score_id')}
        if result is None:
            rows.extend({**base,'endpoint':e,'state':None,'source_event_ids':[],'reason':None,'missing_reason':r['generation_missing_reason'] or fail}for e in ('C','R'))
        else:
            for j in result['judgments']:
                rows.append({**base,'endpoint':j['endpoint'],'state':j['state'],'source_event_ids':[r['event_lookup'][v]for v in j['evidence']],
                             'reason':j['reason'],'missing_reason':None})
    require(len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==288,'forecast grid')
    require(all(sum(r['arm']==a for r in rows)==72 for a in ARMS),'arm size')
    original=OLD/'predictions.json';root=load(OLD/'predictions.lock.json')['files']
    require(sha(original)==root[str(original.relative_to(REPO))],'historical forecast hash')
    lookup={(r['task'],r['query'],r['arm'],r['endpoint']):r for r in load(original)['rows']}
    for r in rows:
        if r['arm'] in ('random','coverage'):require(r==lookup[r['task'],r['query'],r['arm'],r['endpoint']],'baseline forecast differs')
    save(RUN/'predictions.json',{'rows':rows});save(RUN/'costs.json',costs(load(RUN/'gen_index.json'),slots))
    lock('predictions',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',original,*stage_paths('score')])
    print('Forecasts:',sha(RUN/'predictions.lock.json'),len(rows),'rows; missing',sum(r['state'] is None for r in rows),flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('stage',choices=('freeze','prepare','all','gen','score','verify'));opt=a.parse_args()
    if opt.stage=='freeze':freeze()
    if opt.stage in ('prepare','all'):design()
    if opt.stage in ('gen','all'):do_gen()
    if opt.stage in ('score','all'):score_inputs();do_score()
    if opt.stage=='verify':
        for x in ('method','design','generation','evaluation_inputs','predictions'):verify(x)
        print('Five releases verified.')
