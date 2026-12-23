from paper import *
def runpiece(n):exec(compile((Path(__file__).parent/(n+".py")).read_text(),n+".py","exec"),globals())
runpiece('results_data')
runpiece('load_follow')
x=ET.fromstring('<doc>'+Path('thesis.xml').read_text()+'</doc>')
def txt(e):return re.sub(r'\s+','',''.join(e.itertext()))
def table6(index):
 p=next(x[k+1] for k,e in enumerate(x) if txt(e).startswith('表6-'+str(index)) and x[k+1].tag=='table')
 return [[txt(cell) for cell in rr] for rr in p.findall('.//tr')][1:]
for a,dom in zip(table6(12),('tau','web','coding','all')):
 v=fx0[dom,'Dx','J']
 assert a[1:]==[v['n'],arate('J',dom),arate('Dx',dom),v['win'],v['loss'],sg(v['delta']),ci(v).replace(' ','')],(a,dom)
for r,m in zip(table6(13),('Jrep','Grep','FD','FX','FR','FT','FM')):
 data=fscores['all',m]
 def acc(d):
  z=fscores[d,m]
  return pct(int(z['correct']),int(z['n']))
 assert r[1:]==[acc('tau'),acc('web'),acc('coding'),data['correct'],acc('all'),data['fp'],data['fn']]
for r,m in zip(table6(14),('map','pairD','genD','genU','revD','internal','secondDirect','secondD')):
 data=US[m]
 assert r[1:]==[data['calls'],nice(data['input']),nice(data['output']),f2(int(data['input'])/321,1)]
print('first-wave and additional experiments in tables 6-12/13/14 match reports')

pred=keyed('follow_predictions');rule=keyed('follow_rules');actual=keyed('references')
FTcorrect=Counter((rule[k]['FT']==rule[k]['FM'],r['FT']==actual[k]['target']) for k,r in pred.items() if r['FT']!=r['FM'])
assert FTcorrect==Counter({(True,True):3,(True,False):1,(False,True):16,(False,False):3})
print('supplemental identical and differing texts verified')

for g,net in [('tau',2),('web',9),('coding',4)]:
 assert int(fscores[g,'FT']['correct'])-int(fscores[g,'FM']['correct'])==net
for k,n in [('fp',7),('fn',8)]:
 assert int(fscores['all','FM'][k])-int(fscores['all','FT'][k])==n
# The six source records are inside the evidence volumes on a fresh clone.
sys.path.insert(0, str(E.parent / 'handoff'))
from restore import read_response_records
examples = [('c5f84576','django__django-15127',1,'0'),('47940201','web-318',1,'1')]
def record_path(key, stage):
 return (V.relative_to(E.parent)/'private/post/responses'/stage/(pred[key]['batch']+'.json')).as_posix()
records = read_response_records(record_path(key, stage) for key, *_ in examples
                                for stage in ('fresh','masked','FT'))
for k,task,spot,ans in examples:
 assert actual[k]['task']==task and actual[k]['target']==ans
 def post(stage):
  return records[record_path(k,stage)]['data'][k]
 fr=post('fresh')['checks'];ma=post('masked')['checks']
 assert len(ma)==4 and len(fr)==4+int(ans=='0')
 assert (fr[:spot]+fr[spot+1:])==(ma if ans=='0' else ma[:spot]+ma[spot+1:])
 assert pred[k]['FT']=='0' and pred[k]['FM']=='1'
 if ans=='0':
  assert 'LEVEL_TAGS' in fr[spot] and 'LEVEL_TAGS' in post('FT')['evidence']
 else:
  assert 'third-place' in fr[spot] and 'third-place' in post('FT')['evidence']
print('supplemental examples and net change by domain verified')
