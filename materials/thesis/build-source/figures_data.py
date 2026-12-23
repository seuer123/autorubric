from paper import *
q=next(z for z in rows('signals.csv') if z['key']=='cdad82ea')
P={tag:dict(n=den,name=name,**{a:[H['all'+str(k)][a+field]/den*100 for k in range(2,6)] for a in 'DC'}) for tag,den,field,name in [('d',562,'_d','保留的候选分歧比例'),('h',321,'_hist','同时有成功与失败的题目比例')]}
P['ex']=dict(votes=q['votes'].split('|')+[q['outcomes']])
Path('chart-data.json').write_text(json.dumps(P,ensure_ascii=False,indent=2))
