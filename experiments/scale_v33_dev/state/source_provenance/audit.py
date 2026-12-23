"""Verify issuer statements from metadata snapshots. No ZIP opens, grading or trajectory access."""
from hashlib import sha256
from pathlib import Path
import json,re
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[2]
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v17-state-travel-public')
def read(p):return json.loads(p.read_bytes())
def h(b):return sha256(b).hexdigest()
def store(p,obj):
    b=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
    return h(b)
def main():
    ip=CACHE/'issue-index.json';cp=CACHE/'issues-comments.json'
    issues={x['number']:x for x in read(ip) if x['number'] in [48,51]};comments=read(cp)
    s=EXP/'scale_v17_dev/source_candidate/sources.json';extra=EXP/'scale_v17_dev/source_candidate/additional_sources.json';trusted=read(s)['archives']
    original=next(x for x in comments if x['id']==5315646405);assert original['issue_url'].endswith('/48')
    assert set(i['user']['login'] for i in issues.values())=={original['user']['login']}=={'SimonHegelich'}
    live_rows={}
    for n,att in [(48,30870948),(51,31454649)]:
        i=issues[n];body=i['body'];links=re.findall(r'https://github\.com/user-attachments/files/\d+/[^\s)<>]+',body)
        z=[link for link in links if link.lower().endswith('.zip')];assert z==[f'https://github.com/user-attachments/files/{att}/outputs.zip']==[trusted[str(n)]['url']]
        assert not any(re.search(r'https?://[^\s)]+\.zip',c['body'],re.I) for c in comments if c['issue_url'].endswith('/'+str(n)))
        live_rows[n]={'issue':i['html_url'],'created':i['created_at'],'issue_body_text_sha256':h(body.encode()),'submitter_account':i['user']['login'],'zip_id':att,'zip_url':z[0],'previously_authenticated_zip_sha256':trusted[str(n)]['sha256'],'zips_in_issue_body':len(z)}
    body51=' '.join(issues[51]['body'].split()).lower()
    assert 'original submission used the train-set labels as an oracle' in original['body'].lower()
    assert 'engineers examined those results' in body51 and 'prompt engineering' in body51 and 'never-test-informed variant' in body51 and 'gaia-nano-v3' in body51
    live_rows[48].update(author_disclosure_url=original['html_url'],disclosure_posted=original['created_at'],disclosure_text_sha256=h(original['body'].encode()),source_policy='Original source policy learned its rules with privileged training-set labels, per submitter disclosure. This disclosure alone does not establish that its agent saw individual test labels at inference.')
    live_rows[51].update(author_disclosure_url=issues[51]['html_url'],source_policy='Source author describes learning from training trajectories without ground-truth fields. Engineers inspected an earlier test iteration and used that feedback for general prompt/behavior design changes. No claim of per-episode test label injection is established.')
    a=read(extra);assert a['third_submission_verified'] is False
    out={'rows':list(live_rows.values()),'replacement':{'name':'gaia-nano-v3','status':'Submitter offers an alternate described as never test-informed in #48 discussion and #51 body. Neither issue body nor their cached comments identifies a separate ZIP for that variant. No such role-aligned archive has been verified.','alternate_trace_verified':False,'different_source_organization':False},'other_sources':{'bounded_lookup':a['scope'],'third_submission_verified':a['third_submission_verified'],'fourth_submission_verified':a['fourth_submission_verified'],'fork_defaults_checked':a['default_branch_forks_inspected'],'notes':'Earlier source inventory found an unlinked run claim (#33) and source code/metrics (#50), without retrievable per-trial executions suitable for this comparison. The scan is not proof of global absence.'},'study_boundary':'Two source policies of one organization and model family. New trial files can be execution-disjoint while historical source policy design remains training-label or prior-test-informed. The current rubric pipeline uses public Support/Query evidence; this provenance check did not access reference outcomes or any trace bodies. Avoid claims of two independently developed or uniformly test-naive source agents.','checked_metadata_files':{str(p):h(p.read_bytes()) for p in [ip,cp,s,extra]},'archive_members_opened':0}
    print(store(HERE/'provenance.json',out))
if __name__=='__main__':main()
