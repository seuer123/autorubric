"""Classify event provenance without interpreting a tool-call preamble as delivered customer speech."""
from pathlib import Path
from collections import Counter
from compare import BASE,load,save,sha
def main():
    source={}
    for batch in ('fresh','next_cohort'):
        b=BASE/batch
        grouped={}
        for material,slot in [('generation','support_pool'),('scoring','queries')]:
            c=Counter();trace_table={}
            for p in sorted((b/material).glob('*.json')):
                for t in load(p)[slot]:
                    speech=[e['id'] for e in t['events'] if e['role']=='assistant' and not e.get('tool') and e.get('text')]
                    co=[e['id'] for e in t['events'] if e['role']=='assistant' and e.get('tool') and e.get('text')]
                    th=[e['id'] for e in t['events'] if e['role']=='assistant' and e.get('tool')=='think']
                    trace_table[p.stem+'/'+t['trajectory_id']]={'standalone_speech':speech,'coemitted_text':co,'internal_calls':th}
                    c.update({'trajectories':1,'standalone_speech_events':len(speech),'coemitted_text_events':len(co),'runs_with_coemitted_text':int(bool(co)),'internal_calls':len(th)})
            grouped[material]={'counts':dict(c),'ids':trace_table}
        source[batch]=grouped
    commit='59a200c6d575d595120f1cb70fea53cef0632f6b';repo='https://github.com/sierra-research/tau-bench/blob/'+commit+'/tau_bench/'
    save(BASE/'visibility.json',{'semantics':'Published tool-calling implementation dispatches named tools or respond; only respond sends its content to the simulated user. Text emitted alongside a tool is an observation of assistant computation, not by itself evidence of customer-facing language. Tool returns are still evidence for factual checks. Version is the public archive, no per-trial runtime attestation.',
        'sources':[repo+'agents/tool_calling_agent.py#L83-L93',repo+'envs/base.py#L95-L102'],
        'cohorts':source,'eighteen_source_redaction':load(BASE/'next_cohort/projection_audit.json')['counts']})
if __name__=='__main__':main()
