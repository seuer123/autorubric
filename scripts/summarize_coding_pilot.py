"""Recompute blinded pilot statistics and read-only demo artifacts. No inference."""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.coding_metrics import aggregate, paired_difference, project_state, conservative_projection, ratio
from prepare_coding_jobs import load, save, sha

OUT = ROOT / 'experiments/coding_pilot'
DATA = ROOT / 'research/coding_pilot'
TITLES = {
    'sympy__sympy-24539': ('修复多项式转表达式时忽略指定符号的问题', '让 PolyElement.as_expr() 使用调用者传入的符号，而不是总使用 self.ring.symbols；保留原有数量检查与默认调用行为。'),
    'django__django-16569': ('修复表单集索引为 None 时的异常', '当 can_delete=True、can_delete_extra=False、index=None 时，避免把 None 与整数比较，保证 empty_form 可以正常构造。'),
    'django__django-13410': ('修复文件锁的布尔返回值', 'fcntl.flock 成功返回 None、失败抛出异常；修复 lock 和 unlock 对成功与失败的布尔反馈。'),
    'sympy__sympy-16886': ('修正数字 1 的摩斯码', '修复摩斯码映射中数字 1 的错误编码，正确编码为 .----。'),
    'django__django-14089': ('让 OrderedSet 支持反向遍历', '为有序集合增加反向迭代，使元素按插入顺序的逆序返回。'),
    'django__django-9296': ('让 Paginator 支持遍历分页对象', '让 Paginator 可以直接迭代，每次返回一个 Page 对象；原有分页接口保持可用。'),
}


def strings(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def evidence_audit(judgments, packet):
    """Only exact locator/quotation fidelity. This does not prove entailment."""
    lookup = {k: [v] for k, v in packet['sources'].items()}
    absence = set()
    for q in packet['queries']:
        lookup[q['id'] + ':patch'] = [q['final_patch']]
        absence.add(q['id'] + ':complete_record')
        for e in q['events']:
            lookup[e['id']] = strings({k: v for k, v in e.items() if k != 'id'})
    issues, counts = [], Counter(judgments=len(judgments))
    for row in judgments:
        evs = row.get('evidence', [])
        if not evs:
            counts['judgments_without_citation'] += 1
        for ev in evs:
            counts['citations'] += 1
            if not isinstance(ev, dict):
                issues.append({'judgment': row.get('criterion_id', row.get('requirement_id')), 'kind': 'invalid_structure', 'evidence': ev})
                counts['invalid_citations'] += 1
                continue
            ref, quote = ev.get('ref'), ev.get('quote', '')
            if ref in absence:
                counts['absence_assertions_not_quote_checked'] += 1
                continue
            error = 'unknown_ref' if ref not in lookup else 'empty_quote' if not quote else 'quote_mismatch' if not any(quote in text for text in lookup[ref]) else None
            if error:
                counts['invalid_citations'] += 1
                issues.append({'judgment': row.get('criterion_id', row.get('requirement_id')), 'kind': error, 'evidence': ev})
            else:
                counts['exact_citations'] += 1
    return {'counts': dict(counts), 'issues': issues,
            'locator_quote_error_rate': ratio(counts['invalid_citations'], counts['exact_citations'] + counts['invalid_citations']),
            'semantic_entailment_error_rate': None,
            'notice': '只检查引用位置及连续原文匹配；未人工验证语义支持，缺失证据与缺失评分另报。'}


def read_output(phase, task):
    p = OUT / 'jobs' / phase / task / 'blind/output.json'
    return load(p) if p.exists() else {}


def unique_index(rows, keys, label):
    index = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        if key in index:
            raise ValueError('Duplicate ' + label + ': ' + repr(key))
        index[key] = row
    return index


def published_functional_summary(plan, tasks):
    """Keep upstream functional outcome distinct from model silver process truth."""
    path = OUT / 'upstream_outcomes.json'
    if not path.exists():
        return None
    published = load(path)
    cells, totals = [], {m: Counter() for m in 'ABCDEF'}
    for task in tasks:
        score = read_output('scoring', task)
        secret = load(OUT / 'blinding' / (task + '.json'))['rubric_methods']
        visible = sorted((DATA / 'materials/query' / task).glob('*.visible.json'))
        model_by_qid = {'Q' + str(i): load(p)['model'] for i, p in enumerate(visible, 1)}
        for rid, method in secret.items():
            rubric = load(OUT / 'jobs/generation' / task / method / 'output.json')
            ids = {c['id'] for c in rubric['criteria'] if c['dimension'] == 'functional'}
            for qid, model in model_by_qid.items():
                total = totals[method]; total['planned'] += 1
                upstream = next(r for r in published['records'] if r['task_id'] == task and r['model'] == model)
                expected = upstream['usable_resolved']
                total['reference_available'] += expected is not None
                run = next((r for r in score.get('runs', []) if r['rubric_id'] == rid and r['query_id'] == qid), {})
                judgments = {j['criterion_id']: j['state'] for j in run.get('judgments', [])}
                states = [judgments.get(cid, 'missing') for cid in ids]
                predicted = (False if 'violated' in states else True if states and 'satisfied' in states and all(s in ('satisfied', 'na') for s in states) else None)
                if expected is not None:
                    total['published_pass'] += expected
                    total['published_fail'] += not expected
                    total['abstain'] += predicted is None
                    total['false_reject'] += expected and predicted is False
                    total['false_pass'] += not expected and predicted is True
                    total['missed_failure_including_abstention'] += not expected and predicted is not False
                    total['agreement'] += predicted == expected
                cells.append({'task_id': task, 'query_id': qid, 'method': method,
                              'published_resolved': expected, 'predicted_functional_success': predicted,
                              'patch_match': upstream['patch_bytes_match_trajectory']})
    methods = {}
    for m, c in totals.items():
        methods[m] = {'counts': dict(c), 'false_reject_rate': ratio(c['false_reject'], c['published_pass']),
                      'false_pass_rate': ratio(c['false_pass'], c['published_fail']),
                      'missed_failure_rate': ratio(c['missed_failure_including_abstention'], c['published_fail']),
                      'abstain_rate': ratio(c['abstain'], c['reference_available']),
                      'agreement': ratio(c['agreement'], c['reference_available'])}
    return {'reference_kind': published['reference_kind'], 'not_local_reexecution': True,
            'available': published['available'], 'planned': 24, 'methods': methods, 'cells': cells,
            'notice': '仅采用官方被测补丁与轨迹提交补丁逐字节一致的结果。补丁不一致的四条不代用结果。此补充统计独立于模型银标准。'}


def main():
    protocol = load(OUT / 'protocol_frozen.json')
    plan = load(DATA / 'selection_plan_final.json')
    identity = load(DATA / 'selected_identity_manifest_final.json')
    tasks = [t['instance_id'] for t in plan['tasks'] if t['split'] == 'test']
    all_cells, audit, publications, task_stats = [], {}, [], {}
    completion = Counter(expected_reference_jobs=len(tasks), expected_scoring_jobs=len(tasks), expected_mapping_jobs=len(tasks))
    method_extra = {m: Counter() for m in 'ABCDEF'}
    for task in tasks:
        frozen = load(OUT / 'freezes' / (task + '.json'))
        for m, metadata in frozen['methods'].items():
            if sha(OUT / 'jobs/generation' / task / m / 'output.json') != metadata['output_sha256']:
                raise ValueError('Frozen rubric changed: ' + task + '/' + m)
        secret = load(OUT / 'blinding' / (task + '.json'))['rubric_methods']
        score = read_output('scoring', task)
        ref = read_output('reference', task)
        mapped = read_output('mapping', task)
        for phase, output in [('scoring', score), ('reference', ref), ('mapping', mapped)]:
            completion['saved_' + phase + '_outputs'] += bool(output)
        score_packet = load(OUT / 'jobs/scoring' / task / 'blind/packet.json')
        ref_packet = load(OUT / 'jobs/reference' / task / 'blind/packet.json')
        reqs = ref_packet['requirements']
        runs = unique_index(score.get('runs', []), ('rubric_id', 'query_id'), 'run')
        refs = unique_index(ref.get('queries', []), ('query_id',), 'reference query')
        maps = unique_index(mapped.get('mappings', []), ('rubric_id',), 'rubric map')
        rubrics = {m: load(OUT / 'jobs/generation' / task / m / 'output.json') for m in 'ABCDEF'}
        expected_rubrics = {r['rubric_id']: {c['id'] for c in r['criteria']} for r in score_packet['rubrics']}
        completion['completed_scoring_jobs'] += (not score.get('failures') and len(runs) == 24 and
            all({j['criterion_id'] for j in runs.get((rid, qid), {}).get('judgments', [])} == ids
                for rid, ids in expected_rubrics.items() for qid in ['Q1', 'Q2', 'Q3', 'Q4']))
        completion['completed_reference_jobs'] += (not ref.get('failures') and len(refs) == 4 and
            all({j['requirement_id'] for j in refs.get((qid,), {}).get('judgments', [])} == {r['id'] for r in reqs}
                for qid in ['Q1', 'Q2', 'Q3', 'Q4']))
        completion['completed_mapping_jobs'] += (len(maps) == 6 and
            all({r['requirement_id'] for r in maps.get((rid,), {}).get('requirements', [])} == {r['id'] for r in reqs}
                for rid in secret))
        for (rid, qid), run in runs.items():
            if rid not in secret or qid not in {'Q1', 'Q2', 'Q3', 'Q4'}:
                raise ValueError('Unexpected scoring run')
            js = unique_index(run['judgments'], ('criterion_id',), 'criterion judgment')
            if set(k[0] for k in js) - expected_rubrics[rid]:
                raise ValueError('Unknown criterion')
        task_audit = {'methods': {}, 'reference': evidence_audit([j for q in ref.get('queries', []) for j in q['judgments']], score_packet)}
        for rid, method in secret.items():
            maprow = maps.get((rid,), {})
            reqmaps = unique_index(maprow.get('requirements', []), ('requirement_id',), 'requirement map')
            criterion_usage = Counter(cid for row in reqmaps.values() for cid in set(row.get('criterion_ids', [])))
            extra = method_extra[method]
            extra['expected_mappings'] += len(reqs)
            extra['completed_mappings'] += len(reqmaps)
            extra['missing_requirements'] += sum(reqmaps.get((r['id'],), {}).get('coverage') == 'missing' for r in reqs)
            extra['partial_requirements'] += sum(reqmaps.get((r['id'],), {}).get('coverage') == 'partial' for r in reqs)
            extra['complete_requirements'] += sum(reqmaps.get((r['id'],), {}).get('coverage') == 'complete' for r in reqs)
            extra['expected_criteria'] += len(rubrics[method]['criteria'])
            extra['unsupported_criteria'] += len(maprow.get('unsupported_criteria', []))
            taskjudgments = []
            for qid in ('Q1', 'Q2', 'Q3', 'Q4'):
                judgments = {j['criterion_id']: j for j in runs.get((rid, qid), {}).get('judgments', [])}
                rjs = {j['requirement_id']: j for j in refs.get((qid,), {}).get('judgments', [])}
                taskjudgments.extend(judgments.values())
                extra['expected_judgments'] += len(expected_rubrics[rid])
                extra['completed_judgments'] += len(judgments)
                for requirement in reqs:
                    item = {'task_id': task, 'query_id': qid, 'method': method,
                            'requirement_id': requirement['id'], 'dimension': requirement['dimension'],
                            'reference': rjs.get(requirement['id'], {}).get('state'),
                            'predicted': project_state(reqmaps.get((requirement['id'],)), judgments),
                            'predicted_conservative': conservative_projection(reqmaps.get((requirement['id'],)), judgments, criterion_usage),
                            'reference_confidence': rjs.get(requirement['id'], {}).get('confidence')}
                    all_cells.append(item)
            ea = evidence_audit(taskjudgments, score_packet)
            task_audit['methods'][method] = ea
            for key, number in ea['counts'].items():
                extra['evidence_' + key] += number
        audit[task] = task_audit
        task_cells = [c for c in all_cells if c['task_id'] == task]
        task_stats[task] = {m: aggregate([c for c in task_cells if c['method'] == m]) for m in 'ABCDEF'}
        trajectories = {}
        for role, prefix in [('support', 'S'), ('query', 'Q')]:
            trajectories[role] = []
            for i, path in enumerate(sorted((DATA / 'materials' / role / task).glob('*.visible.json')), 1):
                visible = load(path); qid = prefix + str(i)
                events = [dict(e, id=qid + ':e%04d' % j, role=e['kind'], type=e['kind']) for j, e in enumerate(visible['events'])]
                meta = next(t for t in plan['trajectories'] if t['instance_id'] == task and t['model'] == visible['model'])
                recorded = next(r['recorded_model_id'] for r in identity if r['instance_id'] == task and r['source_run_label'] == visible['model'])
                trajectories[role].append({'id': qid, 'role': role, 'model': visible['model'], 'events': events,
                    'recorded_model_id': recorded,
                    'patch': visible['final_patch'], 'source_url': meta['native_source_url'],
                    'notice': '来源运行标签：' + visible['model'] + '；日志记录模型：' + recorded + '。完整保留源日志的可观测消息、操作与工具返回；原始记录内的省略仍然存在。内部推理不在投影中，不能据此判定未思考。',
                    'projection': visible['representation'], 'omission_accounting': visible['omission_accounting']})
        assessments = []
        for run in score.get('runs', []):
            method = secret[run['rubric_id']]
            texts = {c['id']: c['text'] for c in rubrics[method]['criteria']}
            assessments.append(dict(run, method_id=method,
                judgments=[dict(j, criterion_text=texts.get(j['criterion_id'], '')) for j in run['judgments']]))
        reference_texts = {r['id']: r['text'] for r in reqs}
        assessments.extend({'query_id': q['query_id'], 'method_id': '独立模型银标准',
                            'judgments': [dict(j, criterion_id=j['requirement_id'], criterion_text=reference_texts.get(j['requirement_id'], '')) for j in q['judgments']]} for q in ref.get('queries', []))
        title, description = TITLES[task]
        publication = {'id': task, 'title_zh': title, 'problem_zh': description,
            'problem': score_packet['sources']['TASK'], 'sources': score_packet['sources'],
            'source': {'name': 'SWE-bench Verified / 官方提交轨迹', 'url': 'https://github.com/SWE-bench/experiments',
                       'revision': score_packet['base_commit'], 'observed': '自然公开轨迹，Support 和 Query 使用不同来源模型。'},
            'supports': trajectories['support'], 'queries': trajectories['query'],
            'rubrics': [dict(value, method_id=m) for m, value in rubrics.items()],
            'assessments': assessments, 'reference_requirements': reqs,
            'coverage_mapping': mapped, 'freeze': frozen, 'statistics': task_stats[task]}
        save(OUT / 'demo_tasks' / (task + '.json'), publication)
        publications.append({'id': task, 'title_zh': title})
    methods = []
    for m in 'ABCDEF':
        stats = aggregate([c for c in all_cells if c['method'] == m]); extra = method_extra[m]
        stats.update({'omission_rate': ratio(extra['missing_requirements'], extra['completed_mappings']),
                      'partial_coverage_rate': ratio(extra['partial_requirements'], extra['completed_mappings']),
                      'unsupported_criterion_rate': ratio(extra['unsupported_criteria'], extra['expected_criteria']) if extra['completed_mappings'] == extra['expected_mappings'] else None,
                      'evidence_locator_error_rate': ratio(extra['evidence_invalid_citations'], extra['evidence_exact_citations'] + extra['evidence_invalid_citations']),
                      'semantic_evidence_error_rate': None,
                      'completed': extra['completed_judgments'], 'expected': extra['expected_judgments'],
                      'artifact_counts': dict(extra)})
        methods.append({'method_id': m, 'name': next(x['name'] for x in protocol['methods'] if x['id'] == m),
                        'metrics': stats, 'by_dimension': {d: aggregate([c for c in all_cells if c['method'] == m and c['dimension'] == d]) for d in ['functional', 'process', 'reporting']},
                        'summary': 'F 本轮只编译单一候选，未发生候选辨别；得分不构成筛选机制增量证明。' if m == 'F' else ''})
    comparisons = []
    for left, right in [('C', 'B'), ('C', 'A'), ('F', 'D'), ('F', 'E')]:
        for metric in ['violation_miss_rate', 'false_violation_rate', 'silver_agreement']:
            diff = paired_difference(all_cells, left, right, metric)
            comparisons.append(dict(diff, label=left + ' − ' + right, metric=metric,
                interpretation='按任务配对；区间只描述当前 6 个任务。筛选机制本轮未激活。' if left == 'F' else '衡量本样本的输入信息差异；不是独立大样本优势证明。'))
    limitations = ['6 个测试任务、2 个仓库，每组每任务只生成一次；不能代表整体 coding agent 任务。',
        '独立参考来自不同 Codex 模型，是银标准；没有人工真值，也未在本机重跑完整 SWE-bench 容器测试。',
        '四个开发任务完成材料准备；开发生成仅实际运行一项，不能说完成四任务调参。',
        '输入共享、轮数上限一致，实际工作量不完全相同：F 只编译单一候选；精确服务 tokens 与模型快照不可观测。',
        '引用检查只检验位置与原文匹配，不等于语义正确；模型参考和映射也可能错。',
        '全部 36 组候选均为单候选，没有经独立程序验证的语义约束；选择策略与约束消融不能验证机制贡献。',
        '完整轨迹额外提供工具查到的代码，C−B 不能单独归因于事件顺序。',
        '六个匿名 rubric 在同一任务的评分上下文中评测；隐藏组名，但不宣称操作系统隔离或六组评分独立。']
    limitations.append('原投影会把合并准则的违例传播到多个细要求；同时提供事后保守投影诊断，不更改原评分或把诊断当成预注册结果。')
    sensitive_cells = [dict(c, predicted=c['predicted_conservative']) for c in all_cells]
    sensitivity_pairs = [('C', 'B'), ('F', 'D'), ('F', 'E')]
    sensitivity = {'status': 'posthoc_diagnostic_not_preregistered',
        'reason': 'Independent audit found component-label cross-talk when one composite criterion covers several reference requirements.',
        'rule': 'A violated criterion shared by multiple reference requirements cannot localize the failed component. Unless a component-specific violated criterion exists, project unknown. No reference labels are used to implement the rule.',
        'raw_outputs_unchanged': True,
        'changed_cells': [c for c in all_cells if c['predicted'] != c['predicted_conservative']],
        'methods': {m: aggregate([c for c in sensitive_cells if c['method'] == m]) for m in 'ABCDEF'},
        'comparisons': [dict(paired_difference(sensitive_cells, a, b, 'silver_agreement'), label=a+' − '+b, metric='silver_agreement')
                        for a, b in sensitivity_pairs]}
    results = {'reference_kind': 'model_silver', 'completion': dict(completion), 'methods': methods,
               'posthoc_projection_sensitivity': sensitivity,
               'published_functional': published_functional_summary(plan, tasks),
               'comparisons': comparisons, 'task_statistics': task_stats, 'limitations': limitations,
               'conclusions': ['候选筛选本轮未真正触发，不能证明其有效或无效；具体产出的分数不能归因于筛选机制。',
                               '完整轨迹尚未显示稳定增量；比较含准则粒度和映射规则的影响，见事后诊断。',
                               '官方匹配补丁中只有 1 条功能失败；D/E/F 对它弃判，不能用零错误放行宣称识别了失败。',
                               '中文案例用于解释系统流程，与公开自然 coding 轨迹分开报告。']}
    results['audit_notice'] = {'norm_quote_checks': 826,
        'reference_locator_quote_mismatches': sum(len(v['reference']['issues']) for v in audit.values()),
        'scoring_absence_assertions_excluded_from_quote_denominator': sum(x['metrics']['artifact_counts'].get('evidence_absence_assertions_not_quote_checked', 0) for x in methods),
        'semantic_evidence_error_rate': None,
        'note': '位置和原文核验不证明语义正确。complete_record缺失断言未做逐字引文检查，已从该项分母排除。原始输出未修改。'}
    save(OUT / 'cells.json', all_cells)
    save(OUT / 'evidence_audit.json', audit)
    save(OUT / 'results.json', results)
    done = all(completion['completed_' + phase + '_jobs'] == len(tasks) for phase in ['reference', 'scoring', 'mapping'])
    save(OUT / 'demo_index.json', {'schema_version': 1, 'title': '公开 Coding Agent 轨迹先导验证',
        'status': '评测记录已汇总' if done else '评测进行中：缺失记录单独计数',
        'notice': '展示真实保存的 Codex 结果。A–F 得分参照独立模型银标准；F 没有发生候选辨别，不能解释为筛选创新获证。',
        'protocol': protocol, 'manifest': {'tasks': plan['tasks'], 'actual': plan['final_split'],
                                         'data_shortfall': protocol['data_shortfall']},
        'results': results, 'tasks': publications, 'limitations': limitations})
    print(json.dumps({'completion': dict(completion), 'cells': len(all_cells)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
