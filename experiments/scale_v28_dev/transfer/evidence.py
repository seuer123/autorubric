"""Keep only small public evaluator bytes and authenticated, scope-specific native markers."""
from plan import *
from fetch import STAGE
import gzip,re
def main():
    roles=read(HERE/'study/selection.json')['roles'];rc=read(HERE/'source_receipts.json')['rows']
    core=json.loads((STAGE/'Q1_trajectory').read_bytes())['trajectory']
    p=HERE/'native_evidence';p.mkdir(exist_ok=True)
    stdout=(STAGE/'Q1_test_output.txt').read_bytes();(p/'external_stdout.txt.gz').write_bytes(gzip.compress(stdout,mtime=0))
    (p/'evaluated_patch.diff').write_bytes((STAGE/'Q1_patch.diff').read_bytes())
    lines=stdout.splitlines(keepends=True);offsets=[];n=0
    for line in lines:offsets.append(n);n+=len(line)
    refs=read(HERE/'independent_reference.json')
    spans=[]
    for row in refs['recorded_test_rows']:
        idx=row['line']-1;line=lines[idx];spans.append({**row,'byte_start':offsets[idx],'byte_length':len(line),'sha256':digest(line)})
    snapshots={}
    for i in [51,55,59,60,61]:
        s=core[i-1]
        snapshots[str(i)]={k:digest(s[k].encode()) for k in ('action','observation')}
    put('native_evidence/witnesses.json',{'stdout_native_sha256':digest(stdout),'external_patch_sha256':digest((p/'evaluated_patch.diff').read_bytes()),'native_stdout_status_spans':spans,'query_selected_raw_field_sha256':snapshots,
          'role_rows':{role:{**r,'archive':next(o['src'] for o in rc if o['slot']==role and o['kind']=='trajectory')} for role,r in roles.items()},
          'interpretation':'External stdout and evaluated patch are independent of the visible histories. Local agent status for a different test runner, test implementation or fixture is a separate observation.'})
if __name__=='__main__':main()
