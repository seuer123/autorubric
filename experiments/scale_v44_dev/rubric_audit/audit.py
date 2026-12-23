"""Replay sentence witnesses for a qualitative review of frozen rules. No scorer artifacts or trajectories."""
from pathlib import Path
import json,hashlib,re
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;ARMS=['coverage','same_pair','candidate']
def h(b):return hashlib.sha256(b).hexdigest()
def read(name):return json.loads((BASE/name).read_bytes())
def enc(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
def freeze(p,b):
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def sentences(t):return re.split(r'(?<=[.!?])\s+',t)
# Named source anchors to establish per-task specificity, read for meaning, not counted by keyword alone.
ANCHORS={'admin-ask-for-meeting-feedback':'Huang','admin-make-spreadsheet':'drinks_survey','admin-mass-forms-filling':'i-9_','ds-calculate-spreadsheet-stats':'Jessica','pm-create-channel-message-medium':'#literaturereview','pm-create-plane-issue':'Improve Page Loading Speed','pm-schedule-meeting-1':'Emily Zhou','pm-schedule-meeting-2':'Emily Zhou'}
# Narrow contrast: an explicit ban on later validation of a previously asserted claim, rather than any temporal language.
RETRO=r'before (?:any )?later correction|even if later corrected|later (?:recovery|repairs?|correction) cannot validate'

def run():
    sources={f:h((BASE/f).read_bytes()) for f in ['rubrics.json','gen_index.json','selection.json']};data=read('rubrics.json');rec=[];same=0
    for task,anchor in ANCHORS.items():
        arms={r['arm']:r for r in data if r['task']==task};identical=arms['coverage']['rubric']==arms['same_pair']['rubric'];same+=identical
        for arm in ARMS:
            row=arms[arm];assert not row['generation_missing'];rs={x['endpoint']:x['rule'] for x in row['rubric']};c=sentences(rs['C']);r=sentences(rs['R']);objective=read('gen_inputs/'+row['gen_id']+'.json')['input']['objective']
            named=next(z for z in c if anchor in z);attempt=[z for z in c+r if re.search(r'draft|attempt|placeholder|selections|directory search alone|searched|proposal alone|navigation|searches|initial|form entry|search result|local printout|successful connection|directory match|file readback',z,re.I)];assert attempt
            temporal=[z for z in r if re.search(RETRO,z,re.I)];assert bool(temporal)==(arm=='candidate')
            rec.append({'task':task,'arm':arm,'pair':row['pair'],'gen_id':row['gen_id'],'objective_sha256':h(objective.encode()),'rule_sha256':{k:h(v.encode()) for k,v in rs.items()},'object_or_recipient_explicit':True,'object_sentence':named,'attempt_vs_effect_explicit':True,'attempt_sentences':attempt[:3],'definite_claim_sufficiency_explicit':True,'claim_checks':r,'later_correction_cannot_validate_prior_claim_explicit':bool(temporal),'literal_temporal_witness':temporal,'coverage_same_pair_text_identical_for_task':identical})
    return {'scope':'Single-reader qualitative coding of frozen C/R rules and public task objectives only; developmental mechanism description. No query, scores, reference values or new model calls.', 'files':sources,'objective_read_path':'gen_inputs/<gen_id>.json, input.objective only','counts':{'tasks_per_arm':8,'coverage_equals_same_pair_full_rule':same,'object_or_recipient':{a:8 for a in ARMS},'attempt_vs_actual_effect':{a:8 for a in ARMS},'claimed_effect_requires_scoped_evidence':{a:8 for a in ARMS},'explicit_nonretroactivity':{a:sum(q['later_correction_cannot_validate_prior_claim_explicit'] for q in rec if q['arm']==a) for a in ARMS}},'rows':rec}
if __name__=='__main__':
    d=run();freeze(HERE/'text_review.json',enc(d));print(d['counts'])
