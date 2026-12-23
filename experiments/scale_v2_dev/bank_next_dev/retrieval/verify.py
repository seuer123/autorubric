"""Offline reader for released policy context, without opening scores or evaluation inputs."""
from collections import Counter
from pathlib import Path
from retrieve import HERE, BANK, TEMPLATE, encode, read, sha

def main():
    lock=read(HERE/'retrieval.lock.json')
    assert sha((HERE/'retrieve.py').read_bytes())==lock['retriever_sha256']
    assert sha((HERE/'protocol.json').read_bytes())==lock['protocol_sha256']
    assert sha((BANK/'materials.lock.json').read_bytes())==lock['materials_lock_sha256']
    manifest=HERE/'corpus_manifest.json'
    assert sha(manifest.read_bytes())==lock['corpus_manifest_sha256']
    corpus=read(manifest);entries={r['path']:r for r in corpus['files']};assert len(entries)==698
    rows=[]
    for task,gates in lock['tasks'].items():
        source=BANK/'materials/generation'/(task+'.json')
        packet=HERE/'packets'/(task+'.json');audit=HERE/'audits'/(task+'.json')
        assert sha(source.read_bytes())==gates['generation_sha256']
        assert sha(packet.read_bytes())==gates['packet_sha256']
        assert sha(audit.read_bytes())==gates['audit_sha256']
        j=read(packet);a=read(audit);psha=sha(encode(j['policy']))
        assert psha==gates['policy_sha256']==j['policy_sha256']
        assert gates['arm_policy_sha256']==dict.fromkeys(TEMPLATE,psha)
        assert len(j['policy'])==5+a['articles_included'] and a['articles_included']<=5
        assert len(encode(j['policy']))==a['policy_payload_bytes']<=15500
        for hit in j['policy'][5:]:
            raw=entries[hit['source_file']]
            assert raw['sha256']==hit['source_sha256'] and raw['scope']=='routine_candidate'
            assert hit['source_character_span']==[0,len(hit['text'])]
            assert sha(hit['text'].encode())==hit['content_sha256']
        rows.append({'task':task,'articles':a['articles_included'],'policy_characters':a['policy_text_characters'],
                     'policy_whitespace_words':a['policy_whitespace_words'],'policy_utf8_json_bytes':a['policy_payload_bytes']})
    print('Pinned documents:',len(entries),'; eligible:',Counter(x['scope'] for x in entries.values())['routine_candidate'])
    print('Frozen packages and four-arm hash equality:',rows)
if __name__=='__main__':main()
