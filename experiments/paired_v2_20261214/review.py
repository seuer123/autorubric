"""Build an offline drill-down page with visible case evidence only. Keep private."""
import json
from prepare import ROOT, P, read, table

PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>AutoRubric 逐题复核</title>
<style>
*{box-sizing:border-box}body{background:#f4f6f7;color:#173641;font:16px/1.6 -apple-system,"PingFang SC",sans-serif;width:min(1100px,94%);margin:18px auto 60px}
h1{font-size:clamp(24px,4vw,34px);margin:0}p{margin:4px 0 14px}
div.filters,.grid{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:12px}select,button,input{min-width:0;background:white;font:inherit;padding:8px;border:1px solid #abbfc1;border-radius:8px;color:inherit}input{width:165px}select{max-width:100%}button{cursor:pointer}button:disabled{opacity:.4}
.card,details{min-width:0;background:white;border:1px solid #d7e2e5;border-radius:12px;padding:16px;margin-bottom:10px}
.card{flex:1 1 290px;margin-bottom:0}summary{cursor:pointer;color:#006657}
small{color:#51676f}h2{font-size:22px;margin:16px 0 8px;overflow-wrap:anywhere}
pre{font:14px/1.5 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;margin:10px 0}
.yes{color:#006657}.no{color:#a23c23}strong{display:block}#ref{background:#173641;color:white;padding:12px 16px;border-radius:10px}
</style><h1>逐题复核</h1>
<p>仅供本机复核。可查看同一留出执行的三个判断、准则原文和评分依据。所有参考结果只在判分后关联。</p>
<div class="filters"><select id="domain" aria-label="题集"><option value="">所有题集</option>
<option value="tau">客服新增</option><option value="web">网页</option><option value="coding">代码</option><option value="bridge">客服复测</option></select>
<select id="kind" aria-label="筛选"><option value="different">三组有分歧</option><option value="miss">一致漏判</option>
<option value="penalty">一致误罚</option><option value="all">全部已计分题</option></select>
<input type="search" id="q" placeholder="按题号查找" aria-label="按题号查找"></div>
<div class="filters"><button id="prev">上一题</button><select id="task" aria-label="题号"></select><button id="next">下一题</button><span id="count"></span></div>
<main id="view"></main>
<script>
const data=__DATA__, el=id=>document.getElementById(id)
function add(parent,tag,content,cls){
 const x=document.createElement(tag); x.textContent=content; if(cls)x.className=cls;parent.appendChild(x);return x
}
function details(parent,label,content,open=false){
 const d=add(parent,'details','');add(d,'summary',label);add(d,'pre',content);d.open=open
}
function show(){
 const area=el('view'),select=el('task');area.replaceChildren()
 el('prev').disabled=select.selectedIndex<=0;el('next').disabled=select.selectedIndex>=select.length-1
 el('count').textContent=(select.selectedIndex+1)+' / '+select.length
 if(!select.value){add(area,'p','没有符合条件的题目。');return}
 const r=data[select.value], val=x=>x==='1'?'通过':'失败'
 add(area,'h2',r.task)
 add(area,'p','参考结果为'+val(r.target)+'。'+r.reason).id='ref'
 const g=add(area,'div','','grid')
 for(const [key,title] of [['direct','直接判断'],['B','单模型五次'],['A','五模型各一次']]){
   const box=add(g,'div','','card'), good=r[key]===r.target
   add(box,'strong',title+' · '+val(r[key])+'（'+(good?'判对':r.target==='0'?'漏判':'误罚')+'）',good?'yes':'no')
   add(box,'small','Yes 与 No 的分差为 '+Number(r[key+'_margin']).toFixed(3))
   if(key!=='direct')add(box,'pre',r.rules[key])
   else add(box,'p','只读任务说明、适用制度与留出执行。')
 }
 details(area,'任务与留出执行',r.goal+'\\n\\n'+r.obs,true)
 if(r.policy)details(area,'适用制度',r.policy)
 for(const k of ['B','A'])details(area,(k==='A'?'五模型':'单模型')+'支持输入，展示进一步按词元截断前的文本',r.examples[k])
}
function filter(){
 const s=el('task');s.replaceChildren()
 for(const r of Object.values(data)){
  if(el('domain').value && r.split!==el('domain').value)continue
  if(!r.task.includes(el('q').value.trim().toLowerCase()))continue
  const same=r.A===r.B&&r.A===r.direct
  const mode=el('kind').value
  if(mode==='different'&&same)continue
  if((mode==='miss'||mode==='penalty')&&(!same||r.direct===r.target||r.target!==(mode==='miss'?'0':'1')))continue
  const option=add(s,'option',r.task);option.value=r.task
 }
 show()
}
el('task').onchange=show;el('prev').onclick=()=>{el('task').selectedIndex--;show()};el('next').onclick=()=>{el('task').selectedIndex++;show()}
el('q').oninput=()=>{el('kind').value='all';filter()};el('domain').onchange=filter;el('kind').onchange=filter;filter()
</script></html>"""

def build():
    code = {r['task']:r for r in table(ROOT/'django_final.csv')}
    data = {}
    for r in table(ROOT/'cases.csv'):
        t = r['token']
        folder = P/'inputs'/t
        q = read(folder/'query.json')
        rules = read(P/'results'/t/'rules.json')
        reason = {'criteria_met':'终态、必答片段和结束条件均满足。',
                  'state_differs':'采集终态和参考终态不同。',
                  'must_include':'按要求核验必备文本。',
                  'exact_match':'按文本精确匹配核验。'}.get(r['reference'],r['reference'])
        if r['split'] == 'coding':
            c = code[r['task']]
            reason = (f"原版复现 {c['base_fails']} 个失败，官方修复通过 {c['gold_hits']} 个目标测试。"
                      f"候选通过 {c['model_hits']}/{c['targets']}，{c['controls']} 个对照发现 {c['regressions']} 个回归。"
                      + ('补丁为空。' if c['nonempty']=='0' else ''))
        data[r['task']] = dict(r, **q, reason=reason, rules={k:v['text'] for k,v in rules.items()},
                               examples={a:read(folder/(a+'.json'))['examples'] for a in ['A','B']})
    encoded = json.dumps(data, ensure_ascii=False).replace('<',r'\u003c').replace('>',r'\u003e')
    (P/'review.html').write_text(PAGE.replace('__DATA__',encoded))

if __name__=='__main__':
    build()
