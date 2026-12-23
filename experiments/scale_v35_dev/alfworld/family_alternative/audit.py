"""Metadata-only audit of the publisher's native ALFWorld population-run parquet."""
from pathlib import Path
import sys,tempfile,json,hashlib,collections
H=Path(__file__).resolve().parent
EXP=H.parents[2];lib=EXP/'scale_v34_dev/source_candidate'
sys.path.insert(0,str(lib))
import inspect_source as ranged
REV='d84d6454fc5fcc337e2527533f484b79cf6f0872'
BASE='https://huggingface.co/datasets/toeunkim/matm-trajectories/resolve/'+REV+'/'
ranged.URL=BASE+'alfworld/population_runs.parquet'
ranged.N=4237969
def write(n,d):ranged.dump(H/n,d)
allowed=['environment','source_type','cohort','model','task_type','task_id','fold','retrieval_type','retrieval_condition','retrieval_strategy','k','top_k','max_steps','condition','method','split','gamefile','scenario_id']
with tempfile.TemporaryDirectory(dir=H) as tmp:
 path=Path(tmp)/'meta.parquet';c,f,cols,foot=ranged.setup(path);safe=[x for x in cols if x in allowed]
 spans=ranged.fetch_cols(path,c,f,safe)
 result=c.execute('select '+','.join('"'+k+'"' for k in safe)+' from read_parquet(?)',[str(path)]).fetchall()
 data=[dict(zip(safe,v)) for v in result];c.close();f.close()
write('metadata.json',{'population_parquet_url':ranged.URL,'publisher_sha256':'626e2e6351d763739b0e2695a1bc442e1c851c1153c44301017739e3bd1155aa','source_revision':REV,'parquet_bytes':ranged.N,'footer':foot,'column_names':cols,'allowed_columns_observed':safe,'read_ranges':spans,'rows':data})
print('schema',cols);print('observed',safe,len(data));print('sample ID shapes',[(s[:55],len(s)) for s in sorted({r['task_id'] for r in data})[:3]])
for k in safe:
 vals=collections.Counter(r[k] for r in data); print(k,len(vals),vals.most_common(10) if len(vals)<50 else '')
