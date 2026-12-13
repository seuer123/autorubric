"""Build offline HTML and Markdown from current joined records. Intermediate reports live under private/."""
from analyze import *
import time,sys
from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape as h
NAMES={'tau':'客服 · 新增 105 题','web':'网页 · 文本终答','coding':'代码 · Django','bridge':'客服 · 首批 16 题复测'}
ARM={'direct':'直接判断','A':'五模型准则','B':'单模型准则'}
def fmt(v):
    return f'{float(v):.1f}' if v!='' else '—'
def report():
    path,stats,errs=compute()
    final=path==ROOT
    stage='最终汇总' if final else '运行中，结果将随新增样本变化'
    now=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%m-%d %H:%M')
    body=[f'<header><small>AUTORUBRIC　/　V2　　 {now} 上海时间</small><h1>三类任务的同题评分对照</h1><p>{stage}　·　模型已完成 {sum(stats.values())} / 341 题</p></header>']
    intro='评委为本机 Qwen3-1.7B 四位量化模型。每题三组使用相同的留出执行。准则由同题五条无标签样例生成。表中判对指评委和独立结果判定一致。'
    body.append('<p>'+intro+'</p>')
    md=['# 三类任务的同题评分对照','',stage+'，'+now+' 上海时间。', '',intro,'']
    cases=table(path/'cases.csv')
    if final:
        if (ROOT/'support_tests.csv').exists():
            import selection_check
            selection_check.main()
        body.append('<h2>三组各判对多少题</h2><section><div class="scroll"><table><tr><th>题组</th><th>直接</th><th>单模型</th><th>五模型</th><th>多数类</th></tr>')
        for s in ('tau','web','coding'):
            group=[r for r in cases if r['split']==s]
            n=len(group)
            majority=max(Counter(r['target'] for r in group).values())
            cells=[sum(r[a]==r['target'] for r in group) for a in ['direct','B','A']]+[majority]
            body.append('<tr><td>'+NAMES[s]+'</td>'+''.join(f'<td>{v}/{n}</td>' for v in cells)+'</tr>')
        body.append('</table></div><p>多数类为事后恒定预测的参照。代码还可以仅按补丁非空判通过，该方法判对 '+
                    str(sum((r['reference']!='no_change')==(r['target']=='1') for r in cases if r['split']=='coding'))+
                    ' 题。请结合下方漏判率阅读准确率。</p></section>')
        if (ROOT/'sensitivity.csv').exists():
            body.append('<h2>同题五条支持中，有多少题正反例齐备</h2><section><div class="scroll"><table><tr><th>题组</th><th>单模型</th><th>随机选五条</th><th>五模型</th></tr>')
            for r in table(ROOT/'sensitivity.csv'):
                if r['subset'] not in ('all','nonempty_support'):continue
                label=NAMES[r['split']] if r['subset']=='all' else '代码 · 排除空支持补丁'
                body.append('<tr><td>'+label+'</td><td>'+r['single']+'/'+r['n']+'</td><td>'+fmt(r['random_pct'])+'%</td><td>'+r['multi']+'/'+r['n']+'</td></tr>')
            body.append('</table></div><p>这一项只衡量可用于对比的例子。随机列是从九条支持中均匀选五条的期望覆盖率。支持结果未提供给评委。</p></section>')
    for prefix,title in [('','主分析 · 直接二选一'),('counter_','探索性分析 · 对调选项')]:
        scores=table(path/(prefix+'scores.csv'))
        differences=table(path/(prefix+'differences.csv'))
        body.append('<h2>'+title+'</h2>')
        md+=['## '+title,'','| 题组 | 方法 | 判对 | 准确率 | 平衡准确率 | AUROC | 漏判 | 误罚 |','|---|---|---:|---:|---:|---:|---:|---:|']
        if prefix:body.append('<p>发现评委的肯定倾向后增加。将 A 和 B 分别代表成功、失败，再交换一次，对两个成功方向的分差取平均。措辞也有改变，仅作敏感性分析。</p>')
        for s,label in NAMES.items():
            rr=[x for x in scores if x['split']==s and x['subset']=='all']
            if not rr:continue
            n=int(rr[0]['n'])
            npos=int(rr[0]['tp'])+int(rr[0]['fn'])
            body.append(f'<section><h3>{label}</h3><p>已计分 {n} / {N[s]} 题，参考通过 {npos} 题，未通过 {n-npos} 题。始终预测多数类可得 {max(npos,n-npos)/n:.1%}。</p>')
            body.append('<div class="scroll"><table><tr><th>评委输入</th><th>判对</th><th>准确率</th><th>平衡准确率</th><th>AUROC</th><th>漏判</th><th>误罚</th></tr>')
            for r in rr:
                vals=[ARM[r['arm']],r['correct']+'/'+str(n)]+[fmt(r[x])+'%' if r[x] else '—' for x in ['acc','balanced','auc','miss_pct','penalty_pct']]
                body.append('<tr>'+''.join('<td>'+x+'</td>' for x in vals)+'</tr>')
                md+=['| '+' | '.join([label]+vals)+' |']
            body.append('</table></div>')
            for d in differences:
                if d['split']==s and d['subset']=='all' and d['b']=='direct':
                    correction=(' Holm 校正后 p = '+format(float(d['holm']),'.3g')+'。') if not prefix and d['holm'] and final else ''
                    line=ARM[d['a']]+'相对直接判断，多判对 '+d['wins']+' 题，少判对 '+d['losses']+' 题。净差 '+fmt(d['delta_pp'])+' 个百分点，配对 95% 区间 ['+fmt(d['lo'])+', '+fmt(d['hi'])+']。'+correction
                    body.append('<p class="diff">'+line+'</p>')
            body.append('</section>')
        md.append('')
    notes=['主分析用 Yes 与 No 的分差作判定。平衡准确率等权平均正反例识别率。AUROC 衡量排序能力。漏判指失败被判为通过，误罚指成功被判为失败。',
           '客服按状态及必答片段，网页仅限可核验的文本终答。代码用 Django 目标测试与回归抽样，未完成或参考不可判的题暂不进入准确率。代码已记录的不可判原因及数量为 '+str(dict(errs))+'。',
           '试跑 16 题是同一批数据用本轮评委重测，与新增 105 题分列。区间按任务配对抽样 5,000 次。小样本或没有分歧时，区间不代表方法等效。']
    if final:
        notes[1]='客服按状态及必答片段，网页只覆盖可核验的文本终答。代码按 Django 目标测试与回归抽样，排除 '+str(errs.get('masked_patch',0))+' 道补丁被遮罩和 '+str(errs.get('control_mismatch',0))+' 道未通过原版或官方修复对照的题。'
    body+=['<h2>如何阅读</h2>']+['<p>'+h(s)+'</p>' for s in notes]
    md+=['## 指标说明','']+notes
    body.append('<details><summary>逐题查看主分析判定</summary><div class="scroll"><table><tr><th>题号</th><th>参考</th><th>直接</th><th>五模型</th><th>单模型</th></tr>')
    for r in cases:
        body.append('<tr><td>'+h(r['task'])+'</td>'+''.join('<td class="'+('right' if r[k]==r['target'] else 'wrong')+'">'+('通过' if r[k]=='1' else '失败')+'</td>' for k in ['target','direct','A','B'])+'</tr>')
    body.append('</table></div></details>')
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>三域评分对照</title>
<style>*{box-sizing:border-box}body{background:#f1f5f5;color:#18363d;font:16px/1.65 -apple-system,"PingFang SC",sans-serif;font-variant-numeric:tabular-nums;margin:0 auto;width:min(1000px,94%);padding:22px 0 48px}header,section,details{background:white;border-radius:14px;margin:12px 0;border:1px solid #dbe4e5;padding:clamp(15px,2vw,25px)}header{color:white;background:#122f3d}small{color:#96ded0;font-weight:600;letter-spacing:.08em}h1{font-size:clamp(24px,4vw,34px)}h2{font-size:22px;margin:28px 0 8px}h1,h3,p{margin:7px 0}h3,summary,.right{color:#006657}.wrong{color:#b24922}summary{cursor:pointer}table{border-collapse:collapse;width:100%;white-space:nowrap}td,th{text-align:right;border-bottom:1px solid #e1e7e6;padding:9px 7px}td:first-child,th:first-child{text-align:left;padding-left:0}th,.diff{font-size:14px;color:#51676f}.scroll{overflow:auto;margin:14px 0}</style>"""
    output=P/'live.html'
    tmp=output.with_suffix('.tmp');tmp.write_text(html+''.join(body)+'</html>');tmp.replace(output)
    if final:
        (ROOT/'results.md').write_text('\n'.join(md)+'\n')
        (ROOT/'results.html').write_bytes(output.read_bytes())
    return final
if __name__=='__main__':
    while not report() and '--watch' in sys.argv:
        time.sleep(60)
