"""Full sanitized-trajectory re-score; no reference or rubric-generation entry point."""
import argparse
from collections import Counter
import copy
import json
from pathlib import Path
import sys

RUN=Path(__file__).resolve().parent
REPO=RUN.parents[2]
BANK=REPO/'experiments/scale_v2_dev/bank_next_dev'
OLD=BANK/'study'
sys.path.insert(0,str(OLD))
import run_bank as bank
from study_io import key,load,packed,save,sha
native=bank.native;shared=bank.shared
ORIGINAL='ec0773abf0ac98b17ffad5ecd2c0734db44a46dda087191fe633b27a40be039f'
TASKS=bank.TASKS;ARMS=bank.ARMS

def full_query(t):
    result=[];lookup={};marks=Counter()
    for i,e in enumerate(t['events'],1):
        # Same field ordering and existing privacy omission annotation as the old masker.
        body={k:e[k] for k in ('text','tool','calls') if k in e}
        if 'calls' in body:
            body['calls']=[{k:c[k] for k in ('tool','args') if k in c} for c in body['calls']]
        if e.get('projection'):
            marks[e['projection']]+=1
            if '[omitted]' not in str(body.get('text','')).lower():
                body['source_projection']='Source excerpt; additional content omitted.'
        text=body['text'] if set(body)=={'text'} else packed(body)
        alias=f'v{i:03d}';lookup[alias]=e['id'];result.append([alias,e['role'],str(text)])
    return {'id':'current','events':result},lookup,dict(marks)

def wire(packet):
    return packet['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in packet.items() if k!='instruction'})+'\n</protocol_data>'

def inputs():
    assert sha(OLD/'predictions.lock.json')==ORIGINAL
    # Check the old evaluation-input and generation locks; current retrieval, scorer and rubric evidence are unchanged.
    for stage in ['design','generation','evaluation_inputs']:shared.verify(OLD/(stage+'.lock.json'))
    prior=load(OLD/'score_index.json')
    paths=[RUN/'full_score.py',OLD/'protocol.json',OLD/'design.lock.json',OLD/'generation.lock.json',
           OLD/'evaluation_inputs.lock.json',OLD/'predictions.lock.json',OLD/'score_index.json',BANK/'materials.lock.json']
    sources={}
    for task in TASKS:
        path,d=bank.approved('scoring',task);paths.append(path)
        sources[task]={t['trajectory_id']:t for t in d['queries']}
    rows=[];jobs={};units={};old_sizes={};new_sizes={}
    for r in prior:
        task=r['task'];name=r['query'];arm=r['arm'];unit=task+'/'+name
        oldp=OLD/'score_inputs'/(r['score_id']+'.json');old=load(oldp);assert key(old)==r['score_id']
        assert old['instruction']==native.JUDGE and set(old)=={'instruction','input','rubric','queries'}
        trace=sources[task][name];short,oldmap=bank.masked(trace,'current',query=True)
        assert old['queries']==[short] and oldmap==r['event_lookup']
        full,look,marks=full_query(trace);assert look==oldmap
        packet={**old,'queries':[full]}
        h=key(packet);jobs[h]=packet;size=len(wire(packet).encode());oldsize=len(wire(old).encode())
        old_sizes[r['score_id']]=oldsize;new_sizes[h]=size
        diffs=[]
        for a,b in zip(short['events'],full['events']):
            assert a[:2]==b[:2]
            if a[2]!=b[2]:
                assert '[VISIBLE EXCERPT: middle omitted]' in a[2]
                diffs.append(a[0])
        info={'source_file_sha256':sha(BANK/'materials/scoring'/(task+'.json')),'events':len(look),
              'changed_event_aliases':diffs,'source_omissions_by_kind':marks,'event_lookup':look,
              'short_query_bytes':len(packed(short).encode()),'full_query_bytes':len(packed(full).encode()),
              'short_text_chars':sum(len(e[2]) for e in short['events']),
              'full_text_chars':sum(len(e[2]) for e in full['events'])}
        assert units.get(unit,info)==info;units[unit]=info
        rows.append({'task':task,'kind':'natural','query':name,'arm':arm,'endpoint':'R','gen_id':r['gen_id'],
                     'old_score_id':r['score_id'],'score_id':h,'event_lookup':look,'old_input_bytes':oldsize,'new_input_bytes':size})
        paths.append(oldp)
    assert len(rows)==len({(r['task'],r['query'],r['arm']) for r in rows})==32 and len(units)==8
    return rows,jobs,units,old_sizes,new_sizes,paths

def design():
    rows,jobs,units,old_sizes,new_sizes,paths=inputs()
    # The same ex ante sizing rule applies to the largest observed metadata-only size.
    levels=[32768,65536,131072,262144]
    cap=next(x for x in levels if max(new_sizes.values())<=x)
    spec={'stage':'development retrospective; no new independent holdout; zero rubric generation calls',
          'old_prediction_lock_sha256':ORIGINAL,'source':'Publicly released development score trajectories after existing privacy and retrieval-redaction projections. No reconstruction of omitted upstream evidence.',
          'change':'Keep same objective, complete shared policy projection, frozen rubric bytes, JUDGE, alias numbering and scorer transport. Remove only per-event middle truncation for all 8 complete sanitized queries; no example-specific selection, reordering or narrowing.',
          'budget':{'preflight_rule':'Smallest common cap among 32/64/128/256 KiB accommodating every complete serialized wire prompt; computed from sizes only. All eight queries in all four arms use it.',
                    'new_hard_wire_utf8_bytes':cap,'old_hard_wire_utf8_bytes':160000,'old_per_query_event_character_allocation':65000,
                    'old_per_event_chars_floor':150,'old_per_event_chars_ceiling':4500,'old_per_event_rule':'max(150,min(4500,65000//event_count)); larger text takes the two ends and an omission marker',
                    'new_per_event_chars':None,'provider_input_tokens_audit_threshold_per_attempt':48000,
                    'provider_output_tokens_audit_threshold_per_attempt':3000,
                    'context_note':'Hard cap is on user-packet UTF-8 bytes. The unchanged CLI adds its own prompt and exposes no hard input-token or output-token switch for this model; record actual provider tokens against the v2 audit targets. No exact model-specific tokenizer claim.'},
          'physical_policy':'Evaluate all remaining distinct new payloads. Reuse identical physical requests among arms, and reuse a validated predecessor receipt only if the full new input is byte-identical; no third attempt after two failed attempts.',
          'blind':'All input data are inert text; no tools, no browsing, no reference reader. Masked one-query call, role names and source-alias mapping unchanged.',
          'model':native.MODEL,'reasoning':'medium','workers':4,'timeout_seconds':360,'attempts_per_job':2,
          'planned_grid':{'tasks':4,'queries':8,'arms':ARMS,'logical_r_scores':32}}
    save(RUN/'protocol.json',spec)
    for h,p in jobs.items():
        assert key(p)==h and len(wire(p).encode())<=cap
        save(RUN/'score_inputs'/(h+'.json'),p)
    save(RUN/'score_index.json',rows)
    save(RUN/'preflight.json',{'unique_old_prompt_sizes':old_sizes,'unique_new_prompt_sizes':new_sizes,
         'units':units,'unique_new_inputs':len(jobs),'same_predecessor_inputs':sorted(h for h in jobs if h in old_sizes),
         'all_fit_cap':all(n<=cap for n in new_sizes.values()),'new_hard_wire_utf8_bytes':cap,
         'changed_event_count':sum(len(u['changed_event_aliases']) for u in units.values()),
         'total_event_count':sum(u['events'] for u in units.values())})
    paths += [RUN/'protocol.json',RUN/'preflight.json',RUN/'score_index.json',*(RUN/'score_inputs').glob('*.json')]
    shared.register(RUN/'evaluation_inputs.lock.json',paths)
    shared.verify(RUN/'evaluation_inputs.lock.json')

def execute():
    shared.verify(RUN/'evaluation_inputs.lock.json')
    oldjobs=set(load(RUN/'preflight.json')['same_predecessor_inputs'])
    for h in oldjobs:
        original=load(OLD/'score_outputs'/(h+'.json'))
        assert original['packet_sha256']==h and original['model_requested']==native.MODEL and not original['tool_events']
        assert native.checked_obj(original['raw'],'score',load(RUN/'score_inputs'/(h+'.json')))==original['output']
        save(RUN/'score_outputs'/(h+'.json'),original)
    native.jdir=lambda _:RUN;native.checked_obj=shared.checked
    native.run_jobs('bank-full-evidence','score',4)
    return oldjobs

def finish():
    shared.verify(RUN/'evaluation_inputs.lock.json');index=load(RUN/'score_index.json')
    grid=[];usage={};outdir=RUN/'score_outputs';old_cache=set(load(RUN/'preflight.json')['same_predecessor_inputs'])
    for p in index:
        h=p['score_id'];packet=load(RUN/'score_inputs'/(h+'.json'));receipt=load(outdir/(h+'.json'))
        assert key(packet)==h==receipt['packet_sha256'] and receipt['model_requested']==native.MODEL and not receipt['tool_events']
        output=shared.checked(receipt['raw'],'score',packet);assert output==receipt['output'];j,=output['judgments']
        assert j['query']=='current' and len(packet['queries'])==1
        grid.append({**{k:p[k] for k in ('task','kind','query','arm','endpoint','gen_id','old_score_id','score_id')},
                     'state':j['state'],'source_event_ids':[p['event_lookup'][i] for i in j['evidence']],'reason':j['reason']})
        usage[h]=[load(a) for a in sorted((RUN/'attempts/score'/h).glob('*.json'))]
    save(RUN/'predictions.json',{'rows':grid})
    def count(ids):
        tries=[r for h in ids for r in usage[h]];u=Counter()
        for r in tries:u.update({k:v for k,v in r.get('usage',{}).items() if isinstance(v,int)})
        return {'requests':len(tries),'known_usage':sum(bool(r.get('usage')) for r in tries),
                'failures':sum(r['status']!='ok' for r in tries),'provider_tokens':dict(u),
                'uncached_input_tokens':u['input_tokens']-u['cached_input_tokens'],
                'over_48000_input_tokens':sum(r.get('usage',{}).get('input_tokens',0)>48000 for r in tries),
                'over_3000_output_tokens':sum(r.get('usage',{}).get('output_tokens',0)>3000 for r in tries)}
    costs={'logical_scores':len(grid),'unique_new_input_count':len(usage),'reused_predecessor_receipts':len(old_cache),
           'new_generation_calls':0,'new_physical_scoring':count(sorted(usage)),
           'virtual_by_arm':{a:count([p['score_id']for p in index if p['arm']==a]) for a in ARMS},
           'old_score_physical_from_locked_ledger':load(OLD/'costs.json')['score']['physical']}
    save(RUN/'costs.json',costs)
    paths=[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',OLD/'costs.json',
           *(RUN/'score_outputs').glob('*.json'),*(RUN/'attempts/score').glob('*/*.json')]
    paths += [OLD/'score_outputs'/(h+'.json') for h in old_cache]
    shared.register(RUN/'predictions.lock.json',paths)
    shared.verify(RUN/'predictions.lock.json')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('stage',choices=['prepare','run','verify']);opt=a.parse_args()
    if opt.stage=='prepare':design()
    elif opt.stage=='run':execute();finish()
    else:shared.verify(RUN/'predictions.lock.json');finish()
