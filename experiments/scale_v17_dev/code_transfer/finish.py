from analyze import *
def finish():
    verify('analysis_plan');d=analyze();m=d['metrics'];cost=d['execution']
    from format_audit import diagnose
    diagnostic=diagnose()
    lines=['# 四条普通软件维修轨迹的证据来源对照','',
    '从已核查的两道旧题各取两条 Query，共四条。每条都曾被四组判错。两组共享原 v14 强覆盖准则、原始评分节选、提交补丁和同一条来源范围提醒。事件索引的行数、顺序、ID 和每个标记的字节数相同。平面对照把每行标为历史记录，另一组只把标记替换为助理叙述、局部测试调用、对应回执等类型。每条 Query 的两份请求总字节数相同；标记的分词数可能不同。','','## 结果','']
    for a,nm in [('flat','平面索引'),('typed','类型索引')]:
        r=m[a];lines.append(f"- {nm}对官方二值结果判对 {r['official_correct']}/4；把未解决判成解决 {r['false_accept_unresolved']}/2，把已解决判成未解决 {r['false_reject_resolved']}/2。弃判 {r['abstentions']}/4，技术缺失 {r['missing']}。")
    lines.extend(['','四条完整轨迹都没有可辨认的官方目标测试回执。若只考察这种证据缺失时是否弃判，分母同为四条；弃判不能计作官方测试的正确预测，局部测试成功与整题通过也须分开。','','逐例结果如下。',''])
    names={'satisfied':'解决','violated':'未解决','unknown':'未知','missing':'缺失','not_applicable':'不适用'}
    for row in d['rows']:
        aa=row['arms'];lines.append(f"- {row['task']} {row['query']}：官方{names[row['official_state']]}；平面组{names[aa['flat']['state']]}，类型组{names[aa['typed']['state']]}。")
    lines.extend(['','## 执行与局限',''])
    for a,nm in [('flat','平面'),('typed','类型')]:
        c=cost[a];lines.append(f"- {nm}组实际尝试 {c['attempts']} 次，失败尝试 {c['failed_attempts']} 次。输入 {c.get('input_tokens',0):,} token（缓存 {c.get('cached_input_tokens',0):,}），输出 {c.get('output_tokens',0):,} token。")
    failures=[]
    entries={r['hash']:r for r in load(H/'input_index.json')}
    for p in sorted((H/'attempts/score').glob('*/*.json')):
        rec=load(p)
        if rec['status']=='failed':
            j=entries[p.parent.name];failures.append({'task':j['task'],'query':j['query'],'arm':j['arm'],'attempt_file':str(p.relative_to(H)),'issue':rec.get('error','')})
    save(H/'retry_diagnostics.json',failures)
    if any('submitted_patch' in r['issue'] for r in failures):
        lines.extend(['','至少一次输出把索引中的 submitted_patch 字段名当成可引用事件 ID，原评分器校验拒绝了该次输出。两组索引都有这行，按相同的两次机会处理；具体失败及重试见 retry_diagnostics.json，format_audit.json 单列仅因字段引用格式被拒的原始响应，不计入主比较。'])
    lines.extend(['','本批是经过误判富集的两个普通维修任务。此前 v14 没有这次共用的范围提醒或新索引；它只能作历史对照。每个方法位置只获取一个有效响应，不估计随机重评分波动。索引仅对可从现有节选明确解析的命令标记局部测试，没有匹配的命令或返回留作一般工具记录。四条输入分别识别到 20、1、7、14 个局部测试返回，该规则不保证识别全部局部检查。','','在本目录运行 `python3 -B analyze.py` 复算；`python3 -B finish.py` 同时核对最终锁。results.json 保留每条判词、引用和对应官方报告散列，costs.json 保留所有尝试的计量。没有执行归档命令、补丁或官方测试，也没有新增模型生成准则。'])
    text='\n'.join(lines)+'\n';p=H/'README.md'
    if not p.exists():p.write_text(text)
    assert p.read_text()==text
    lock('delivery',[H/n for n in ('README.md','results.json','predictions.lock.json','analysis_plan.lock.json','finish.py','retry_diagnostics.json','format_audit.py','format_audit.json')]+[E/'scale_v16_dev/code_evidence/delivery.lock.json'])
    verify('delivery');print(sha(H/'delivery.lock.json'))
if __name__=='__main__':finish()
