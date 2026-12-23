"""Blind decision-boundary transfer using only historical coding text packets."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import sys

RUN=Path(__file__).resolve().parent;V4=RUN.parent;EXP=V4.parent;REPO=EXP.parent
V1=EXP/'scale_v1';OLD=V1/'runs/coding';V2=EXP/'scale_v2_dev';CORP=V1/'coding'
sys.path[:0]=[str(V2),str(V1)]
import run as shared
import run_study as native
from study_io import key,load,packed,save,sha
P=load(RUN/'protocol.json');V=load(V4/'protocol.json');OLD_ARMS=P['historical_arms'];NEW=P['candidate']
def put_copy(p,b):
    if p.exists():assert p.read_bytes()==b
    else:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def wire(d):
    return (d['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in d.items() if k!='instruction'})+'\n</protocol_data>').encode()
def reg(path,paths):shared.register(path,paths)
def verify(path):shared.verify(path)
def inherited_lock(phase):
    q=OLD/('generation.lock.json' if phase=='gen' else 'predictions.lock.json')
    assert sha(q)==P['old_generation_lock' if phase=='gen' else 'old_predictions_lock']
    return load(q)['files']
def from_lock(path,lock):
    assert sha(path)==lock[str(path.relative_to(V1))];return load(path)
def planned():
    return [x['task_id'] for x in load(CORP/'development.json')['tasks']]
def prep_gen():
    tasks=planned();assert len(tasks)==len(set(tasks))==10
    lock=inherited_lock('gen');original=from_lock(OLD/'gen_index.json',lock)
    assert set(tasks)==set(original)
    paths=[RUN/'protocol.json',V4/'protocol.json',Path(__file__).resolve(),V1/'run_study.py',V1/'study_io.py',V2/'run.py',
           CORP/'protocol.json',CORP/'development.json',OLD/'gen_index.json',OLD/'generation.lock.json',OLD/'predictions.lock.json']
    idx={};audit={}
    for t in tasks:
        h=original[t][P['parent_arm']];src=OLD/'gen_inputs'/(h+'.json');p=from_lock(src,lock)
        selection=OLD/'selection'/(t+'.json');sel=from_lock(selection,lock)
        assert [s['id'] for s in p['support']]==sel['contrast'] and len(sel['contrast'])==2
        assert p['instruction']==native.GEN+' '+native.VARIANT['direct'] and list(p['input']['endpoints'])==['function']
        objective=p['input']['objective']
        assert not re.search(r'\b(CVE[- ]?\d+|exploit|vulnerabilit(?:y|ies)|arbitrary code execution|remote code execution|denial.of.service|authentication bypass|credential theft|SQL injection|privilege escalation|buffer overflow|malware)\b',objective,re.I)
        candidate={**p,'instruction':native.GEN+' '+V['instruction']}
        assert all(p[k]==candidate[k] for k in p if k!='instruction') and len(wire(candidate))<=P['budget']['wire_byte_safety_limit']
        cid=key(candidate);out=RUN/'gen_inputs'/(cid+'.json');save(out,candidate);idx[t]=cid;paths.extend([src,selection,out])
        audit[t]={'source_hash':h,'candidate_hash':cid,'ordered_support':sel['contrast'],'old_wire_bytes':len(wire(p)),'new_wire_bytes':len(wire(candidate)),
                  'same_noninstruction_fields':True,'reused_source_event_excerpt_markers':sum(x[2].count('[VISIBLE EXCERPT: middle omitted]') for tr in p['support'] for x in tr['events'])}
    save(RUN/'gen_index.json',idx);save(RUN/'design_audit.json',audit)
    reg(RUN/'design.lock.json',paths+[RUN/'gen_index.json',RUN/'design_audit.json']);verify(RUN/'design.lock.json')
def execute(phase):
    native.jdir=lambda _:RUN;native.checked_obj=shared.checked;shared.RUN=RUN
    native.run_jobs('coding-decision-boundary',phase,4)
def gen():
    verify(RUN/'design.lock.json');execute('gen')
    for h in load(RUN/'gen_index.json').values():shared.validate_job('gen',h)
    reg(RUN/'generation.lock.json',[RUN/'design.lock.json',*(RUN/'gen_outputs').glob('*.json'),*(RUN/'attempts/gen').glob('*/*.json')])
def prep_scores():
    verify(RUN/'design.lock.json');verify(RUN/'generation.lock.json');shared.RUN=RUN
    lock=inherited_lock('score');orig=from_lock(OLD/'score_index.json',lock);g=load(RUN/'gen_index.json');positions={};audit={}
    paths=[RUN/'generation.lock.json',RUN/'design.lock.json',OLD/'score_index.json']
    for t in planned():
        packets={a:from_lock(OLD/'score_inputs'/(orig[t][a]+'.json'),lock) for a in OLD_ARMS}
        src=packets[P['parent_arm']]
        frozen={k:v for k,v in src.items() if k!='rubric'}
        assert all(packed(frozen)==packed({k:v for k,v in item.items() if k!='rubric'}) for item in packets.values())
        assert src['instruction']==native.JUDGE and len(src['queries'])==2 and len({q['id']for q in src['queries']})==2
        crit=shared.validate_job('gen',g[t])['criteria'];candidate={**src,'rubric':crit};h=key(candidate)
        assert len(wire(candidate))<=P['budget']['wire_byte_safety_limit']
        path=RUN/'score_inputs'/(h+'.json');save(path,candidate)
        positions[t]=h;audit[t]={'ordered_query_ids':[q['id']for q in src['queries']],
                                 'old_wire_bytes':len(wire(src)),'new_wire_bytes':len(wire(candidate)),
                                 'identical_all_other_fields_to_four_arms':True,'grading_payload_without_rubric_sha256':key(frozen),
                                 'query_middle_omission_markers':sum(x[2].count('[VISIBLE EXCERPT: middle omitted]') for q in src['queries'] for x in q['events']),
                                 'submitted_patch_middle_omission_markers':sum(q.get('submitted_patch','').count('[VISIBLE EXCERPT: middle omitted]') for q in src['queries'])}
        paths += [path,*[OLD/'score_inputs'/(orig[t][a]+'.json') for a in OLD_ARMS]]
    save(RUN/'score_index.json',positions);save(RUN/'score_audit.json',audit)
    reg(RUN/'evaluation_inputs.lock.json',paths+[RUN/'score_index.json',RUN/'score_audit.json'])
def scores():
    verify(RUN/'evaluation_inputs.lock.json');execute('score')
    out=[]
    for t,h in load(RUN/'score_index.json').items():
        judgments=shared.validate_job('score',h)['judgments'];assert len(judgments)==2
        out.extend({'task':t,'arm':NEW,'score_id':h,**j} for j in judgments)
    assert len(out)==len({(r['task'],r['query'])for r in out})==20
    save(RUN/'predictions.json',{'rows':out})
    reg(RUN/'predictions.lock.json',[RUN/'design.lock.json',RUN/'generation.lock.json',RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',*(RUN/'score_outputs').glob('*.json'),*(RUN/'attempts').glob('*/*/*.json')])
    verify(RUN/'predictions.lock.json')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('stage',choices=['prepare','gen','score','all','verify']);opts=a.parse_args()
    if opts.stage in ('prepare','all'):prep_gen()
    if opts.stage in ('gen','all'):gen()
    if opts.stage in ('score','all'):prep_scores();scores()
    if opts.stage=='verify':
        for f in ('design','generation','evaluation_inputs','predictions'):verify(RUN/(f+'.lock.json'))
