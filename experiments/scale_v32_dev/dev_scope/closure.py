"""Check release-provided episode-end metadata without retrieving native verdicts, rewards or state values."""
from register import HERE,EXP,read,write,sha
from pathlib import Path
import duckdb
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v15-oro')
def run():
    m=EXP/'scale_v15_dev/oro/source_manifest.json';spec=read(m);rows=read(HERE/'registered_queries.json');p=CACHE/'data/episodes/sample.parquet'
    for f in spec['files']:
        if f['path'] in ('SCHEMA.md','data/episodes/sample.parquet'):assert sha(CACHE/f['path'])==f['sha256']
    db=duckdb.connect();out={}
    for r in rows:
        q=r['query'];rec=db.execute("""SELECT step_count, coalesce(length(trim(terminal_state_hash)),0)>0,
            coalesce(length(trim(source_artifact_sha256)),0)>0 FROM read_parquet(?) WHERE episode_result_id=? AND task_id=? AND eval_run_id=?""",[str(p),q['episode'],r['task'],q['run_id']]).fetchall()
        assert len(rec)==1
        count,terminal,source=rec[0]; out[r['task']]={'published_step_count':count,'terminal_state_digest_present':terminal,'source_artifact_digest_present':source}
    write('release_closure.json',{'archive_sha256':sha(p),'schema_sha256':sha(CACHE/'SCHEMA.md'),'scope':'Structural fields only. The public schema reports full ATIF export and unchanged order, validated against the source. A terminal digest binds an archived endpoint, not future real-world contact; its value is not read or exported. step_count can count environment operations, not a last native message ID.','tasks':out});return out
if __name__=='__main__':
 for t,v in run().items():print(t,v)
