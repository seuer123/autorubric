"""Synthetic analytic checks. Never reads any test predictions."""
import unittest,itertools,math
from fractions import Fraction
import numpy as np
from analysis import perf,exact,holm,compare,ci,boot
from audit_results import sum_paired
class TestInference(unittest.TestCase):
 def test_fair_coin(self):
  for n in range(21):
   for w in range(n+1):
    self.assertAlmostEqual(exact(w,n-w),float(sum_paired(w,n-w)),14)
  self.assertEqual(exact(1,0),1);self.assertEqual(exact(6,0),1/32)
 def test_balanced(self):
  x=[dict(target=y,s=s) for y,s in [(1,1),(1,1),(1,0),(0,1),(0,0)]]
  z=perf(x,'s')
  self.assertEqual((z['fp'],z['fn'],z['correct'],z['n']),(1,1,3,5))
  self.assertEqual(z['accuracy'],60.)
  self.assertAlmostEqual(z['balanced'],58.3333,4)
  self.assertEqual(perf(x[:2],'s')['miss'],'')
 def test_multiplicity(self):
  a=[dict(p=p) for p in [.04,.03,.001,.045]]
  holm(a)
  self.assertTrue(np.allclose([r['holm'] for r in a],[.09,.09,.004,.09]))
 def test_cluster(self):
  pairs=(('web','xx'),('web','xx'),('web','zz'),('code','ee'))
  j=boot(pairs,True)
  self.assertEqual(j.shape,(10000,4))
  self.assertTrue((j[:,0]==j[:,1]).all() and (j[:,0]+j[:,2]==2).all() and (j[:,3]==1).all())
  self.assertTrue((boot(pairs,False).sum(axis=1)==4).all())
 def test_orientation(self):
  samples=[dict(family=str(i//2),domain='web',target=1,a=1,b=0) for i in range(8)]
  x=compare(samples,'a','b');y=compare(samples,'b','a');z=compare(samples,'a','a')
  self.assertEqual((x['win'],x['loss'],x['delta'],x['lo'],x['hi']),(8,0,100.,100.,100.))
  self.assertEqual((y['win'],y['loss'],y['delta'],y['family_lo'],y['family_hi']),(0,8,-100.,-100.,-100.))
  self.assertEqual((z['tie'],z['delta'],z['p']),(8,0.,1.))
 def test_mean_coverage(self):
  items=[dict(family='all',domain='x') for _ in range(4)]
  lo,hi=ci([Fraction(1,4),Fraction(0),Fraction(-1,4),Fraction(0)],items,True)
  self.assertEqual([lo,hi],[0.,0.])
if __name__=='__main__':unittest.main()
