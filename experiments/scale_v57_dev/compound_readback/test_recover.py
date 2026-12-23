import unittest
from recover import literal_command,witnessed,source_targets,pick

def text(s):
    n=len(s.encode())
    return {'source_bytes':n,'parts':[[0,n,s]]}

class CompoundRead(unittest.TestCase):
    def test_scoped_section(self):
        cmd="cd /work && sed -n '/### Example/,$p' results/doc.md"
        self.assertEqual(literal_command(cmd),('markdown_section','/work/results/doc.md','### Example'))
        self.assertTrue(witnessed(*literal_command(cmd),text('### Example\nsome content')))
        self.assertFalse(witnessed(*literal_command(cmd),text('all good')))
        for b in [cmd+'; echo spoof',cmd.replace('results/doc.md','../doc.md'),cmd.replace('/work','$HOME'),cmd.replace('sed','echo sed')]:
            self.assertIsNone(literal_command(b))
    def test_byte_dump(self):
        cmd='head -c 40 /work/calendar.ics | od -c | head -10'
        native='0000000   B   E   G   I   N   :   V   C   A   L   E   N   D   A   R   \\r\n'
        self.assertTrue(witnessed(*literal_command(cmd),text(native)))
        self.assertFalse(witnessed(*literal_command(cmd),text('0000000 R A N D O M\n')))
        self.assertFalse(witnessed(*literal_command(cmd),text('head: No such file\n'+native)))
        self.assertIsNone(literal_command(cmd+'; echo '+native.strip()))
        self.assertIsNone(literal_command(cmd.replace('od -c','cat /work/spoof')))
        self.assertIsNone(literal_command(cmd+'; echo; grep -c 1 /else || echo "no CR found"'))
    def test_gap_and_target_list(self):
        cmd="cd /work && cat results/a.md"
        self.assertFalse(witnessed(*literal_command(cmd),{'source_bytes':100,'parts':[[80,86,'# head']]}))
        self.assertFalse(witnessed(*literal_command(cmd),{'source_bytes':100,'parts':[[0,1,'#'],[80,86,'# head']]}))
        u='Save the results into `/tmp_workspace/results/` with the following files:\n - `out.ics`\n\n Input sample: `input.ics`'
        self.assertEqual(source_targets([{'role':'user','text':text(u)}]),{'/tmp_workspace/results/out.ics'})
    def test_same_coverage_required(self):
        def p(pair,union,diff,classes):return {'pair':pair,'union':union,'difference':diff,'classes':classes,'two_sided_distinct_evidence':False}
        a=p(['S1','S2'],['a','b'],3,[]); b=p(['S2','S3'],['b'],1,['target_read_content'])
        self.assertEqual(pick([a,b]),(a,a,a))
        c=p(['S2','S4'],['a','b'],2,['target_read_content'])
        self.assertEqual(pick([a,b,c]),(a,a,c))

if __name__=='__main__':unittest.main()
