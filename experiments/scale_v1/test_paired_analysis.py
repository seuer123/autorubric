"""Synthetic cases only; this test module does not open experimental data."""
import unittest
from paired_analysis import ARMS, analyze, paired_delta, sample_sizes


def records(spec, domain='tool'):
    rows=[]
    for task,q,ep,ref,preds in spec:
        for a,state in zip(ARMS,preds):
            rows.append(dict(domain=domain,task=task,query=q,endpoint=ep,arm=a,state=state,reference=ref))
    return rows


class PairedAnalysisTests(unittest.TestCase):
    def test_task_weight_and_pooled_primary(self):
        s='satisfied';v='violated';u='unknown'
        data=records([('a','q1','C',v,[s,v,v,v]),('a','q2','C',v,[s,v,v,v]),
                      ('a','q1','R',v,[v,v,v,v]),('b','q1','R',v,[v,s,v,v]),
                      ('c','q1','R',s,[v,s,v,s]),('c','q2','R',None,[u]*4)])
        out=analyze(data,47)
        p=out['primary_tool_CR']
        self.assertAlmostEqual(p['arms']['random']['task_macro']['miss_rate'],1/3)
        self.assertEqual(p['arms']['random']['cell_weighted_descriptive']['miss_rate'],.5)
        self.assertEqual(p['positive_denominator_tasks'],2)
        self.assertEqual(p['zero_positive_denominator_tasks'],1)
        self.assertEqual(p['negative_denominator_tasks'],1)
        self.assertEqual(p['zero_negative_denominator_tasks'],2)
        self.assertEqual(p['development_selected_baseline'],'random')
        self.assertEqual(out['domains']['tool']['C']['arms']['random']['task_macro']['miss_rate'],1)
        self.assertAlmostEqual(p['comparisons']['contrast_scoped_vs_random']['miss_reduction']['point'],1/3)
        self.assertEqual(p['comparisons']['contrast_scoped_vs_random']['false_penalty_increase']['point'],-1)
        self.assertEqual(out,analyze(reversed(data),47))

    def test_conditions_and_missing(self):
        data=records([('a','q1','C','violated',['unknown','not_applicable',None,'satisfied']),
                      ('a','q2','R','unknown',['violated']*4),
                      ('a','q3','R',None,['satisfied']*4),
                      ('a','q4','C','not_applicable',['violated','not_applicable','unknown','satisfied'])])
        # Missing arm-row in a registered conditional cell.
        del data[-1]
        out=analyze(data,7)['primary_tool_CR']
        for a in ARMS:
            counts=out['arms'][a]['counts']
            self.assertEqual((counts['misses'],counts['positives'],counts['reference_unknown'],counts['reference_missing']),(1,1,1,1))
        self.assertEqual(out['arms']['contrast_scoped']['counts']['predicted_missing'],1)
        self.assertEqual(out['arms']['contrast_direct']['counts']['predicted_missing'],1)
        self.assertEqual(out['arms']['random']['counts']['false_penalties'],1)
        self.assertEqual(out['arms']['coverage']['counts']['predicted_na'],2)
        self.assertEqual(out['arms']['random']['task_macro']['abstention_rate'],.25)
        self.assertEqual(out['development_selected_baseline'],'coverage')
        self.assertIsNone(out['comparisons']['contrast_scoped_vs_coverage']['miss_reduction']['interval95'])

    def test_empty_and_domain_isolation(self):
        self.assertIsNone(analyze([],4)['primary_tool_CR'])
        data=records([('t','q','function','satisfied',['satisfied']*4)],domain='coding')
        result=analyze(data,10)
        self.assertIsNone(result['primary_tool_CR'])
        p=result['domains']['coding']['function']
        self.assertEqual(p['zero_positive_denominator_tasks'],1)
        self.assertIsNone(p['arms']['random']['task_macro']['miss_rate'])
        self.assertIsNone(p['comparisons']['contrast_direct_vs_coverage']['miss_reduction']['point'])
        self.assertEqual(p['development_selected_baseline'],'coverage')

    def test_coherent_reference_and_grid(self):
        data=records([('t','q','C','violated',['satisfied']*4)])
        with self.assertRaisesRegex(ValueError,'Repeated'):
            analyze(data+[data[1]],9)
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            analyze([data[0],dict(data[1],reference='unknown')],9)
        with self.assertRaisesRegex(ValueError,'Unexpected state'):
            analyze([dict(data[0],state='pass')],9)

    def test_intervals_and_power(self):
        zero=sample_sizes([0,0],10,[.05])
        self.assertEqual(zero['status'],'inestimable_all_differences_zero')
        self.assertEqual(zero['estimates'],[])
        self.assertEqual(sample_sizes([.1,.1],10,[.05])['status'],'inestimable_constant_differences')
        sens=sample_sizes([-.2,.2],10,[.05])
        self.assertAlmostEqual(sens['paired_sample_variance'],.08)
        self.assertEqual(sens['observed_eligible_fraction'],.2)
        self.assertEqual(sens['estimates'][0]['total_tasks_at_observed_eligibility'],5*sens['estimates'][0]['eligible_tasks_needed'])
        self.assertGreater(sens['estimates'][1]['eligible_tasks_needed'],sens['estimates'][0]['eligible_tasks_needed'])
        x={'a':{'metric':0},'b':{'metric':1}}
        self.assertEqual(paired_delta(x,x,'metric',1,'3',[.05])['interval95'],[0,0])
        y={'a':{'metric':1},'b':{'metric':0}}
        p=paired_delta(x,y,'metric',1,'3',[.05])
        self.assertEqual(p['interval95'],[-1,1])
        self.assertEqual(p['bootstrap_replicates'],5000)

if __name__=='__main__':
    unittest.main()
