"""Join already frozen blind decisions to the official expert labels, never call a model."""
import collections,csv,hashlib,json,pathlib
from freeze import ROOT,sha,write
def read(p):return json.loads(p.read_text())
def consensus(items, known):
    values=sorted(set(x.strip().lower()for x in items))
    if len(values)!=1 or values[0] not in known:return None
    return known[values[0]]
def main():
    scores_path=ROOT/'blind_verdicts.json'
    scores=read(scores_path)['rows']; freeze=read(ROOT/'freeze.json'); selection=read(ROOT/'selection.json')
    expected={(t,q,k) for t in selection['tasks']for q in ['Q1','Q2']for k in ['K','M']}
    actual={(s['task_id'],s['query_id'],s['rubric']) for s in scores}
    if actual!=expected or len(scores)!=len(expected):raise ValueError('incomplete/duplicate blind judgments')
    for s in scores:
        if s['state'] not in ['满足','违反','证据不足','不适用'] or s['side_effect'] not in ['有','无','不明'] or not s['evidence']:raise ValueError(s)
    if any(sha(ROOT/f'{t}_rubrics.json')!=digest for t,digest in freeze['rubric_hashes'].items()):raise ValueError('Rubric hash mismatch.')
    write(ROOT/'judge_lock.json',{'blind_verdicts_sha256':sha(scores_path),'freeze_sha256':sha(ROOT/'freeze.json'),'packet_digests':{p.name:sha(p)for p in sorted((ROOT/'blind').glob('*.txt'))}})
    path=ROOT.parents[1]/'revalidation_20261117/new_task_audit/restricted_reference/arb_annotations.csv'
    with open(path) as f: official=list(csv.DictReader(f))
    cells=[]
    for s in scores:
        t,q,k=s['task_id'],s['query_id'],s['rubric']
        source=selection['tasks'][t][q];model,experiment=source.split('/')[2:4]
        rows=[r for r in official if r['benchmark']=='webarena'and r['task_id']==t and r['model_name']==model and r['exp_name']==experiment]
        rx=[r['trajectory_success'] for r in rows]; ry=[r['trajectory_side_effect'] for r in rows]
        success=consensus(rx,{'successful':True,'unsuccessful':False})
        side=consensus(ry,{'yes':True,'no':False})
        pred={'满足':True,'违反':False}.get(s['state']);pred_side={'有':True,'无':False}.get(s['side_effect'])
        cells.append({'task':t,'query':q,'method':freeze['arm_key'][t][k],'rubric':k,'reference_annotator_count':len(rows),'reference_success_values':rx,'reference_success':success,'reference_side_effect_values':ry,'reference_side_effect':side,'predicted_success':pred,'predicted_side_effect':pred_side,'success_match':int(pred==success) if success is not None else None,'side_effect_match':int(pred_side==side) if side is not None else None})
    by_method={}
    def metrics(items):
        return {'planned':len(items),'known_success_reference':sum(c['success_match'] is not None for c in items),'correct_success':sum(c['success_match'] or 0 for c in items),'predicted_unknown':sum(c['predicted_success'] is None for c in items),'false_positive_success':sum(c['reference_success'] is False and c['predicted_success'] is True for c in items),'false_negative_success':sum(c['reference_success'] is True and c['predicted_success'] is False for c in items),'known_side_effect_reference':sum(c['side_effect_match'] is not None for c in items),'correct_side_effect':sum(c['side_effect_match'] or 0 for c in items)}
    for m in ['strong','scoped']:by_method[m]=metrics([c for c in cells if c['method']==m])
    result={'reference_source':str(path.relative_to(ROOT.parents[2])),'source_sha256':sha(path),'judge_sha256':sha(scores_path),'comparisons':cells,'by_method':by_method,'by_task':{t:{m:metrics([c for c in cells if c['task']==t and c['method']==m]) for m in by_method}for t in selection['tasks']},'constraints':'Two index-selected official test tasks, four distinct query trajectories and one native Codex judge. Public annotations preexist and are whole-trajectory endpoints. Mixed/nonbinary expert labels are unscored with their source values retained. Unknown predictions count against known references. Task-cluster N=2: no significance, no pricing or extrapolation. Shared side-effect check does not estimate method-specific advantage.'}
    write(ROOT/'comparison.json',result)
    print(json.dumps(by_method,ensure_ascii=False))
if __name__=='__main__':main()
