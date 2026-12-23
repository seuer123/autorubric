"""Optional replay for a narrowly checked material clause in the same bound Query."""
import json
from intake import HERE,ROOT,assigned,parser,check,h,put
import facts
ROOT_SHA='a23f712c8eef57b7389db80f41a3be753d6345ee28c406d2577348db461b911b'
def run():
    old=json.loads(check(ROOT/'registration.lock.json',ROOT_SHA))
    enrolled=json.loads(check(ROOT/'registration.json',old['files']['registration.json']))
    index,rows=assigned();r=rows[2];q=r['roles']['Q1']
    assert enrolled['tasks'][5]['reader']=='reader_b' and enrolled['tasks'][5]['roles']['Q1']['git_blob']==q['git_blob']
    p=parser(); raw=p.fetch((index['source_repository_by_key']['spec'],index['source_revision_by_key']['spec'],q))
    prior=json.loads((HERE/'material.json').read_text())['rows'][2]
    assert prior['query_sha256']==h(raw)
    at=p.pos(raw,0)
    if raw[at]==123:at=p.members(raw,at)['messages'][0]
    events=[]
    for n,(i,_) in enumerate(p.array(raw,at)):
        if n not in (4,57,80,83):continue
        m=p.members(raw,i);ident=f'm{n:03}'
        if n==4:events.append((ident,'tool',p.transport(p.val(raw,m,'output'))[1]))
        else:events.append((ident,'assistant',p.public_text(raw,m['content'],('text','output_text'))))
    put(HERE/'mirror_report.json',dict(checks=facts.mirror_reporting(events),repeat_source_bytes=len(raw),source_git_blob=q['git_blob']))
if __name__=='__main__':run()
