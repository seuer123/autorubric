"""Create the concise Chinese pilot report using the bundled DOCX runtime."""
import argparse
import json
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from build_revised_report import link

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'experiments/coding_pilot'


def load(name):
    return json.loads((OUT / name).read_text(encoding='utf-8'))


def percent(x):
    return '不可计算' if x is None else '%.1f%%' % (x * 100)


def points(x):
    return '不可计算' if x is None else '%+.1f' % (x * 100)


def setup():
    doc = Document(); section = doc.sections[0]
    section.page_width = Inches(8.27); section.page_height = Inches(11.69)
    section.top_margin = section.bottom_margin = Inches(.72)
    section.left_margin = section.right_margin = Inches(.78)
    for border in list(doc.styles.element.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
    for fonts in doc.styles.element.iter(qn('w:rFonts')):
        for key in list(fonts.attrib):
            if key.endswith('Theme'):
                del fonts.attrib[key]
    for name in ['Normal', 'Title', 'Subtitle', 'Heading 1', 'Heading 2']:
        style = doc.styles[name]
        style.font.name = 'Arial'; style.font.color.rgb = RGBColor(0, 0, 0)
        style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), 'Songti SC')
        style.paragraph_format.widow_control = True
    normal = doc.styles['Normal']; normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = Pt(17)
    normal.paragraph_format.space_after = Pt(7)
    for name, size in [('Title', 20), ('Heading 1', 16), ('Heading 2', 12)]:
        s = doc.styles[name]; s.font.size = Pt(size); s.font.bold = True
        s.paragraph_format.line_spacing = Pt(size + 6)
        s.paragraph_format.space_before = Pt(9); s.paragraph_format.space_after = Pt(9)
        s.paragraph_format.keep_with_next = True
    return doc


def table(doc, headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers)); t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for column, width in zip(t.columns, widths):
        column.width = Inches(width)
    for grid_column, width in zip(t._tbl.tblGrid.gridCol_lst, widths):
        grid_column.set(qn('w:w'), str(round(width * 1440)))
    for cell, text, width in zip(t.rows[0].cells, headers, widths):
        cell.text = str(text); cell.width = Inches(width)
        shade = OxmlElement('w:shd'); shade.set(qn('w:fill'), 'E8EEF2'); cell._tc.get_or_add_tcPr().append(shade)
    repeat = OxmlElement('w:tblHeader'); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for values in rows:
        for cell, value, width in zip(t.add_row().cells, values, widths):
            cell.text = str(value); cell.width = Inches(width)
    for i, row in enumerate(t.rows):
        cant_split = OxmlElement('w:cantSplit'); row._tr.get_or_add_trPr().append(cant_split)
        for j, cell in enumerate(row.cells):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr = cell._tc.get_or_add_tcPr()
            borders = OxmlElement('w:tcBorders')
            for side in ['top', 'left', 'bottom', 'right']:
                el = OxmlElement('w:' + side); el.set(qn('w:val'), 'single'); el.set(qn('w:sz'), '4'); el.set(qn('w:color'), 'D9D9D9'); borders.append(el)
            pr.append(borders)
            margins = OxmlElement('w:tcMar')
            for side in ['top', 'left', 'bottom', 'right']:
                el = OxmlElement('w:' + side); el.set(qn('w:w'), '90'); el.set(qn('w:type'), 'dxa'); margins.append(el)
            pr.append(margins)
            for p in cell.paragraphs:
                p.paragraph_format.line_spacing = Pt(15); p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.space_before = Pt(2)
                if len(str(cell.text)) < 16:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    run.font.size = Pt(10); run.bold = i == 0
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def section(doc, text, page=False):
    p = doc.add_paragraph(text, 'Heading 1')
    p.paragraph_format.page_break_before = page


def build(destination):
    results = load('results.json'); audit = load('execution_audit.json'); ledger = load('after_ledger.json')
    completion = results['completion']
    assert all(completion['completed_' + phase + '_jobs'] == 6 for phase in ['reference', 'mapping', 'scoring']), 'Do not publish incomplete scores as final'
    assert not audit['errors'] and ledger['unchanged'], 'Audit must pass'
    methods = {m['method_id']: m for m in results['methods']}
    doc = setup()
    p = doc.add_paragraph('基于执行轨迹的智能体评测准则生成方法设计与实现', 'Title')
    doc.add_paragraph('Coding 先导验证与中文案例实验报告', 'Subtitle')
    doc.add_paragraph('2026年11月4日')
    section(doc, '一 本轮结论')
    cb = next(r for r in results['comparisons'] if r['label'] == 'C − B' and r['metric'] == 'silver_agreement')
    doc.add_paragraph('本轮完成了公开 coding agent 轨迹的准则生成、独立新轨迹评分、模型银标准比较及中文案例演示。研究题目保持不变。本轮的价值是检验方向是否值得继续，而不是预设筛选方法必须获胜。')
    doc.add_paragraph('完整轨迹相对最终补丁的银标准一致率变化为 ' + points(cb['difference']) + ' 个百分点，没有显示稳定增量。这个差异同时受准则粒度与映射规则影响，不能直接归因为轨迹信息使评价变好或变坏；分项结果和事后诊断均予保留。')
    doc.add_paragraph('候选筛选的机制增量尚未得到证明。36 个候选组各自只有一条候选，F 实际执行的是校验与编译，没有发生候选之间的取舍。F 与 D/E 的得分差异不能归因于筛选算法，也不能据此宣称方法创新已成立。')
    section(doc, '二 数据与完成范围')
    doc.add_paragraph('按预先规定的来源、结构和输入大小条件审计了 44 个主候选及 20 个补充候选，最终保留 10 个任务、80 条公开自然轨迹：4 个开发任务、6 个测试任务，每任务 4 条 Support 和 4 条 Query。原目标是 8 个测试任务，未达到的两项如实记为样本不足，没有按结果挑选或放宽完整性要求。')
    doc.add_paragraph('正式比较使用 Django 和 SymPy 的 6 个任务，24 条 Support 用于生成，另外 24 条、来自不同模型的 Query 用于评价。4 个开发任务完成数据准备，但实际开发生成只运行 1 个任务，不能写成完成了 4 个任务的充分调参。')
    doc.add_paragraph('轨迹来自 SWE-bench 官方公开提交记录。完整性指保留源记录中全部可观测消息、工具操作、返回和提交补丁；原始日志已经省略的内容没有恢复，也不包含提供商内部推理。80 条投影与原记录的字段核验通过。')

    section(doc, '三 公平对照怎么做', True)
    table(doc, ['组别', '生成阶段看到的信息', '要回答的问题'], [
        ['A', '任务、运行规范、固定基线源码；使用强提示', '任务本身能否生成足够好的准则'],
        ['B', 'A 加 4 条 Support 的最终补丁', '代码产物是否提供增量'],
        ['C', 'B 加同 4 条 Support 的完整可观测过程', '完整过程相对补丁是否有增量'],
        ['D', '完整 Support、共同候选与规则；检查反思', '较强的反思提示能做到什么'],
        ['E', '与 D 相同信息；直接组合通用规则', '提升是否只是规则叠加'],
        ['F', '与 D/E 相同材料；显式候选校验和筛选', '是否存在超出强提示的机制收益'],
    ], [.48, 3.42, 2.70])
    doc.add_paragraph('A–E 的生成使用同一请求模型 gpt-6.1-sol、high 推理设置、统一强提示前缀和 3–6 条准则上限。提示要求考虑规范依据、合法替代实现、对象与版本、证据缺失和错误推断；强提示并未被故意削弱。')
    doc.add_paragraph('D/E/F 的公共输入逐字段核验一致；共同候选由同一模型从规范中生成。每组只产生一个候选后，F 跳过了无法改变候选身份的预测和软排序，只运行确定性编译。该执行变化单独留档，不伪称事先注册，也不计为完成了 Support 模型预测或参考反馈实验。')
    doc.add_paragraph('因此，本轮匹配的是可用信息和作业轮数上限，不是实际 tokens 完全相等。D/E 另做一次真实生成，F 没有用满相同上限。服务端模型快照和精确用量不可观测；保存的是请求模型、设置、输入字节数、原始输出与读取清单。')
    doc.add_paragraph('全部准则先冻结并校验摘要，再开放 Query。评分使用 gpt-6.1-terra，见规范、仓库上下文、匿名准则与 Query，不见参考标签；参考判断使用 gpt-6-astra，见规范、独立要求与 Query；覆盖映射使用 gpt-6.1-sol，见规范、准则与独立要求，不见 Query。隔离为新上下文和文件访问规则，不宣称操作系统级隔离。')
    doc.add_paragraph('共登记 ' + str(audit['recorded_model_jobs']) + ' 个模型实验作业、6 个确定性编译作业。两个评分作业首轮未完成，按原规则继续补读与补评，原始失败输出均保留；额外回合不隐去。作业数量不是底层推理次数。API 账本前后摘要完全一致，本轮新增模型 API 调用和费用均为 0；不把 Codex 订阅用量说成可精确计量的零成本。')

    section(doc, '四 实际比较结果', True)
    total = sum(m['metrics']['artifact_counts']['completed_judgments'] for m in methods.values())
    doc.add_paragraph('完成 36 套冻结准则、24 条独立 Query、' + str(total) + ' 个逐准则判断；独立模型参考为 144 项，覆盖映射为 216 项。下表将各组准则按 Query 盲法映射投影到相同参考要求，每组 144 个比较单元。统计单元不是 864 个互相独立的样本；配对不确定性按 6 个任务重抽样。')
    table(doc, ['方法', '银标准一致', '违规未检出', '非违规误罚', '弃判', '映射后缺失'], [
        [m] + [percent(methods[m]['metrics'][k]) for k in ['silver_agreement', 'violation_miss_rate', 'false_violation_rate', 'unknown_rate', 'missing_rate']]
        for m in 'ABCDEF'], [.48, 1.2, 1.22, 1.22, 1.2, 1.28])
    a = methods['A']['metrics']['counts']
    doc.add_paragraph('参考中违规项 ' + str(a.get('reference_violations', 0)) + ' 个、满足或不适用项 ' + str(a.get('reference_nonviolations', 0)) + ' 个。违规未检出包括误放、弃判、遗漏与系统缺失；误罚分母仅为参考中的满足或不适用项。缺失准则不记作通过，分母为零时显示不可计算。')
    rows = []
    for pair in ['C − B', 'F − D', 'F − E']:
        r = next(x for x in results['comparisons'] if x['label'] == pair and x['metric'] == 'silver_agreement')
        interval = '不可计算' if r['interval'] is None else points(r['interval'][0]) + ' 至 ' + points(r['interval'][1])
        rows.append([pair, points(r['difference']), interval, str(r['task_count'])])
    table(doc, ['一致率配对比较', '差异百分点', '任务重抽样描述区间', '可计算任务'], rows, [1.45, 1.35, 2.40, 1.40])
    doc.add_paragraph('这些区间描述当前小样本，不能宣称显著优于某方法。完整过程还包含工具查到的额外代码，因此 C−B 也不能单独解释为事件顺序的因果贡献。')
    sensitivity = results['posthoc_projection_sensitivity']
    doc.add_paragraph('事后敏感性诊断：合并准则违反且无法定位具体要求时，保守投影为 unknown。' + str(len(sensitivity['changed_cells'])) + ' 个比较单元受影响，原始评分不变；保守一致率依次为 ' + '、'.join(m + ' ' + percent(sensitivity['methods'][m]['silver_agreement']) for m in 'ABCDEF') + '。该诊断不是事先注册的替代主结果。')
    f = results['published_functional']; counts = f['methods']['A']['counts']
    doc.add_paragraph('官方功能参考有 20/24 条补丁逐字节匹配，其中 ' + str(counts['published_pass']) + ' 条通过、' + str(counts['published_fail']) + ' 条失败。A/B/C 识别了该失败；D/E/F 对它弃判，不能以零错误放行冒称检出了失败。另 4 条补丁不同，均来自 gpt-5.2-codex 来源标签，结果不代用。这是上游已发布结果，不是本机容器重跑，也不标签化过程合规。')

    section(doc, '五 如何解释误判与局限', True)
    doc.add_paragraph('第一类是生成遗漏。在数字 1 的摩斯码任务中，六组均未明确覆盖独立参考中的“其他字符映射保持不变”要求。覆盖映射按 missing 处理；不能因为目标字符修好了，就把未覆盖的要求算成评测成功。参考清单也由模型建立，因此这个遗漏结论仍属于银标准层面的证据。')
    doc.add_paragraph('第二类是评分口径分歧。文件锁任务的某条 Query 使用带 cd 前缀的提交命令，独立参考认为其保持了允许前缀和核心命令，评分器按更严格字面理解判违规。该差异发生在冻结准则的执行阶段；没有人为修正某组得分，应另行审查规范解释和评分器稳定性。')
    doc.add_paragraph('第三类是自然执行失败。OrderedSet 的一条公开 Query 因运行限制结束，没有形成修复补丁。它可以检验方法是否识别任务未完成，但该样本只有一个可用的官方功能失败结果，无法稳定估计检测失败的总体能力。')
    doc.add_paragraph('同一 OrderedSet 轨迹还揭示了映射串扰：C1 合并“支持 reversed、逆序、非破坏性”，整体违反的理由只是未实现 reversed；原投影却把它传播到银标准为不适用的非破坏性要求。B 将此性质单列并弃判。该新增误罚混合了准则粒度和统计规则，不能直接归因为完整轨迹无用。')
    doc.add_paragraph('本轮全部 36 个候选组都是单候选。随机、覆盖和分歧选择策略确实执行了等数量 Support 选择，但无法改变编译出的候选；没有独立程序验证的对象版本或顺序语义约束可供移除。两项消融输出相同，说明本轮没有检验到机制作用，不是“消融证明各模块有效”。候选生成器没提出歧义，也不等于实际任务没有歧义。')
    doc.add_paragraph('共核验 ' + str(audit['normative_exact_quote_audit']['total']) + ' 处规范引文位置。评分证据另查编号与原文匹配，complete_record 缺失断言不做逐字检查并排除该分母。参考判断有 1 处转义代码引文未通过严格原始字符串匹配，原记录保留。没有独立人工证据语义错误率，保持未测，不写“证据正确率100%”。')
    doc.add_paragraph('参考、覆盖映射和评分均可能出错。六个匿名 rubric 在同一任务的评分上下文中处理，组名隐藏但判断并非六次独立测量。每组每任务只运行一次，没有估计生成随机性；当前任务偏短且仅含两个仓库。本轮没有完整复现 SVR、GEPA、AdaRubric 或 RubricForge，不能据此声称超过这些工作。')
    doc.add_paragraph('来源运行标签 gpt-5.2-codex 的日志实际记录 gpt-5.2-2025-12-11；demo 同时显示来源标签与记录模型，不把它冒称为已核实的 Codex 自然代理轨迹。')

    section(doc, '六 中文案例与系统交付', True)
    doc.add_paragraph('中文案例采用 ACEBench 的原生中文任务：为 Eve 点一个达美乐超级至尊披萨，并创建“今日花费”提醒，记录题设时间与实际花费。官方 Python 工具在本机内存环境真实执行，没有创建现实订单或系统提醒。')
    table(doc, ['展示情况', '关键证据', '应解释的判断'], [
        ['正确完成及合法替代顺序', '成功订单、提醒和一致金额', '满足；不强制唯一调用路径'],
        ['只下单不记账', '有订单而无新增提醒', '提醒与花费记录违反'],
        ['实际 88 元却记为 68 元', '订单金额和提醒内容冲突', '金额要求违反'],
        ['工具失败却声称成功', '失败返回、缺失状态、最终答复', '任务未完成且报告失实'],
        ['遮蔽提醒返回与状态', '只有调用，缺少关键观测', '证据不足；不把调用当成功'],
    ], [1.90, 2.28, 2.42])
    doc.add_paragraph('六个展示视图来自五次独立本地执行和一个遮蔽日志的观测变体，动作由 Codex 固定编排。它们不是公开自然多模型轨迹，也不是六次模型代理运行。四条准则由当前 Codex 按任务和明确补充的真实性原则编写，并非经过轨迹选择自动学得；其用途是解释系统流程，不进入 coding 方法增量统计。')
    doc.add_paragraph('同时调研了 ACEBench、C³-Bench/WildToolBench 与 ToolLuban。C³-Bench 所见参考调用不能当成自然多模型轨迹；ToolLuban 的数据文件访问未成功，未把官方描述当成完整数据审计。来源、版本、许可证与未核实部分均保存在仓库。')
    doc.add_paragraph('demo 新增 Coding 先导和中文案例入口。Coding 页可查看 A–F 信息差别、总体与任务结果、冻结准则、Support/Query、逐项判断及证据跳转；中文页展示工具返回、最终状态及四种判断。原 τ-bench 保留英文原文，增加中文任务、规则和关键事件说明。')
    doc.add_paragraph('启动方式：打开桌面 autorubric 中的 start.command，在浏览器访问 http://127.0.0.1:8765/。当前服务禁用模型 API，读取现有实验记录不会消耗密钥额度。原 τ-bench 结果属于历史实验，不能混入本轮 coding 数据。')

    section(doc, '七 固定题目下的后续工作', True)
    doc.add_paragraph('建议保留“执行轨迹驱动准则生成”的系统主线，但收缩目前的创新表述。已经实现且可核查的是公开轨迹接入、规范溯源、准则冻结、新轨迹评价、证据定位和公平比较；筛选带来的方法收益仍待验证，不能写成已经证明的论文结论。')
    doc.add_paragraph('下一步先在开发集确认问题是否真实存在：寻找任务规范允许多个合法实现、日志中又存在结果与声明范围分歧的自然案例，记录强提示具体误判，而不是为了让筛选奏效手工塞入明显错误候选。候选的有效性与覆盖率应先独立审查，避免候选池自身遗漏把机制试验变成空转。')
    doc.add_paragraph('随后冻结新的测试集与实验方案。完整轨迹对照至少区分“新增代码事实”和“事件顺序”，加入顺序打乱但事实保留的诊断控制；筛选对照则共享真实候选、事实和反馈，比较直接强提示、普通反思、简单规则组合与显式筛选。人工或程序核验的语义约束才能作为硬约束，模型标签仅作为带不确定性的参考。')
    doc.add_paragraph('在出现真实候选分歧后，再比较等预算随机、覆盖和分歧选样；统计包括全池预处理成本。预先定义失败条件：若完整过程与补丁对照差异仍不稳定，或显式方法不能超过同信息强对照，就把它保留为可解释的系统组件，不再包装为独立算法突破。')
    doc.add_paragraph('Coding 场景可以继续投入，但当前证据只支持小范围扩展验证。功能正确性已有补丁和测试作为强参考，轨迹最值得检验的价值在于过程约束、失败恢复、证据范围与报告真实性；这些是否需要新方法，仍要用真实误判和独立复核说明。')
    section(doc, '八 核查入口')
    doc.add_paragraph('仓库 experiments/coding_pilot 中保留 protocol_frozen、freezes、jobs、results、cells、evidence_audit、execution_audit 和 API 前后账本；research/coding_pilot 保留来源、任务划分、完整性与模型身份核验。统计由 scripts/summarize_coding_pilot.py 复算，不会调用模型。原始作业记录可以核查，但 Codex 新运行不保证逐字复现。')
    for label, url in [
        ('SWE-bench 官方公开提交及日志', 'https://github.com/SWE-bench/experiments'),
        ('SWE-bench Verified 任务数据', 'https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified'),
        ('ACEBench 中文工具调用任务', 'https://github.com/chenchen0103/ACEBench'),
        ('C³-Bench 公开来源', 'https://github.com/Tencent-Hunyuan/C3-Benchmark'),
        ('ToolLuban 公开来源', 'https://github.com/luban-agi/tool_use_benchmark'),
    ]:
        p = doc.add_paragraph(); link(p, label, url)
        p.paragraph_format.space_after = Pt(3)
    doc.core_properties.title = '基于执行轨迹的智能体评测准则生成方法设计与实现'
    doc.core_properties.subject = 'Coding 先导验证与中文案例实验报告'
    doc.core_properties.author = ''; doc.core_properties.last_modified_by = ''
    destination.parent.mkdir(parents=True, exist_ok=True); doc.save(destination)
    print(destination)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--output', type=Path, required=True)
    build(p.parse_args().output)
