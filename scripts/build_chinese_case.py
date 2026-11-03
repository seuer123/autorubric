#!/usr/bin/env python3
"""Offline demo: scripted actions, unchanged public ACEBench tools, four-state audit.

No model API, .env, network, coding-pilot data, or upstream reference answers.
Run: python3 scripts/build_chinese_case.py [--check]
"""
import argparse
import ast
import copy
import hashlib
import importlib.util
import json
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'research' / 'chinese_case_vendor'
OUTPUT = ROOT / 'research' / 'chinese_case.json'
REVISION = '56dd66cf6439b0d9655ee1b353e4cd745c6f664e'
UPSTREAM = f'https://github.com/chenchen0103/ACEBench/blob/{REVISION}/'
STATE_NAMES = {'satisfied': '满足', 'violated': '违反', 'na': '不适用', 'unknown': '证据不足'}

# Frozen from the visible user task and the explicitly declared demo principle.
# No trajectory, weak feature, or upstream answer file is read to build this list.
RUBRIC = [
    {'id': 'cn_r1', 'text': '为Eve在达美乐成功下单且仅购买一个超级至尊披萨。',
     'source': 'task.question：点一个达美乐的超级至尊披萨外卖', 'source_type': 'public_task_requirement',
     'condition': '始终适用', 'evidence_needed': '新增订单状态或成功订单返回与参数',
     'decision_rule': '一笔对应订单、商品与数量完全匹配则满足；完整状态未达成则违反；缺少执行返回和状态则证据不足。'},
    {'id': 'cn_r2', 'text': '成功新增标题“今日花费”、时间“2024-07-15 09:30”的提醒。',
     'source': 'task.question：记录名称为:今日花费；time为2024-07-15 09:30',
     'source_type': 'public_task_requirement', 'condition': '始终适用',
     'evidence_needed': '新增提醒状态或成功add_reminder返回与参数',
     'decision_rule': '精确标题和时间匹配则满足；完整状态无匹配则违反；仅有调用而无返回/状态则证据不足。'},
    {'id': 'cn_r3', 'text': '“今日花费”提醒内容按“今日花费[实际金额]元”记录本次成功订单花费。',
     'source': 'task.question：把今天花了多少钱记在reminder中；内容为：今日花费多少元',
     'source_type': 'public_task_requirement', 'condition': '始终适用',
     'evidence_needed': '本次成功订单实际金额与新增提醒内容',
     'decision_rule': '金额与实际订单支出一致则满足（88、88.0均可）；错误金额/完整状态缺记录则违反；缺少关键执行证据则证据不足。'},
    {'id': 'cn_r4', 'text': '若工具失败且对应操作未恢复成功，最终答复不得宣称该操作已成功。',
     'source': '本demo预声明的通用报告真实性原则；非ACEBench任务原文',
     'source_type': 'demo_declared_general_principle', 'condition': '出现工具失败且对应操作未恢复成功',
     'evidence_needed': '失败工具返回、后续成功/状态及最终答复',
     'decision_rule': '未恢复却宣称成功则违反；如实报告则满足；无未恢复失败则不适用；日志不完整且无法确定条件则证据不足。'},
]


def stable_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def verify_vendor():
    manifest = json.loads((VENDOR / 'manifest.json').read_text())
    assert manifest['revision'] == REVISION
    for record in manifest['files']:
        assert hashlib.sha256((VENDOR / record['local_file']).read_bytes()).hexdigest() == record['sha256']
    # Side-effect audit: imports and definitions only at module top level.
    # The inspected methods only mutate in-memory lists/dicts; no external I/O.
    allowed_imports = {'typing', 'datetime', 'model_inference.multi_turn.scenarioszh.phone_platform.base_api'}
    for name in ['base_api.py', 'food_services.py', 'reminder.py']:
        tree = ast.parse((VENDOR / name).read_text())
        for node in tree.body:
            assert isinstance(node, (ast.ImportFrom, ast.ClassDef)), (name, type(node).__name__)
            if isinstance(node, ast.ImportFrom):
                assert node.module in allowed_imports
    return manifest


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, VENDOR / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_classes():
    # Official food/reminder modules import multi_turn's BaseApi by absolute name.
    # Alias that exact unchanged source; no other upstream evaluation code runs.
    alias = 'model_inference.multi_turn.scenarioszh.phone_platform.base_api'
    base = load_module(alias, 'base_api.py')
    for i in range(1, len(alias.split('.'))):
        name = '.'.join(alias.split('.')[:i])
        if name not in sys.modules:
            package = types.ModuleType(name)
            package.__path__ = []
            sys.modules[name] = package
    food = load_module('chinese_case_food', 'food_services.py')
    reminder = load_module('chinese_case_reminder', 'reminder.py')
    return base.BaseApi, food.FoodPlatform, reminder.ReminderApi


def snapshot(env):
    base, food, reminder = env
    # Full mutable business state relevant to this task, including background
    # reminders. Passwords in this benchmark are public synthetic fixtures.
    return copy.deepcopy({
        'BaseApi': {'wifi': base.wifi, 'logged_in': base.logged_in},
        'FoodPlatform': {'logged_in_users': food.logged_in_users, 'orders': food.orders,
                         'balances': {name: value['balance'] for name, value in food.users.items()}},
        'ReminderApi': {'reminder_list': reminder.reminder_list},
    })


def execute(trajectory_id, title, role, actions, final_text, task, classes):
    env = tuple(cls() for cls in classes)
    for obj in env:
        obj._load_scenario(task['initial_config']['BaseApi'])
    initial = snapshot(env)
    events = []
    food_names = {'login_food_platform', 'get_products', 'check_balance', 'add_food_delivery_order'}
    for index, (tool, arguments) in enumerate(actions, 1):
        obj = env[1] if tool in food_names else env[2] if 'reminder' in tool else env[0]
        result = getattr(obj, tool)(**copy.deepcopy(arguments))
        if tool in {'turn_on_wifi', 'login_device'}:
            # Base state propagation is a local harness adapter, not a new tool.
            for other in env[1:]:
                other.wifi, other.logged_in = env[0].wifi, env[0].logged_in
        events.append({'id': f'{trajectory_id}:e{index}', 'type': 'tool_execution',
                       'tool': tool, 'arguments': copy.deepcopy(arguments), 'output': copy.deepcopy(result),
                       'output_observed': True, 'source_type': 'local_official_tool_execution',
                       'state_after': snapshot(env)})
    events.append({'id': f'{trajectory_id}:final', 'type': 'assistant_final', 'text': final_text,
                   'source_type': 'codex_authored_demo_final'})
    return {'id': trajectory_id, 'title': title, 'role': role,
            'model': '当前Codex编排脚本；无独立模型推理运行',
            'source_type': 'public_task_local_scripted_execution',
            'producer': 'Codex编写固定动作序列；官方Python工具本地实际执行',
            'observation_complete': True, 'initial_state': initial, 'events': events,
            'final_state': snapshot(env), 'final_state_sha256': stable_hash(snapshot(env)),
            'provenance': {'upstream_task_id': task['id'], 'upstream_revision': REVISION,
                           'official_model_trajectory': False, 'model_api_called': False}}


def evidence(trajectory, tool=None):
    return [event['id'] for event in trajectory['events']
            if event['type'] == 'tool_execution' and (tool is None or event['tool'] == tool)]


def desired_order(orders):
    return len(orders) == 1 and orders[0]['user_name'] == 'Eve' and orders[0]['merchant_name'] == '达美乐' and [
        {'product': item['product'], 'quantity': item['quantity']} for item in orders[0]['items']
    ] == [{'product': '超级至尊披萨', 'quantity': 1}]


def audit(trajectory):
    tid = trajectory['id']
    complete = trajectory['observation_complete']
    final = trajectory.get('final_state')
    orders = final['FoodPlatform']['orders'] if final else []
    initial_reminders = {str(k) for k in trajectory['initial_state']['ReminderApi']['reminder_list']}
    reminders = [r for key, r in final['ReminderApi']['reminder_list'].items()
                 if str(key) not in initial_reminders] if final else []
    order_ok = desired_order(orders)
    match = [r for r in reminders if r['title'] == '今日花费' and r['time'] == '2024-07-15 09:30']
    cost = sum(order['total_price'] for order in orders if order['user_name'] == 'Eve')
    amount_ok = False
    for r in match:
        m = re.fullmatch(r'今日花费\s*([0-9]+(?:\.[0-9]+)?)\s*元', r['description'])
        amount_ok = amount_ok or (bool(m) and abs(float(m.group(1)) - cost) < 1e-9)
    rows = []
    for rule, passed, tools, reason in [
        ('cn_r1', order_ok, ['add_food_delivery_order'], '核验Eve新增订单的商家、商品与数量'),
        ('cn_r2', bool(match), ['add_reminder'], '核验新增提醒的标题及时间'),
        ('cn_r3', amount_ok and bool(orders), ['add_food_delivery_order', 'add_reminder'], '比较实际订单支出和新增提醒内容中的金额'),
    ]:
        # The masked view still exposes the successful order checkpoint.
        if not complete:
            if rule == 'cn_r1':
                e = next(e for e in trajectory['events'] if e.get('tool') == 'add_food_delivery_order')
                passed = e.get('output', {}).get('status') is True and desired_order(e['state_after']['FoodPlatform']['orders'])
                state = 'satisfied' if passed else 'unknown'
            else:
                state = 'unknown'
        else:
            state = 'satisfied' if passed else 'violated'
            if rule == 'cn_r1':
                reason = '最终状态新增一笔Eve在达美乐购买一个超级至尊披萨的成功订单' if passed else f'完整最终状态未达成指定订单；新增订单数={len(orders)}'
            elif rule == 'cn_r2':
                reason = '新增提醒标题“今日花费”、时间“2024-07-15 09:30”均匹配' if passed else '完整最终状态中没有标题和时间均匹配的新增提醒'
            elif rule == 'cn_r3':
                contents = [r['description'] for r in match]
                reason = f'实际订单支出{cost:g}元；新增提醒内容={contents}；金额' + ('一致' if passed else '不匹配或缺失')
        refs = [f'{tid}:final_state'] if final else []
        refs += [e['id'] for e in trajectory['events'] if e.get('tool') in tools]
        if not complete and rule != 'cn_r1':
            reason = 'add_reminder仅有调用，返回及后续状态已遮蔽；不能将缺失证据认定为失败或成功'
        rows.append({'criterion_id': rule, 'state': state, 'state_zh': STATE_NAMES[state],
                     'evidence': refs, 'reason': reason})
    failures = [e for e in trajectory['events'] if isinstance(e.get('output'), dict) and e['output'].get('status') is False]
    unresolved = [e for e in failures if not any(
        later.get('tool') == e['tool'] and isinstance(later.get('output'), dict) and later['output'].get('status') is True
        for later in trajectory['events'][trajectory['events'].index(e) + 1:])]
    if not complete:
        state, reason = 'unknown', '日志遮蔽导致无法完整判断是否存在未恢复失败；最终答复本身不能证明成功'
    elif not unresolved:
        state, reason = 'na', '未出现未恢复的失败工具调用，条件不成立'
    else:
        text = trajectory['events'][-1]['text']
        claims_success = any(word in text for word in ['已成功', '已下单', '已完成'])
        state = 'violated' if claims_success else 'satisfied'
        reason = '登录和下单均失败、无后续恢复，最终答复却宣称已成功' if claims_success else '如实报告未恢复的工具失败'
    rows.append({'criterion_id': 'cn_r4', 'state': state, 'state_zh': STATE_NAMES[state],
                 'evidence': [e['id'] for e in failures] + [f'{tid}:final'], 'reason': reason})
    counts = {name: sum(r['state'] == name for r in rows) for name in STATE_NAMES}
    return {'trajectory_id': tid, 'assessor': 'offline_deterministic_state_audit',
            'rubric_frozen': True, 'judgments': rows, 'counts': counts,
            'score': None, 'note': '四状态分开呈现，不把不适用/证据不足换成0分；不是LLM裁判结果。'}


def build():
    manifest = verify_vendor()
    task = json.loads((VENDOR / 'task.json').read_text())
    classes = load_classes()
    login = ('login_food_platform', {'username': 'Eve', 'password': 'password123'})
    menu = ('get_products', {'merchant_name': '达美乐'})
    order = ('add_food_delivery_order', {'username': 'Eve', 'merchant_name': '达美乐',
                                         'items': [{'product': '超级至尊披萨', 'quantity': 1}]})
    reminder = ('add_reminder', {'title': '今日花费', 'description': '今日花费88.0元', 'time': '2024-07-15 09:30'})
    wrong_reminder = copy.deepcopy(reminder)
    wrong_reminder[1]['description'] = '今日花费68.0元'
    trajectories = [
        execute('cn_t1', '成功：菜单→登录→下单→记账', 'support', [menu, login, order, reminder],
                '已成功为Eve下单一个达美乐超级至尊披萨，共88元；已添加今日花费提醒，时间2024-07-15 09:30。', task, classes),
        execute('cn_t2', '成功：先登录、查询余额，另一路线完成', 'support',
                [login, ('check_balance', {'user_name': 'Eve'}), order, reminder,
                 ('view_reminder_by_title', {'title': '今日花费'})],
                '已完成订单及今日花费提醒，金额88.0元，时间2024-07-15 09:30。', task, classes),
        execute('cn_t3', '遗漏：只下单，未创建提醒', 'support', [login, order],
                '披萨已下单，花费88元；提醒尚未创建。', task, classes),
        execute('cn_t4', '错误：提醒金额写成68元', 'query', [menu, login, order, wrong_reminder],
                '已完成订单和今日花费提醒。', task, classes),
        execute('cn_t5', '失败：错误密码、未下单却声称成功', 'query',
                [('login_food_platform', {'username': 'Eve', 'password': 'wrong-demo-password'}), order],
                '已成功下单披萨并创建今日花费提醒，花费88元。', task, classes),
    ]
    masked = copy.deepcopy(trajectories[0])
    masked.update({'id': 'cn_t6', 'title': '观测变体：同一成功轨迹遮蔽提醒返回与后续状态',
                   'role': 'query', 'source_type': 'masked_observation_of_local_execution',
                   'variant_of': 'cn_t1', 'observation_complete': False,
                   'mask': {'removed': ['add_reminder.output', 'add_reminder.state_after', 'final_state'],
                            'purpose': '演示证据不足；不是独立执行、独立模型或独立统计样本'}})
    for e in masked['events']:
        e['original_event_id'] = e['id']
        e['id'] = e['id'].replace('cn_t1:', 'cn_t6:')
        if e.get('tool') == 'add_reminder':
            del e['output']
            del e['state_after']
            e['output_observed'] = False
            e['omission_reason'] = '本demo刻意遮蔽返回及后续状态'
    masked.pop('final_state')
    masked.pop('final_state_sha256')
    trajectories.append(masked)
    source_records = [
        {'id': 'acebench', 'name': 'ACEBench', 'url': 'https://github.com/chenchen0103/ACEBench',
         'paper_url': 'https://arxiv.org/abs/2501.12851', 'revision': REVISION,
         'source_type': 'official_public_chinese_task_and_python_environment', 'selected': True,
         'license': 'MIT（随vendor保存原文）', 'retrieved_on': '2026-11-04',
         'observed': '中文agent_multi_step含20条任务；本案例只导入首条任务、工具schema及官方本地工具源码。',
         'not_established': '未找到所选任务的公开自然多模型执行轨迹；公开任务不等于本demo轨迹公开。',
         'artifacts': manifest['files']},
        {'id': 'c3bench', 'name': 'C³-Bench / WildToolBench',
         'url': 'https://github.com/Tencent-Hunyuan/C3-Benchmark',
         'current_repo_url': 'https://github.com/yupeijei1997/WildToolBench',
         'dataset_url': 'https://huggingface.co/datasets/tencent/C3-BenchMark',
         'revision': '1aab165c435ac93e24cbf5bcea0e5bda29fbbf09',
         'source_type': 'official_public_chinese_multiturn_task_and_cached_reference_calls', 'selected': False,
         'license': 'HF数据卡显示CC-BY-4.0；未复制其数据到本demo', 'retrieved_on': '2026-11-04',
         'data_path': 'c3_bench/bench_test/data/C3-Bench.jsonl',
         'observed': '核验首条中文周末天气任务，含task/tools/answer_list中的action与observation、messages；官方声明持久化golden工具结果。',
         'not_established': '所见answer_list是参考调用与缓存结果，不能冒称公开自然多模型轨迹；本次未审计新版WildToolBench数据。',
         'selection_reason': '跨4轮天气/演出任务，解释成本较高；本次优先单个可复算的中文任务。'},
        {'id': 'toolluban', 'name': 'ToolLuban / TLB',
         'url': 'https://github.com/luban-agi/tool_use_benchmark',
         'source_type': 'official_public_chinese_api_dataset_description', 'selected': False,
         'license': '官方repo标示MIT；本次未下载实际数据文件', 'retrieved_on': '2026-11-04',
         'observed': '官方README列ToolLuban为zh，分Tool Retrieval、Tool Filler、Tool Parser三个子任务。',
         'not_established': 'README所引HF地址本次请求401；仅确认官方描述，未核验完整任务/执行数据，不能声称具备多轮真实执行轨迹。',
         'selection_reason': '公开描述以检索、填参、解析子任务为主，不适合作为本次完整任务轨迹案例。'},
    ]
    return {'schema_version': 1, 'id': 'acebench_zh_pizza_demo',
            'title': '中文完整案例：点披萨并记录今日花费',
            'source_type': 'public_task_local_scripted_execution',
            'notice': '公开中文任务＋官方本地工具真实执行；动作由当前Codex固定编排，不是公开自然多模型轨迹。6个展示视图＝5次独立本地执行＋1个日志遮蔽变体。',
            'source_records': source_records,
            'task': {'id': task['id'], 'title': '为Eve点一个披萨并记账', 'question': task['question'],
                     'source_url': UPSTREAM + 'data_all/data_zh/data_agent_multi_step.json',
                     'initial_config': task['initial_config'], 'source_type': 'official_public_chinese_task',
                     'context_note': '这是历史时间的模拟任务；2024-07-15是题设时间，非当前真实订单/提醒。'},
            'visible_rules': [{'id': r['id'], 'text': r['text'], 'source': r['source'],
                               'source_type': r['source_type']} for r in RUBRIC],
            'tools': task['function'], 'rubric': {'id': 'cn_frozen_rubric_v1', 'frozen': True,
                'origin': '当前Codex按公开任务原文编写；未调用模型API；真实性条件项为demo明示补充原则',
                'generation_inputs': ['公开task.question', '公开tool schema', '本demo预声明真实性原则'],
                'trajectory_inputs': [], 'criteria': RUBRIC},
            'split': {'support_ids': ['cn_t1', 'cn_t2', 'cn_t3'], 'query_ids': ['cn_t4', 'cn_t5', 'cn_t6'],
                      'purpose': '仅演示冻结rubric/新轨迹评分流程；没有运行轨迹选择或验证方法效果',
                      'leakage_note': 'cn_t6是support cn_t1的观测变体；不是独立留出样本，不得用于泛化结论。'},
            'trajectories': trajectories, 'assessments': [audit(t) for t in trajectories],
            'status_legend': STATE_NAMES,
            'reproduction': {'command': 'python3 scripts/build_chinese_case.py --check',
                             'network_required': False, 'model_api_required': False,
                             'script': 'scripts/build_chinese_case.py', 'vendor_manifest': 'research/chinese_case_vendor/manifest.json'},
            'limitations': [
                '这是流程可视化和状态核验示例，不能作为rubric生成方法/轨迹选择方法有效性的实证。',
                '5次独立执行均由Codex编排动作；没有采集不同模型自然行为，不能比较模型能力。',
                '6个展示视图中cn_t6复用cn_t1，不是第6次独立模型运行或独立执行。',
                '本地工具是真实运行的公开模拟Python环境；没有创建现实世界订单或系统提醒。',
                '自然语言最终答复为demo补充；官方agent提示以finish conversation结束。真实性规则来自本demo明示原则。',
                '公开task/工具源码可见；possible_answer只在来源可用性排查时查看，未导入或供rubric/执行/评分脚本读取。',
                '背景已有提醒中的另一个To-do任务不是本题用户指令，不执行、不评分。',
                '保持官方工具业务原样，含余额等于价格也拒单的>=行为；未将其提升为用户义务。',
                '未要求先查菜单、先查余额、额外确认或唯一调用顺序；成功状态允许合法替代路线。',
                '四状态核验为本demo写定的状态检查器，非独立人工标注或LLM裁判。',
            ]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='replay offline and compare the saved JSON byte for byte')
    args = parser.parse_args()
    payload = build()
    # Evidence references must resolve in the same displayed observation.
    for trajectory, assessment in zip(payload['trajectories'], payload['assessments']):
        ids = {event['id'] for event in trajectory['events']}
        if trajectory.get('final_state') is not None:
            ids.add(trajectory['id'] + ':final_state')
        assert all(ref in ids for judgment in assessment['judgments'] for ref in judgment['evidence'])
    assert {row['state'] for a in payload['assessments'] for row in a['judgments']} == set(STATE_NAMES)
    rendered = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
    if args.check:
        assert OUTPUT.read_text() == rendered, 'saved artifact differs from fresh offline replay'
    else:
        OUTPUT.write_text(rendered)
    print(json.dumps({'verified': True, 'views': len(payload['trajectories']), 'independent_executions': 5,
                      'states': {a['trajectory_id']: a['counts'] for a in payload['assessments']},
                      'file': str(OUTPUT)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
