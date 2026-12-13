"""Write a local case viewer. All untrusted transcript text is rendered using textContent."""
from pathlib import Path
import json
from import_release import ROOT,PRIVATE,RUNS,csvrows,check
from blind_inputs import projected

def item(name):
    return json.loads((ROOT/name).read_bytes())


def main():
    def rows(name):
        return csvrows(ROOT/name)
    pairs=rows('real_pairs.csv')+rows('web_pairs.csv')
    for r in pairs:
        calls=[]
        for k in ('pass','fail'):
            d=item(RUNS/(r[k+'_job']+'.json'))
            check(d['job']['task_id']==r['task_id'] and d['job']['role']=='support',k)
            steps=d['steps']
            r[k+'_model']=d['job']['model']
            tools=[s for s in steps[1::2] if 'tool_name' in s]
            calls.append(tools)
            r[k+'_path']=[s['tool_name'] for s in tools]
            if r['task_id'].startswith('tau-'):
                r[k+'_visible']=projected(steps,False)
            else:
                r[k+'_visible']='\n'.join(f"{i}. {s['tool_name']} "+json.dumps(s['arguments'],ensure_ascii=False)
                                          for i,s in enumerate(tools,1))
        if r.get('same_tools')=='1':
            r['diff']=[]
            for i,(a,b) in enumerate(zip(*calls),1):
                fields=sorted(k for k in set(a['arguments']) | set(b['arguments'])
                              if a['arguments'].get(k)!=b['arguments'].get(k))
                if fields:
                    r['diff'].append([i,fields])
    data=dict(pairs=pairs,summary=rows('pilot_summary.csv'),pilot=rows('pilot_cases.csv'),
              rules={a:item('rules_'+a+'.json') for a in ['A','B']},
              votes={a:item('votes_'+a+'.json') for a in ['direct','A','B']})
    body=(ROOT/'viewer.html').read_text()
    safe=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    path=PRIVATE/'真实轨迹对照.html'
    path.write_text(body.replace('/*payload*/null',safe),encoding='utf8')
    print(path,path.stat().st_size)


if __name__=='__main__':
    main()
