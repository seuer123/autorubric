"""Synthetic tests exercise the input allowlist, article boundaries and score tie-breaks."""
import unittest
from collections import Counter
from retrieve import encode,input_terms, rank,retrieve,sha,terms

def packet():
    return {'task_id':'toy','objective':'Annual travel benefit.',
            'support_pool':[{'trajectory_id':f'S{i}','events':[{'role':'user','text':'travel fee'},
                                                               {'role':'assistant','text':'private answer'},
                                                               {'role':'tool','tool':'KB_search_bm25','text':'a misleading result'}]}
                            for i in range(4)]}
def doc(text):
    ts=terms(text)
    return {'id':'x','title':'Information','content':text,'source_sha':sha(text.encode()),'tf':Counter(ts),'len':len(ts)}

class Retrieval(unittest.TestCase):
    def test_projection(self):
        j=packet();a=input_terms(j)
        j['support_pool'].reverse();j['selected_pair']=['ignored'];j['queries']=['ignored'];j['support_observed_kb_ids']=['ignored']
        for c in j['support_pool']:c['events'][1]['text']='unread';c['events'][2]['text']='unread result'
        self.assertEqual(input_terms(j),a)
        self.assertNotIn('misleading',a[1])
        self.assertNotIn('answer',a[1])

    def test_no_half_article_and_tie_break(self):
        j=packet();d={'b':doc('travel benefit'), 'a':doc('travel benefit'), 'c':doc('travel benefit '*250)}
        scored,_=rank(j,d)
        tied=[r[1] for r in scored if r[1] in ('a','b')];self.assertEqual(tied,['a','b'])
        pkt,audit=retrieve(j,d,[],sha(b'synthetic'));self.assertEqual(len(pkt['policy']),2)
        self.assertEqual(pkt['policy'][0]['source_character_span'],[0,len('travel benefit')])
        self.assertEqual(audit['articles_included'],2)
        self.assertTrue(any(r['status']=='whole_article_exceeds_budget' for r in audit['candidate_articles']))
        self.assertEqual(pkt['policy_sha256'],sha(encode(pkt['policy'])))

if __name__=='__main__':unittest.main()
