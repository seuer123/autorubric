fx0=ix('follow_pairs',['group','a','b'])
fscores=ix('follow_scores',['group','method'])
fchanges=ix('follow_changes',['group','a','b'])
fcosts=keyed('follow_costs','stage')
def fstat(tag,dm='all'):
 z=fscores[dm,tag];return ratio(z['correct'],z['n'])+'（'+pct(z['correct'],z['n'])+'）'
def fxtext(a,b,g='all'):
 z=fx0[g,a,b]
 return '改对 '+z['win']+' 道、改错 '+z['loss']+' 道，准确率差为 '+pp(z['delta'])+'，95% 区间为 '+ci(z)+' 个百分点'
assert [int(fx0['all','Dx','J'][q]) for q in ('win','loss')]==[22,9]
assert [fscores['all',m]['correct'] for m in ('Jrep','Grep')]==['231','231']
assert all(f2(fx0[dm,'Dx','J']['delta'])==d for dm,d in [('all','4.05'),('clean_text','3.75'),('clean_web','4.44'),('no_answer_hint','4.10'),('no_qa_flags','3.27')])
assert [int(fchanges['all',m,b]['different']) for m,b in [('FT','FD'),('FM','FD'),('FT','FM')]]==[158,64,177]
