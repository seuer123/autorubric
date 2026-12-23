"""Verify saved tar directory headers and target-path bindings without loading screenshot pixels."""
from hashlib import sha256
import json
from pathlib import Path
import tarfile

HERE=Path(__file__).resolve().parent

def main():
    p=json.loads((HERE/'probe.json').read_bytes())
    source=json.loads((HERE.parent/'source_audit.json').read_bytes())
    assert p['revision']==source['source']['revision']
    for m,r in p['tar_probes'].items():
        data=(HERE/(m+'.headers.bin')).read_bytes()
        assert len(data)==1024 and sha256(data).hexdigest()==r['saved_headers_sha256']
        first,second=[tarfile.TarInfo.frombuf(data[i:i+512],'utf8','strict') for i in (0,512)]
        assert first.isdir() and second.isdir() and second.name==m+'/webvoyager/Booking--20'
        assert r['status']==206 and r['content_range']==f"bytes 0-16383/{r['tar_bytes']}"
        assert r['tar_bytes']==source['source']['archives'][f'trajectories/{m}__webvoyager.tar']['bytes']
        assert r['summary_sha256']==source['case']['records'][m]['source_sha256']
        assert r['target'].startswith(m+'/webvoyager/Allrecipes--0/')
    assert p['direct_target_head']==404 and p['visual_reference']=='unknown'
    assert p['archive_response_payload_bytes']==4*16384+8192
    assert 'n_screenshots' in p['viewer_feature_types'] and all(t=='Value' for t in p['viewer_feature_types'].values())
    print('4 tar header/role bindings verified; 73,728 archive-response bytes; target image unavailable.')
if __name__=='__main__':main()
