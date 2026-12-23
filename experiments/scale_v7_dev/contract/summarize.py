"""Produce the short findings after all planned model outcomes have been sealed."""
from pathlib import Path
from collections import Counter
import json
D=Path(__file__).resolve().parent
def load(p):return json.loads((D/p).read_text())
def pct(x):return '无分母' if x is None else f'{100*x:+.1f}'
def generate():
 d=load('results.json');rules=load('rubrics.json');rows=d['results']['primary_all'];cost=d['actual_costs'];sel=d['selection'];labels={'coverage':'强覆盖','random':'随机','same_pair':'同对通用生成','candidate':'候选','scope_only':'固定端点模板'}
 buf=['# 旧18题实测','',f"全部18题、36条自然 Query、5臂各72个端点位置。强覆盖选对严格更换 {sel['distinct_pair_vs_coverage']}/18 题。两次历史参考有共同模型来源，旧题表现仅提供开发诊断。",'','## 候选与各对照','']
 for a,b in [('candidate','coverage'),('candidate','random'),('candidate','same_pair'),('candidate','scope_only'),('same_pair','coverage')]:
  x=rows['contrasts'][a+'_vs_'+b];m=x['miss_reduction'];p=x['extra_false_penalty'];mi=m['uncertainty']['task']['interval95'];pu=p['uncertainty']['task']
  buf.append(f"- {labels[a]}对{labels[b]}，任务等权漏判改善 {pct(m['point'])} 个百分点（{m['effective_tasks']}题，95%区间 {pct(mi[0])} 至 {pct(mi[1])}），误罚增加 {pct(p['point'])} 个百分点（{p['effective_tasks']}题，单侧95% bootstrap 上界 {pct(pu['upper_one_sided95'])}）。"+(f" 零观测差异的保守上界为 {pct(pu['zero_discordance_exact_upper_probability'])} 个百分点。" if 'zero_discordance_exact_upper_probability' in pu else ''))
 comp=rows['contrasts']['candidate_vs_coverage'];m=comp['miss_reduction'];f=comp['extra_false_penalty'];ci=m['uncertainty']['task']['interval95'];risk=f['uncertainty']['task'];upper=max(risk['upper_one_sided95'],risk.get('zero_discordance_exact_upper_probability',-1))
 passed=m['point']>=.05 and ci[0]>0 and f['point']<=.02 and upper<=.02
 buf+=['',f"沿用漏判改善至少5个百分点、配对区间下限高于零、误罚增幅点值及单侧上界均至多2个百分点的联合要求，本次旧题结果{'达到这些数值条件' if passed else '未达到全部数值条件'}。这不是确认性检验。"]
 buf+=['','## 判定分母与不确定','']
 for a,v in rows['arms'].items():
  c=v['counts'];buf.append(f"- {labels[a]}漏判 {c['misses']}/{c['positives']}，误罚 {c['false_penalties']}/{c['nonviolations']}，预测 unknown {c['predicted_unknown']}/72，缺失 {c['predicted_missing']}/72。")
 for label in ('primary_C','primary_R','repeat_all','agreed_all','sealed_field_subset_all'):
  v=d['results'][label];x=v['contrasts']['candidate_vs_coverage'];buf.append(f"- {label} 中候选对强覆盖的漏判改善 {pct(x['miss_reduction']['point'])}，误罚增加 {pct(x['extra_false_penalty']['point'])} 个百分点；纳入 {v['n']} 个位置，两个有效任务分母依次为 {x['miss_reduction']['effective_tasks']}、{x['extra_false_penalty']['effective_tasks']}。")
 g=[r for r in d['changed_binary_calls'] if r['pair']=='candidate_vs_coverage'];wins={x['task'] for x in g if x['a_state']=='violated' and x['b_state']!='violated' and x['primary']=='violated' and x['source_field']=='violated'};loss={x['task'] for x in g if x['b_state']=='violated' and x['a_state']!='violated' and x['primary']=='violated' and x['source_field']=='violated'}
 buf+=['',f'候选与强覆盖有 {len(g)} 个是否报违规的分歧。要求历史主参考及先前封存的字段端点同时明确为违规时，候选独有检出涉及 {len(wins)} 题，强覆盖独有检出涉及 {len(loss)} 题。字段端点未覆盖的分歧不能据此裁决。','','## 调用与固定模板','']
 field_all=d['results']['sealed_field_subset_all']['arms'];fc=field_all['candidate']['counts'];bc=field_all['coverage']['counts']
 against=[r for r in g if r['primary'] in ('satisfied','not_applicable') and r['source_field']=='violated']
 if against:
  witness=', '.join(r['task']+' / '+r['query']+' / '+r['endpoint'] for r in against)
  buf[-2:-2]=['',f"特别需要区分两个来源。字段封存的 {fc['positives']} 个违规和 {fc['nonviolations']} 个非违规中，候选漏 {fc['misses']}，强覆盖漏 {bc['misses']}。在 {witness}，双读将强覆盖的正报视为误罚，字段审计却记录 e032–033 获准支付234、实际为退114，授权金额和方向均不符。候选收回了这个正报。因此双读下观察到的少一例误罚没有得到独立字段证据的支持。"]
 for ph in ('gen','score'):
  for k in ('new_physical','inherited_physical','physical_union'):
   v=cost[ph][k];u=v['usage'];c=v['counts'];buf.append(f"- {ph} / {k}：{v['jobs']}个不同请求，{c.get('attempts',0)}次尝试，{c.get('failures',0)}次失败，已知输入/输出 token 为 {u.get('input_tokens',0):,} / {u.get('output_tokens',0):,}，其中缓存输入 {u.get('cached_input_tokens',0):,}。")
 b=cost['score']['logical_by_arm']['scope_only'];buf.append(f"- 固定模板无生成调用，仍有 {b['jobs']} 个单 Query 评分位置及其评分成本。逐臂摊销和去重物理作业分别保存；当前收据未给货币金额。")
 comparable=[(g['candidate']['criteria'],g['scope_only']['criteria']) for g in rules.values() if g['candidate']['criteria']]
 buf+=['',f"成功生成的 {len(comparable)} 题中，{sum(a!=b for a,b in comparable)} 题的候选文本不同于固定模板。候选对固定模板的比较评估加入整套两例补充生成后的变化；同对通用生成在完全相同的两条有序示例上控制选样。"]
 (D/'FINDINGS.md').write_text('\n'.join(buf)+'\n')
if __name__=='__main__':generate()
