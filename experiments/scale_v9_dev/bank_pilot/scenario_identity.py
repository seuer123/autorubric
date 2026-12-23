"""Passively compare one protected hash per selected/old scenario; skip every remaining task."""
from pathlib import Path
import urllib.request
from freeze import HERE,SRC,Document,unpack,load,write,sha,scalar
def main():
    selection=load(HERE/'selection.lock.json');chosen={s['source_task'] for s in selection['selection']};prior=set(selection['historical_any_exclusion_in_93'])
    hold=chosen|prior;source={}
    for profile in load(SRC/'banking_audit.json')['metadata_profiles']:
        url=profile['index_source']
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url,timeout=35) as resp:raw=resp.read(1_500_000)
        d=Document(unpack(raw));top=d.fields();ids={}
        for g in d.array(top['tasks']):
            f=d.fields(g[0]);t=scalar(d,f,'id')
            if t not in hold:continue
            span=f['user_scenario'];ids[t]=sha(d.raw[span[0]:span[1]])
        assert set(ids)==hold
        source[profile['submission']]={'url':url,'bytes':len(raw),'sha256':sha(raw),'opaque_scenarios':ids}
    aa,bb=list(source.values());assert aa['opaque_scenarios']==bb['opaque_scenarios'];a=aa['opaque_scenarios']
    both=[(t,o) for t in sorted(chosen) for o in sorted(prior) if a[t]==a[o]];inside=[(x,y) for x in sorted(chosen) for y in sorted(chosen) if x<y and a[x]==a[y]]
    report={'format':'Compare byte-identical public user_scenario fields only, no deserialization. Numeric ID, SHA, metadata only; no latent scenario/answer shown. Does not rule out paraphrases, same benefit/policy family or nearly identical requests.','selected_vs_earlier':both,'within_selected':inside,'examined_ids':len(hold),'sources':source,'bytes':sum(r['bytes'] for r in source.values())}
    write('source_scenarios.json',report);assert not both and not inside;print('paired official scenario SHA',len(chosen),'vs',len(prior),'no duplicates')
if __name__=='__main__':main()
