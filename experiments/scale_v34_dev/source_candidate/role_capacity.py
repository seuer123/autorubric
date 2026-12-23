"""Post-registration metadata-only audit requested separately; the witness definition remains frozen."""
from collections import defaultdict,Counter
from pathlib import Path
from inspect_source import HERE,setup,fetch_cols,dump,digest
import json,tempfile
with tempfile.TemporaryDirectory(dir=HERE) as tmp:
    p=Path(tmp)/'family.parquet';c,f,cols,footer=setup(p)
    ranges=fetch_cols(p,c,f,['model_family']);families=c.execute('select model_family from read_parquet(?)',[str(p)]).fetchall();c.close();f.close()
m=json.loads((HERE/'metadata.json').read_bytes())['rows'];assert len(families)==len(m)
stats=defaultdict(Counter);counts=[]
for game,seed in sorted({(r['game'],r['seed']) for r in m}):
    rows=[(r,s[0]) for r,s in zip(m,families) if (r['game'],r['seed'])==(game,seed)]
    classes={r['agent_type'] for r,_ in rows}
    by={a:len({r['model'] for r,_ in rows if r['agent_type']==a}) for a in classes}
    fams={s for _,s in rows if s is not None and str(s).strip()};mods={r['model'] for r,_ in rows}
    subset='Unseen' if game.endswith('Unseen') else 'Seen'; assert game.endswith(subset)
    flags={'keys':True,'four_models':len(mods)>=4,'four_models_in_one_agent_type':max(by.values())>=4,'three_model_families':len(fams)>=3,'four_models_and_three_families_within_one_agent_type':any(by[a]>=4 and len({s for r,s in rows if r['agent_type']==a and s})>=3 for a in classes)}
    for k,yes in flags.items():
        if yes:stats[subset][k]+=1;stats['all'][k]+=1
    counts.append(dict(game=game,seed=seed,models=len(mods),model_families=len(fams),models_by_agent_type=by))
selected=json.loads((HERE/'witness.lock.json').read_bytes())['selected']
out=dict(sha256_metadata=digest((HERE/'metadata.json').read_bytes()),source_family_column_ranges=ranges,subset_counts=stats,source_model_family_labels=sorted({v[0] for v in families if v[0]}),family_of_witness={r['role']:families[r['row']][0] for r in selected},keys=counts)
dump(HERE/'role_capacity.json',out);print(out['subset_counts'],out['family_of_witness'])
