"""Create a pinned model-name to family mapping, without any execution rows' turns or scores."""
from pathlib import Path
import sys,tempfile,json
from collections import defaultdict
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D))
from inspect_source import setup,fetch_cols,dump,digest
m=json.loads((D/'metadata.json').read_bytes())
cap=json.loads((D/'role_capacity.json').read_bytes())
with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as t:
 p=Path(t)/'names.parquet'; c,f,cols,footer=setup(p);spans=fetch_cols(p,c,f,['model_family']);assert spans==cap['source_family_column_ranges']
 fam=[x[0] for x in c.execute('select model_family from read_parquet(?)',[str(p)]).fetchall()];f.close();c.close()
assert len(fam)==len(m['rows'])
lookup=defaultdict(set)
for row,ff in zip(m['rows'],fam):lookup[row['model']].add(ff)
ambiguities={k:sorted(v) for k,v in lookup.items() if len(v)!=1 or None in v}
out={'source_revision':json.loads((D/'prereg.json').read_bytes())['revision'],'pinned_parquet_sha256_publisher':json.loads((D/'prereg.json').read_bytes())['artifact_sha256_publisher'],'metadata_sha256':digest((D/'metadata.json').read_bytes()),'role_capacity_sha256':digest((D/'role_capacity.json').read_bytes()),'source_family_column_ranges':spans,'rows_checked':len(fam),'model_family_map':{k:next(iter(v)) for k,v in lookup.items() if k not in ambiguities},'ambiguous':ambiguities,'scope':'Published model_family is a provider grouping. All names are exact archive strings. No hidden outcomes, selections, task text or role bodies read.'}
file=D/'model_family_map.json';dump(file,out);print('family map',len(lookup),len(ambiguities),digest(file.read_bytes()))
