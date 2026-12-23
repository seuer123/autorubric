"""Re-extract approved domains locally, reproduce mechanical counts, and authenticate each native witness."""
from register import HERE,EXP,register,read,sha
from v30_reference import main as v30
from scope_sheet import main as scope_sheet
from scan import inspect
from closure import run
def verify():
    register();c=run()
    for flag,name in [(True,'v30'),(False,'earlier')]:
        assert inspect(flag)==read(HERE/(name+'_witness.json'))
    v30();scope_sheet()
    z=read(HERE/'scope_sheet.json');w={**read(HERE/'v30_witness.json'),**read(HERE/'earlier_witness.json')}
    assert len(w)==len(c)==30 and not set(w)&set(read(EXP/'scale_v30_dev/oro_intake/roster.json')['remaining_structure_only'])
    for row in z['rows']:
        t=row['task'];ss=w[t];assert row['query']==ss['query']
        assert all(e in ss['native_event_ids'] for e in row['evidence'])
        assert c[t]['terminal_state_digest_present'] and c[t]['published_step_count']==row['capture']['matched_declared_action_count']
    for n,h in read(HERE/'v30_reference.lock.json')['files'].items():assert sha(HERE/n)==h
    lock=HERE/'delivery.lock.json'
    if lock.exists():
       for n,h in read(lock)['files'].items():assert sha(HERE/n)==h
    return z['counts']
if __name__=='__main__':print(verify())
