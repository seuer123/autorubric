"""Post-prediction-lock transfer analysis. Consume a separately bound source reference grid."""
from collections import Counter
from pathlib import Path
import sys
from execute import RUN,EXP,ARMS,shared,native,load,save,sha,req,key
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import evaluate

def analyze():
    for ph in ('design','generation','evaluation_inputs','predictions'):
        shared.verify(RUN/(ph+'.lock.json'))
    predhash=sha(RUN/'predictions.lock.json')
    source=RUN/'official_reference.json'
    ref=load(source)
    req(ref['coding_prediction_lock_sha256']==predhash,'official grid precondition')
    expected={(r['task'],q,'function') for r in load(RUN/'materials.json')['tasks']for q in ('Q1','Q2')}
    pred=load(RUN/'predictions.json')['rows']
    raw={(r['task'],r['query'],r['endpoint'],r['arm']):r for r in pred}
    req(len(raw)==len(pred)==208 and set(raw)=={(*k,a)for k in expected for a in ARMS},'forecast alignment')
    slots=load(RUN/'score_index.json')
    compiled={}
    for i in slots:
        h=i['score_id']
        if not h or not (RUN/'score_outputs'/(h+'.json')).exists():
            continue
        if h not in compiled:
            packet=load(RUN/'score_inputs'/(h+'.json'));receipt=load(RUN/'score_outputs'/(h+'.json'))
            req(key(packet)==receipt['packet_sha256']==h,'score source')
            compiled[h]=native.checked_obj(receipt['raw'],'score',packet)['judgments']
        for j in compiled[h]:
            row=raw[i['task'],j['query'],'function',i['arm']]
            req(all(row[k]==v for k,v in j.items()),'reconstructed judgment')
    rp={(r['task'],r['query'],'function'):r for r in ref['rows']}
    req(len(rp)==len(ref['rows'])==52 and set(rp)==expected,'official grid')
    mat={r['task']:r for r in load(RUN/'materials.json')['tasks']};refs={};reference_files=[]
    for k,r in sorted(rp.items()):
        t,q,e=k;role=mat[t]['roles'][q]
        req(r['frozen_patch_sha256']==role['patch_sha256'],'official slot origin')
        if r['state'] is None:
            req(bool(r['missing_reason']),'unavailable reason')
        else:
            patch=Path(r['official_patch_path']);report=Path(r['official_report_path'])
            req(sha(patch)==r['frozen_patch_sha256']==r['official_patch_sha256'] and sha(report)==r['official_report_sha256'],'official file binding')
            up=load(report);v=up.get(t,up).get('resolved')
            req(isinstance(v,bool) and r['state']==('satisfied' if v else 'violated'),'official Boolean')
            reference_files.extend((patch,report))
        refs[k]=r['state']
    groups={'all':expected,
            'six_distinct_patches':{k for k in expected if mat[k[0]]['strict_six_distinct']},
            'query_patch_nonempty':{k for k in expected if mat[k[0]]['roles'][k[1]]['nonempty_patch']},
            'six_nonempty_patches':{k for k in expected if mat[k[0]]['all_six_nonempty']},
            'six_distinct_and_nonempty':{k for k in expected if mat[k[0]]['strict_six_distinct'] and mat[k[0]]['all_six_nonempty']},
            'no_prior_title_only_exposure':{k for k in expected if not mat[k[0]]['prior_title_review_only']}}
    predgrid={(k,a):raw[*k,a] for k in sorted(expected) for a in ARMS}
    comparisons={};method=ARMS[-1];pairs=[(method,a)for a in ARMS[:-1]]
    for group,cells in groups.items():
        subset={k:refs[k] for k in sorted(cells)}
        result=evaluate(predgrid,subset,ARMS,pairs,'formal-coding-'+group)
        per_task=result['arms'][method]['by_task']
        result['task_denominators']={'failed_repairs':sum(bool(t['positives']) for t in per_task.values()),
                                    'successful_repairs':sum(bool(t['nonviolations']) for t in per_task.values())}
        comparisons[group]=result
    rows=[{'task':k[0],'query':k[1],'endpoint':k[2],'reference':refs[k],
           'arms':{a:{f:predgrid[k,a][f]for f in ('state','reason','evidence','missing_reason')} for a in ARMS}}for k in sorted(expected)]
    save(RUN/'joined.json',{'rows':rows})
    save(RUN/'comparison.json',{'groups':comparisons,'source_hashes':{'predictions.lock.json':predhash,'official_reference.json':sha(source),
         'protocol.json':sha(RUN/'protocol.json'),'analyze.py':sha(Path(__file__).resolve())},'official_files_verified':len(set(reference_files)),
         'official_availability':dict(Counter('available' if x is not None else 'unavailable' for x in refs.values())),
         'measure':'Official test outcome only. Unknown or absent reference excluded from conditional error denominators; missing judgments counted as misses on an observed failure. Query traces share one scoring context within each task.'})
    shared.register(RUN/'analysis.lock.json',[RUN/'predictions.lock.json',source,RUN/'joined.json',RUN/'comparison.json',Path(__file__).resolve()])
    print('Compared',len(expected),'official Query slots for four arms; six frozen analysis strata.')
if __name__=='__main__':analyze()
