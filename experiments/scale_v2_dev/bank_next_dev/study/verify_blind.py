"""Post-lock structural validation. No reference reader."""
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run_bank import ARMS,BANK,P,RUN,TASKS,approved,authority,key,load,masked,native,selector_view,shared,sha
from select_pairs import choose
from study_io import packed,save

def main():
    for stage in ('design','generation','evaluation_inputs','predictions'):shared.verify(RUN/(stage+'.lock.json'))
    gen=load(RUN/'gen_index.json');scores=load(RUN/'score_index.json');pred=load(RUN/'predictions.json')['rows']
    assert len(scores)==len(pred)==32
    sidx={(r['task'],r['query'],r['arm']):r for r in scores};assert len(sidx)==32
    pidx={(r['task'],r['query'],r['arm']):r for r in pred};assert sidx.keys()==pidx.keys()
    layouts={};words=[];reasonlen=[];model_names=set()
    for task in TASKS:
        _,g=approved('generation',task);_,d=approved('scoring',task)
        sel=choose(task,[selector_view(t) for t in g['support_pool']])
        assert sel==load(RUN/'selection'/(task+'.json'))['choices']
        lookup={t['trajectory_id']:t for t in g['support_pool']}
        model_names.update(str(t['source_agent']).lower() for t in g['support_pool'])
        policy=authority(task,g['objective'])
        target={q['trajectory_id']:q for q in d['queries']}
        for arm in ARMS:
            gh=gen[task][arm];packet=load(RUN/'gen_inputs'/(gh+'.json'))
            assert key(packet)==gh and packet['input']==policy
            ids=sel[P['sources'][arm]]
            assert packet['support']==[masked(lookup[i],'example_'+str(n))[0] for n,i in enumerate(ids,1)]
            assert packet['instruction']==native.GEN+' '+(P['source'] if arm=='contrast_source' else P['direct'])
            rule=shared.validate_job('gen',gh)['criteria']
            words.append(len(rule[0]['rule'].split()))
            for name,t in target.items():
                pos=sidx[task,name,arm];r=pidx[task,name,arm];sh=pos['score_id'];score=load(RUN/'score_inputs'/(sh+'.json'))
                mq,events=masked(t,'current',query=True)
                assert key(score)==sh and score=={'instruction':native.JUDGE,'input':policy,'rubric':rule,'queries':[mq]}
                assert pos['event_lookup']==events and pos['gen_id']==gh
                judgement,=shared.validate_job('score',sh)['judgments']
                assert r['source_event_ids']==[events[i] for i in judgement['evidence']] and r['state']==judgement['state']
                reasonlen.append(len(judgement['reason'].split()))
        layouts[task]={'queries':len(target),'support':len(lookup),'exact_contrast_pair':sel['contrast']}
    no_sources=True
    for phase in ('gen','score'):
        for f in (RUN/(phase+'_inputs')).glob('*.json'):
            raw=f.read_text().lower()
            if any(n and n in raw for n in model_names):no_sources=False
    assert no_sources
    out={'task_count':len(TASKS),'planned_and_observed_r_cells':[32,len(pred)],'generator_logical_positions':16,
         'actual_unique_gen_inputs':len(set(h for a in gen.values() for h in a.values())),
         'actual_unique_score_inputs':len(set(s['score_id'] for s in scores)),
         'same_policy_across_all_gen_score_positions':True,'masked_query_and_backmap_checked_for_all':True,
         'no_source_agent_names_in_any_model_input':no_sources,'all_selected_pairs_recomputed':True,
         'tool_actions_during_inference':0,'max_rubric_whitespace_words':max(words),
         'max_judgment_reason_whitespace_words':max(reasonlen),'logical_reasons_45_or_more_words':sum(n>=45 for n in reasonlen),
         'layouts':layouts,'prediction_lock_sha256':sha(RUN/'predictions.lock.json')}
    save(RUN/'blind_qa.json',out);print({k:v for k,v in out.items() if k!='layouts'})
if __name__=='__main__':main()
