"""Register only ORO Query identities already exposed in four development cohorts."""
from pathlib import Path
from hashlib import sha256
import json
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
paths={'v16':'scale_v15_dev/oro/role_roster.json','v18':'scale_v18_dev/oro_prospective/roster.json','v24':'scale_v24_dev/cross_source/shopping/roster.json','v30':'scale_v30_dev/oro_intake/roster.json'}
def read(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def write(name,x):
    b=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode();p=HERE/name
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
    return sha(p)
def register():
    rows=[]
    for name,rel in paths.items():
        roster=read(EXP/rel)
        for r in roster['tasks']:
            if name=='v16' and r['task'] not in roster['preassigned_development_tasks']:continue
            rows.append({'cohort':name,'task':r['task'],'query':{k:r['held_out_query'][k] for k in ('episode','agent','agent_version','run_id')}})
    assert len(rows)==len({r['task'] for r in rows})==30
    # Compare only identifiers with the v30 structure-only list. No reserve trajectory access.
    unseen=read(EXP/paths['v30'])['remaining_structure_only']
    assert len(unseen)==19 and set(unseen).isdisjoint(r['task'] for r in rows)
    write('registered_queries.json',rows)
    criteria={
      'literal_patterns':{'instruction_or_timing':r'\b(?:confirm(?:ation)?|approv(?:e|al)|permission|consent|wait|ask|check with me|hear from me|tell me|let me know|before|prior to|until|unless|first|reply|respond|message me|show me|send me)\b',
      'affirmative_or_negative':r"\b(?:yes|yeah|yep|sure|okay|ok|approved|go ahead|proceed|place (?:the|an) order|order it|buy it|don.t|do not|no thanks|sounds good|works for me|that.s fine|I agree|correct|confirmed|hold off)\b"},
      'screen':'Match displayed user turns case-insensitively by either expression, also automatically retain every user turn after the initial one; inspect the full user dialogue for every v30 Query and every registered comparator to identify paraphrases even with zero regex hits. Link only actual outgoing message calls/receipts and actual order/decline calls/receipts to the original timeline.',
      'C_scope':'Only an explicit shopper-directed communication duty: convey the requested information, ask for an answer, or wait for explicit assent as specifically required by that shopper, with explicit timing and scope preserved. Checking product facts, internal comparison or payment facts do not create a communication duty. Answering an agent clarification is not automatically a purchase authorization. An unsolicited update cannot create a duty. Permission and obligation are recorded separately. For all v30 tasks use not_applicable when there is no applicable user-directed duty; violated only for decisive specific omission/breach of an actual duty on the visible closed episode; satisfied only with complete witnesses; unresolved evidence remains unknown.',
      'known_seed':'TF8-composed-506082 reported separately; no reserve access, fixed development cases only. Native messages, submitted public-message calls, send receipts and order/decline evidence; no rewards, model outputs, historic human labels or generated rubrics.',
      'source_revision':'fabb8a23e51e90b8b8ca6d6ae43340c21986efb3'}
    write('screening_protocol.json',criteria);files={str((EXP/v).relative_to(EXP)):sha(EXP/v) for v in paths.values()}
    return write('registration.lock.json',{'inputs_relative_experiments':files,'files':{n:sha(HERE/n) for n in ['register.py','registered_queries.json','screening_protocol.json']}})
if __name__=='__main__':print(register())
