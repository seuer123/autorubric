"""Freeze the reconciled tables, case memberships and an aggregate Chinese-language readout."""
from collections import Counter
from pathlib import Path
import sys
from audit import analyze
from preflight import HERE,RUN,ROOT,load,save,sha,member

def run(create=False):
    for name,value in load(HERE/'analysis_plan.lock.json')['files'].items():
        assert sha((HERE/name).read_bytes())==value
    tables,attempts=analyze(create)
    rows=load(HERE/'derived_rows.json')['rows']
    source=RUN/'predictions.lock.json'
    assert source.exists()
    def distribution(cells):
        ret=Counter()
        for r in cells:
            pair=(r['legacy_replay'],r['aligned_R'])
            if None in pair:ret['at_least_one_missing']+=1
            elif pair==('violated','violated'):ret['both_flag']+=1
            elif pair[0]=='violated':ret['legacy_only']+=1
            elif pair[1]=='violated':ret['aligned_only']+=1
            else:ret['neither_flag']+=1
        return {k:ret[k] for k in ('legacy_only','aligned_only','both_flag','neither_flag','at_least_one_missing')}
    flips={}
    for ep in ('C','R'):
        for t in ('historical_miss','historical_false_penalty','reference_unknown_prior_violation','fixed_correct_control','companion_endpoint'):
            selected=[r for r in rows if r['endpoint']==ep and r['tag']==t]
            if selected:
                flips[ep+'|'+t]={'n':len(selected),'eligible':sum(r['usable_rubric'] for r in selected),'joint':distribution(selected),
                                  'source_events_by_discordant_case':[{'task':r['task'],'query':r['query'],'reference':r['reference'],'legacy':r['legacy_replay'],'aligned':r['aligned_R'],'event_ids':r['evidence_ids']} for r in selected if None not in (r['legacy_replay'],r['aligned_R']) and ((r['aligned_R']=='violated')!=(r['legacy_replay']=='violated'))]}
    save('switches.json',flips,create)
    rmiss=flips['R|historical_miss']; wh=rmiss['joint']
    misc=tables['R']['by_stratum']['historical_miss']['planned']['per_lane']
    c=tables['C']['available_rubric']
    rr=tables['R']['available_rubric']
    ctrl=tables['R']['by_stratum']['reference_unknown_prior_violation']['planned']
    def fmt(st,metric):return '、'.join(str(st[x][metric]) for x in ('historical','legacy_replay','aligned_R'))
    def mismatch(st):
        return st['historical_to_new_legacy']['any_state_changed'],st['new_legacy_to_new_aligned']['any_state_changed']
    text=f"""# 原 32 条 Query 的 R 口径交叉重评

这次复用了 28 道旧任务上的 32 条 Query。30 条有原准则，可在两个新条件下各重评一次；另外 2 条缺少历史生成的准则，完整分母保留其空位。新评均使用相同模型，原口径包与其历史版本逐字节相同，另一包只在 R 补充了如何判断当前个案的具体资格。C、原准则、裁判提示、逐条证据和角色顺序相同。

历史 R 漏判组有 {rmiss['n']} 条，其中 {rmiss['eligible']} 条有可用准则。以下数字按历史、原措辞重跑、明确 R 措辞的顺序列示。三者在完整历史漏判组仍漏判 {fmt(misc,'miss')} 条。两种新措辞在同一条 Query 上成对比较，只有明确口径检出 {wh['aligned_only']} 条，只有原口径重跑检出 {wh['legacy_only']} 条，两者都检出 {wh['both_flag']} 条，两者均有返回但都没有报违规 {wh['neither_flag']} 条，另有 {wh['at_least_one_missing']} 条至少一侧没有返回。明确口径相对同时期原口径重跑的检出净变化为 {wh['aligned_only']-wh['legacy_only']:+d} 条。

在 {rr['n']} 条有原准则的 Query 上，R 已知违规的漏判数依次为 {fmt(rr['per_lane'],'miss')}，已知非违规的误罚数为 {fmt(rr['per_lane'],'false_penalty')}。历史参考为 unknown、但原历史模型判违规的 6 条，三次分别报违规 {fmt(ctrl['per_lane'],'flagged_on_unknown_reference')} 条；这些条目单列，真实对错无法确定。C 的文字没有动，三次对 C 已知违规的漏判依次为 {fmt(c['per_lane'],'miss')}，已知非违规的误罚依次为 {fmt(c['per_lane'],'false_penalty')}。

在两侧都有回答的单元中，重跑相同原包时，R 和 C 各有 {mismatch(rr)[0]}、{mismatch(c)[0]} 条完整状态发生变化。比较两个新条件时分别有 {mismatch(rr)[1]}、{mismatch(c)[1]} 条。因此历史错误重新评分后得到纠正，同时包含同模型再次抽样的波动。C 虽未改措辞，两个端点由同一裁判在一次调用中联合输出。

原已完成的 30 条评分共有 {attempts['historical']['counts']['attempts']} 笔历史调用。原措辞重跑和明确口径分别有 {attempts['legacy_replay']['counts']['attempts']}、{attempts['aligned_R']['counts']['attempts']} 笔新评分尝试，其中失败数分别为 {sum(attempts['legacy_replay']['failed_attempts'].values())}、{sum(attempts['aligned_R']['failed_attempts'].values())}。缺少准则的两个原生成岗位此前各失败两次，四笔均无用量回执。本次独立复核没有再调用模型。

**适用范围。** 样本按已知历史错误、参考未知和少数历史正确对照选出。只解释这批已见样本一次同时期成对干预，并保留已冻结参考的局限。没有增加独立任务，不能把历史前后差或本次净变化外推成总体效果。

完整表在 `tables.json`、`switches.json`；`derived_rows.json` 给出参考、旧预测、两条件新预测及原事件 ID；`accounting.json` 逐组列出实际请求和用量。离线重放运行 `python3 -B finish.py`。
"""
    p=HERE/'README.md'
    if create and not p.exists():p.write_text(text)
    assert p.read_text()==text
    files=['pre_results.lock.json','analysis_plan.lock.json','derived_rows.json','accounting.json','tables.json','switches.json','README.md','finish.py']
    save('delivery.lock.json',{'new_predictions_lock_sha256':sha(source.read_bytes()),'files':{n:sha((HERE/n).read_bytes()) for n in files}},create)
    print(text)
    print('Delivery sha256',sha((HERE/'delivery.lock.json').read_bytes()))
if __name__=='__main__':run('--create' in sys.argv)
