"""Offline end-to-end checks of the 24 rerun reference inputs, jobs, pairing and named source checks."""
from collections import Counter
from pathlib import Path
from run import HERE,OUT,PREVIOUS,V2,V7,ref,read,sha,h,check,compare_events
from analysis import analyze
from common_reads import build
from study_io import packed
def main():
    check(HERE/'delivery.lock.json')
    analyze();build()
    run_slots={r['query']:r['construction']for r in read(HERE/'paired_prompts.json')['rows']}
    packed_deltas=Counter()
    for row in read(OUT/'plan.json')['rows']:
        old=read(PREVIOUS/'inputs'/row['input']);new=read(OUT/'inputs'/row['input'])
        assert (new['policy'],new['endpoints'],new['review_ids'])==(old['policy'],old['endpoints'],old['review_ids'])
        compare_events(old['events'],new['events'])
        assert new['events']==read(V2/'reference'/row['input'])['query']['events']
        for slot in run_slots[row['alias_query']]:
            role=slot['role'];left=(ref.PROMPT+' '+ref.old.NOTES[role]+'\n<source>\n'+packed(old)+'\n</source>').encode()
            right=(ref.PROMPT+' '+ref.old.NOTES[role]+'\n<source>\n'+packed(new)+'\n</source>').encode()
            assert (h(left),h(right),len(right)-len(left))==(slot['old_prompt_sha256'],slot['new_prompt_sha256'],slot['new_minus_old'])
            packed_deltas[role]+=len(right)-len(left)
    assert set(packed_deltas.values())=={702}
    rows=read(OUT/'labels.json')['rows'];assert len(rows)==48
    print('PASS: 12 paired tasks, 24 corrected Query, 48 endpoint cells, three hypothetical role prompts per Query, actual read schedule and source-only evidence checks; no new calls.')
if __name__=='__main__':main()
