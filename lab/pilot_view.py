"""Read-only views of Codex research artifacts; never runs a model or experiment."""
import json
import re
from pathlib import Path


def read_json(path, default=None):
    path = Path(path)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def overview(root):
    root = Path(root)
    result = read_json(root / 'experiments/coding_pilot/demo_index.json')
    if result is not None:
        return result
    protocol = read_json(root / 'experiments/coding_pilot/protocol_v1.json', {})
    return {
        'schema_version': 1, 'title': '公开 Coding Agent 轨迹先导',
        'status': '数据审计与实验准备中；尚无结果', 'protocol': protocol,
        'manifest': {}, 'results': None, 'tasks': [],
        'limitations': ['不把计划中的样本数或预期提升显示为已完成结果。',
                        '本页只读取 Codex 已保存的记录，不运行模型 API。'],
    }


def task_view(root, task_id):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,180}', task_id):
        raise ValueError('任务编号格式无效。')
    index = overview(root)
    if task_id not in {t.get('id') for t in index.get('tasks', [])}:
        raise ValueError('此任务不在已发布的先导记录中。')
    result = read_json(Path(root) / 'experiments/coding_pilot/demo_tasks' / (task_id + '.json'))
    if result is None:
        raise ValueError('此任务详情尚未形成，不能补造记录。')
    return result


def web_overview(root):
    """Join the frozen WebArena results to the compact evidence used by the judge."""
    base = Path(root) / 'experiments/three_domain_20261202/web'
    selection = read_json(base / 'selection.json')
    comparison = read_json(base / 'comparison.json')
    if not selection or not comparison:
        raise FileNotFoundError('网页实验记录尚未就绪。')

    admission = read_json(base / 'admission.json')
    arm_keys = read_json(base / 'freeze.json')['arm_key']
    verdicts = {
        (r['task_id'], r['query_id'], r['rubric']): r
        for r in read_json(base / 'blind_verdicts.json')['rows']
    }
    tasks = []
    for task_id, paths in selection['tasks'].items():
        rubrics = read_json(base / f'{task_id}_rubrics.json')
        roles = []
        for role, source_path in paths.items():
            source = Path(source_path).parts[2].removeprefix('GenericAgent-')
            roles.append({'id': role, 'model': source,
                          'steps': admission[task_id]['rows'][role]['step_count']})
        queries = []
        for query_id in (role for role in paths if role.startswith('Q')):
            comparisons = [r for r in comparison['comparisons']
                           if r['task'] == task_id and r['query'] == query_id]
            first = comparisons[0]
            judgments = []
            for row in comparisons:
                verdict = verdicts[(task_id, query_id, row['rubric'])]
                judgments.append({'method': row['method'], 'state': verdict['state'],
                                  'side_effect': verdict['side_effect'],
                                  'reason': verdict['reason'], 'evidence': verdict['evidence']})
            queries.append({'id': query_id, 'reference_success': first['reference_success'],
                            'reference_side_effect': first['reference_side_effect'],
                            'reference_count': first['reference_annotator_count'],
                            'judgments': judgments,
                            'excerpt': (base / 'blind' / f'{task_id}_{query_id}.txt').read_text(encoding='utf-8')})
        tasks.append({'id': task_id, 'goal': rubrics['goal'].strip(), 'roles': roles,
                      'initial_title': admission[task_id]['rows']['S1']['title'],
                      'rubrics': {arm_keys[task_id][code]: text for code, text in rubrics['rubrics'].items()},
                      'queries': queries})
    return {'revision': selection['revision'], 'by_method': comparison['by_method'], 'tasks': tasks}
