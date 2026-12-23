"""Metadata-only synthetic role/duplicate checks. No reserved content is opened."""
import hashlib
import json
import unittest
from check_admission import BASE, COMMON, EXTRA, ROLES, build_status

def fixture(domain):
    first=json.loads((BASE/(domain+'_candidate_ladder.json')).read_text())['rows'][0]['id']
    h=lambda s:hashlib.sha256(s.encode()).hexdigest()
    return {'domain':domain,'id':first,'structural_status':'pass','checks':{k:True for k in COMMON|EXTRA[domain]},
            'support_trace_hashes':[h('S'+str(i)) for i in range(ROLES[domain]['support'])],
            'query_trace_hashes':[h('Q'+str(i)) for i in range(ROLES[domain]['query'])],'audit_sha256':h('fixture')}

class AdmissionTests(unittest.TestCase):
    def test_registered_roles(self):
        for domain,sz in [('web',(3,1)),('tool',(4,2)),('coding',(4,2))]:
            r=fixture(domain)
            self.assertEqual((len(r['support_trace_hashes']),len(r['query_trace_hashes'])),sz)
            self.assertEqual(build_status([r])[domain]['10']['passed'],1)
    def test_duplicate_trace(self):
        r=fixture('web');r['query_trace_hashes'][0]=r['support_trace_hashes'][0]
        with self.assertRaises(ValueError):build_status([r])
    def test_underfilled_and_unexpected_count(self):
        r=fixture('coding');r['support_trace_hashes'].pop()
        with self.assertRaises(ValueError):build_status([r])
        r=fixture('web');r['query_trace_hashes'].append('a'*64)
        with self.assertRaises(ValueError):build_status([r])
if __name__=='__main__':unittest.main()
