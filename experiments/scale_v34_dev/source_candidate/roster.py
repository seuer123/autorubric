"""Freeze one outcome-blind four-model witness from exact task and seed metadata."""
from collections import defaultdict,Counter
from pathlib import Path
import hashlib,json
H=Path(__file__).resolve().parent
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,obj):
 b=(json.dumps(obj,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
def calc():
 assert digest(H/'prereg.json')=='10790531ec02a750e4493de53acef2be31cd90f5f88cb678bbf8f41ebea8caba'
 m=json.loads((H/'metadata.json').read_bytes());rows=m['rows']
 groups=defaultdict(lambda:defaultdict(list))
 for ix,r in enumerate(rows):groups[r['game'],r['seed']][r['model']].append((ix,r))
 eligible={k:models for k,models in groups.items() if len(models)>=4}
 basic=sorted(k for k in eligible if 'pickandplacesimple' in k[0].lower())
 assert basic
 k=basic[0];models=eligible[k]
 selected=[]
 for model in sorted(models)[:4]:
  ix,r=min(models[model],key=lambda a:a[1]['transcript_id'])
  selected.append({'role':('S1','S2','S3','Q1')[len(selected)],'row':ix,**r})
 out=dict(task=k[0],seed=k[1],selected=selected,source_sha256=digest(H/'metadata.json'),prereg_sha256=digest(H/'prereg.json'),
          identity_only={'rows':len(rows),'unique_transcript_ids':len({r['transcript_id'] for r in rows}),'distinct_model_names':len({r['model'] for r in rows}),'distinct_game_labels':len({r['game'] for r in rows}),'distinct_seeds':len({r['seed'] for r in rows}),'class_seed_keys':len(groups),'class_seed_with_at_least_four_named_models':len(eligible),'distinct_models_per_key_distribution':dict(Counter(len(v) for v in groups.values()))})
 dump(H/'witness.lock.json',out)
 print(out['task'],out['seed'],[(r['role'],r['row'],r['model']) for r in selected],out['identity_only'],digest(H/'witness.lock.json'))
if __name__=='__main__':calc()
