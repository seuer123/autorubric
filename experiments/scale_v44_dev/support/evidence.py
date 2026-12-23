"""Bind every delivered event citation to one exact native event in the registered blob."""
from sources import compact,sha

def native_index(hist):
    natives={}
    for e in hist:
        eid=e['id'];assert isinstance(eid,int) and eid not in natives
        typ='action' if 'action' in e else 'observation';assert typ in e
        source={'id':eid,'native_type':typ,'native_kind':e[typ],'native_event_canonical_sha256':sha(compact(e))}
        if typ=='observation':
            source['native_cause_id']=e.get('cause') if isinstance(e.get('cause'),int) else None
            content=e.get('content');source['raw_native_content_sha256']=sha(content.encode()) if isinstance(content,str) else None
        natives[eid]=source
    return natives

def bind_citations(hist,citations,blob):
    """citations is an ordered list of (printed native alias, source integer id, projected event)."""
    natives=native_index(hist);out={};used=[]
    for token,eid,projected in citations:
        assert isinstance(token,str) and token not in out and eid in natives
        out[token]={**natives[eid],'projected_event_canonical_sha256':sha(compact(projected))};used.append(eid)
    assert used==sorted(used) and len(set(used))==len(used) and used
    return {'source_git_blob':blob,'native_event_count':len(natives),'visible_citations':out,'native_ids_not_present_in_model_view':sorted(set(natives)-set(used))}
