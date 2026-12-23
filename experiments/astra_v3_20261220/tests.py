import unittest,random,math,collections
from fractions import Fraction
from selectset import *
from gate import accept,count,quality_score
from quality import cov
from batchio import BINS,load,valid,packet,path,output
from inference import ROOT,PRIVATE,read,dump
from materials import rows
import stages
class TestChoice(unittest.TestCase):
 def test_exact(self):
  rnd=random.Random(44)
  for n in (1,2,3,4):
   for _ in range(8):
    m=[''.join(rnd.choice('?01') for _ in range(9)) for j in range(n)]
    for k in [1,2,3,5,9]:
     got=choose('X',m,k)
     def alternative(ids):
      pairs=sum(any(sorted([a[i],b[i]])==['0','1'] for i in ids) for a,b in combinations(m,2))
      states=sum(len({a[i] for i in ids}-{'?'}) for a in m)
      return pairs,states
     best=max(alternative(ids) for ids in combinations(range(9),k))
     self.assertEqual(best,alternative(got['D']['idx']))
     self.assertEqual(alternative(got['C']['idx'])[1],max(alternative(ids)[1] for ids in combinations(range(9),k)))
     self.assertEqual(choose('X',m,k),got)
 def test_no_candidate_conflict(self):
  for m in [['111111111'],['000000000','????0?00?'],['?????????','?????????']]:
   s=choose('T',m);self.assertEqual(s['D'],s['C']);self.assertEqual(s['D']['d'],0)
 def test_real_contrast(self):
  # A single trace divides the interpretations; an unknown witness never counts.
  m=['1?1111111','0?1111111'];s=choose('c',m)
  self.assertIn(0,s['D']['idx']);self.assertEqual(s['D']['d'],1)
 def test_counts_once(self):
  m=['110011100','001100011'];self.assertEqual(choose('a',m)['D']['d'],1)
 def test_bad_input(self):
  for v in [[],['1'],['10?AAAAAA']]:self.assertRaises(ValueError,signature,v)
  self.assertRaises(ValueError,choose,'t',['111111111'],10)
 def test_collapsed_states(self):
  # Both subsets cover both states for each definition. Only one can distinguish them.
  f=signature(['01101????','01011????'])
  self.assertEqual(f[0][0]|f[1][0],f[2][0]|f[3][0])
  self.assertNotEqual(f[0][1]|f[1][1],f[2][1]|f[3][1])
class TestGate(unittest.TestCase):
 def test_fewer(self):self.assertEqual(accept('01??','0011','0100'),(True,'improved'))
 def test_ties(self):self.assertEqual(accept('01??','0100','0111'),(False,'same_counts'))
 def test_tradeoff(self):self.assertEqual(accept('0001','1111','0000'),(False,'tradeoff'))
 def test_insufficient(self):self.assertEqual(accept('???1','0000','1111'),(False,'insufficient'))
 def test_gate_worse(self):self.assertEqual(accept('0101','0101','1111'),(False,'worse'))
 def test_weight(self):
  self.assertEqual(cov('0021:10'),Fraction(1,2))
  self.assertEqual(quality_score(count('0000','1111'),cov('111:00'),['a '*120]),0)
  self.assertEqual(quality_score(count('1111','1111'),cov('123:00'),['a '*120]),Fraction(3,10))
 def test_malformed(self):self.assertRaises(ValueError,count,'????','0?01')
class TestIsolation(unittest.TestCase):
 def test_manifest(self):
  k=rows(PRIVATE/'keys.csv');self.assertEqual(len(k),321)
  allids=[e['query'] for e in k]+[t for e in k for t in e['jobs'].split('|')]
  self.assertEqual(len(set(allids)),3210)
  self.assertEqual(set(load('history')),set(load('queries')))
  self.assertEqual(len(set(x for g in BINS.values() for x in g)),321)
 def test_projections(self):
  for b in BINS:
   for stage in ('direct','map','ref','genT'):
    txt,sc=packet(stage,b)
    self.assertEqual(set(sc['properties']),set(BINS[b]))
    self.assertNotIn('"feedback":',txt)
    self.assertNotIn('"target":',txt)
    self.assertEqual('"execution":' in txt,stage=='direct')
    self.assertEqual('"attempts":' in txt,stage=='map')
 def test_parsing(self):
  s={'type':'string','pattern':'^[01?]{9}$'}
  self.assertTrue(valid('10?10?000',s));self.assertFalse(valid('10?10?',s))
 def test_projection_by_stage(self):
  b='airline00'
  if not path('map',b).exists():self.skipTest('needs a real or fixture projection')
  for v in ['genD','genC','genM','genS','genR','genU']:
   txt,sc=packet(v,b)
   self.assertNotIn('"execution":',txt)
   self.assertNotIn('"feedback":',txt)
   self.assertNotIn('"guesses":',txt)
   self.assertEqual(len(sc['properties']),len(BINS[b]))
if __name__=='__main__':unittest.main()
