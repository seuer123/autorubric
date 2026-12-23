"""Cross-check against enumeration. Requires only the small anonymized CSV release."""
from dp import run,certify
from enumerate_sets import read,save,describe,optima,choose
import itertools,statistics,collections,random,unittest
class TestDP(unittest.TestCase):
 def test_ternary(self):
  for seq in itertools.product('10?',repeat=6):
   v=[''.join(seq[:3]),''.join(seq[3:])];q=run(v,[7,1,3])
   for n in (1,2,3):
    data={ix:describe(v,ix) for ix in itertools.combinations(range(3),n)};groups={'D':[ix for ix in data if data[ix]==max(data.values())]}
    a=q['layers'][n];self.assertEqual((a['pairs'],a['states']),max(data.values()))
    self.assertEqual(a['length'],min(sum([7,1,3][i] for i in ix) for ix in groups['D']))
 def test_binary_bound(self):
  for seq in itertools.product('10',repeat=12):
   v=[''.join(seq[i:i+4]) for i in (0,4,8)];ix=certify(v)
   self.assertEqual(describe(v,ix),describe(v,range(4)))
   self.assertLessEqual(len(ix),len(set(v))+1)
 def test_tight(self):
  for p in range(1,8):
   v=['1'*i+'0'*(p-1-i)+'10' for i in range(p)]
   self.assertEqual(run(v,[1]*(p+1))['minimum'],p+1)
 def test_real_case(self):
  v='000001000|001011000|011111000|011111010'.split('|')
  self.assertEqual(run(v,[1]*9)['minimum'],5)
 def test_unknown(self):
  v=['01????','??01??','????01']
  self.assertEqual(run(v,[1]*6)['minimum'],6)
  self.assertRaises(ValueError,certify,v)
  self.assertEqual(run(['????','????'],[1]*4)['minimum'],2)
 def test_zero_cost(self):
  self.assertEqual(run(['1111','0000'],[4,0,1,0])['layers'][2]['indices'],(1,3))
 def test_invalid(self):
  for v,c,l in [(['012'],[1,2,3],3),(['111','00'],[1]*3,3),(['11'],[1],2),(['11'],[-1,1],1),(['111'],[1,1,1],4)]:
   self.assertRaises(ValueError,run,v,c,l)
 def test_large_pool(self):
  r=random.Random(20261220)
  for n in [18,36,72,144]:
   v=[''.join(r.choices('01?',weights=(4,4,2),k=n)) for _ in range(4)]
   q=run(v,[1]*n)
   self.assertIsNotNone(q['minimum'])
   self.assertEqual(describe(v,q['layers'][q['minimum']]['indices']),describe(v,range(n)))
def verify():
 summary=[];ad={z['key']:z for z in read('adaptive_selection.csv')};used=0
 for x in read('signals.csv'):
  k=x['key'];v=x['votes'].split('|');cost=list(map(int,x['lengths'].split('|')))
  q=run(v,cost,5);n=q['minimum'];a=ad[k];complete='?' not in x['votes'];p=len(set(v))
  assert n==int(a['n']) and q['needed']==(int(a['pairs']),int(a['states']))
  for r in range(2,6):
   data,groups=optima(k,v,r);best=q['layers'][r];ix=best['indices']
   assert (best['pairs'],best['states'])==max(data.values())==describe(v,ix)
   assert (best['length'],ix)==min((sum(cost[i] for i in subset),subset) for subset in groups['D'])
   used+=len(data)
  if complete:
   proof=certify(v)
   assert n<=len(proof)<=p+1 and describe(v,proof)==q['needed']
  summary.append(dict(key=k,domain=a['domain'],complete=int(complete),different=p,minimum=n,bound=p+1 if complete else '',tight=int(complete and n==p+1),original=int(a['D_length']),shortest=q['layers'][n]['length'],shortest5=q['layers'][5]['length'],states=q['masks'],updates=q['updates']))
 save('solver_checks.csv',summary)
 print('real crosscheck',len(summary),'matrices',used,'sets')
 print('fully observed/tight',sum(r['complete'] for r in summary),sum(r['tight'] for r in summary))
 print('at k=5 conditional',collections.Counter((r['complete'],r['different']) for r in summary if r['minimum']==5))
 print({k:sum(r[k] for r in summary) for k in ['original','shortest','shortest5','states','updates']})
if __name__=='__main__':
 import sys
 if '--test' in sys.argv:unittest.main(argv=[sys.argv[0],'-v'])
 else:verify()
