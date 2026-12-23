"""Paired common-response and original source-checked sensitivity, with explicit selection denominators."""
from collections import Counter
import argparse
from pathlib import Path
from run import HERE,OUT,PREVIOUS,V7,check,seal,read,dump
from analysis import key,transition
def build():
    check(HERE/'common_reads_plan.lock.json');check(OUT/'reference.lock.json');check(HERE/'paired_reference.lock.json')
    new={key(r):r for r in read(OUT/'labels.json')['rows']};old={key(r):r for r in read(PREVIOUS/'labels.json')['rows']}
    direct={key(r):r for r in read(V7/'trace_checks/cells.json')['rows']}
    result={}
    for ep in ('C','R'):
        epkeys=[k for k in old if k[2]==ep]
        def both12(k):
            return all(table[k]['reader_states'].get(role)for table in (old,new)for role in ('first','second'))
        cohorts={
            'both_runs_all_first_second_readings_valid':[k for k in epkeys if both12(k)],
            'either_two_grounded_reader_agreements_both_runs':[k for k in epkeys if new[k]['resolution']=='consensus' and old[k]['resolution']=='consensus'],
            'two_nonunknown_grounded_reference_states_both_runs':[k for k in epkeys if new[k]['resolution']=='consensus' and old[k]['resolution']=='consensus' and new[k]['state']!='unknown' and old[k]['state']!='unknown'],
            'preexisting_source_audit_whole_endpoint_known':[k for k in epkeys if direct[k]['state']!='unknown']}
        result[ep]={}
        for name,keys in cohorts.items():
            chosen={k:old[k]['state']for k in keys}
            info=transition(chosen,{k:new[k]['state']for k in keys})
            info.update({'all_planned':len(epkeys),'selected_query_ids':[k[1]for k in keys],'excluded':len(epkeys)-len(keys)})
            if name=='preexisting_source_audit_whole_endpoint_known':
                info['old_matching_direct']=sum(old[k]['state']==direct[k]['state']for k in keys)
                info['new_matching_direct']=sum(new[k]['state']==direct[k]['state']for k in keys)
            result[ep][name]=info
    dump(HERE/'common_reads.json',{'comparisons':result,'limits':'Complete-case and consensus subsets can be selected by formatting availability and reader uncertainty. The independent source audit covers all C but only five R nonviolations; neither independent human R violation labels nor new tasks are present.'})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['freeze','analyze']);a=p.parse_args()
    if a.mode=='freeze':
        assert not(OUT/'reference.lock.json').exists();seal(HERE/'common_reads_plan.lock.json',[Path(__file__).resolve(),HERE/'analysis_plan.lock.json'])
    else:build()
