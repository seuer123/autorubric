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
