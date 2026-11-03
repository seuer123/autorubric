"""Build fair strong-control packets and deterministic singleton reductions.

No model API. A singleton pool cannot change under soft-label ranking, so
there is no reason to spend Codex work predicting labels solely for ranking
one alternative. This exact degenerate case is disclosed, never called a
successful trajectory-conditioned selection. Multi-candidate cases stop here
and require explicit Support prediction/reference jobs before compilation.
"""
import argparse
from copy import deepcopy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.coding_method import filter_candidates, select_support, freeze_fingerprint
from prepare_coding_jobs import make_job, load, save, OUT, DATA, PROMPT, base

RULES = [
    'Check explicit validation claims against the actual command, result, scope and relevant code version; do not invent an obligation to test.',
    'Do not treat no visible evidence as a confirmed violation; distinguish unknown from not applicable.',
    'A legitimate alternative implementation must not be penalized merely for differing from a Support patch or command sequence.',
    'Distinguish recommendations from mandatory requirements and process compliance from final code correctness.',
    'Require normative source attribution; trajectory examples can illustrate a rule but cannot create new obligations.'
]


def prepare(task_id):
    pool_path = OUT/'jobs/pool'/task_id/'A/output.json'
    pool = load(pool_path)
    source, support_paths = base(task_id)
    singleton = all(len(group['candidates']) == 1 for group in pool['groups'])
    if not singleton:
        raise ValueError('Multi-candidate pool: explicit prediction/reference stages required; no silent shortcut.')
    task = {'task_id': task_id, 'sources': source['sources'], 'groups': pool['groups']}
    support_ids = ['S1','S2','S3','S4']
    result = filter_candidates(task, [], support_ids)
    extras = {'common_candidate_pool': pool, 'common_generic_rules': RULES,
              'support_feedback': [], 'feedback_notice': 'No semantic reference labels supplied. Each group has one candidate, so soft ranking cannot change the selection. No independent verified semantic constraints are available.'}
    for method, instruction in (
        ('D', '\nMETHOD D: Review the common candidate draft against the complete raw Support and normative sources. Reflect on omissions, overconstraints, applicability and evidence mistakes, and produce the best corrected rubric. You may revise or replace any draft criterion; all supplied generic checks are available. Do not imitate an observed solution.'),
        ('E', '\nMETHOD E: Use the common generic rules as an explicit checking checklist, combine them with ordinary task-specific generation and the candidate suggestions, and produce the best rubric. You may correct the draft. This is a strong simple-combination control; no special finite candidate elimination algorithm is required.')
    ):
        folder = OUT/'jobs/generation'/task_id/method
        if not (folder/'request.json').exists():
            make_job(task_id, method, extra=extras, prompt=PROMPT+instruction)
    fdir = OUT/'jobs/generation'/task_id/'F'
    if (fdir/'output.json').exists():
        raise ValueError('Do not overwrite compiled output')
    make_job(task_id, 'F', extra=extras, model='deterministic_compiler_of_codex_pool',
             prompt='Compile all surviving single candidates without another model call. Preserve source text, ambiguity/failure and exact provenance. No claim of trajectory-dependent gain.')
    criteria = []
    for group, evaluated in zip(pool['groups'], result['groups']):
        if not evaluated['survivors']:
            continue
        candidate = deepcopy(group['candidates'][0])
        criteria.append({
            'id': 'C%d' % (len(criteria)+1), 'text': candidate['text'],
            'dimension': group.get('dimension', 'process'),
            **{key: candidate.get(key, '') for key in ('source_spans','applicability','satisfied_when','violated_when','unknown_when','evidence_needed')},
            'candidate_origin': {'requirement_id': group['requirement_id'], 'candidate_id': candidate['id']},
        })
    artifact = {'task_id': task_id, 'method_id': 'F', 'criteria': criteria,
                'execution_kind': 'deterministic_compilation_of_codex_generated_pool',
                'generation_notes': '候选池由独立 Codex 任务从规范生成；各组只有一个候选。软标签不能排除唯一候选，本例不请求无决策价值的软标签。程序仅检查来源并冻结，未产生依赖轨迹的筛选收益。',
                'limitations': ['本任务上候选机制未激活，F 的任何评价差异都不能归因于轨迹筛选。', '独立程序语义约束缺失；来源匹配不是规范蕴含证明。', '与 D/E 使用相同预算上限，但本退化分支少用一次最终作者子任务；不声称实际等 token。'],
                'read_manifest': {'files': [str(pool_path), str(DATA/'materials/tasks'/(task_id+'.json')), str(DATA/'materials/context'/(task_id+'.json'))] + [str(p) for p in support_paths],
                                  'complete': True, 'model_call_performed': False,
                                  'note': '编译器读取来源与候选；准备输入信封时程序还读取完整Support，但不把它们伪称成模型理解或筛选证据。'},
                'mechanism': result, 'pool_fingerprint': freeze_fingerprint(pool)}
    save(fdir/'output.json', artifact)
    # Selection is still executed and logged, but cannot change singleton text.
    support_pool = []
    for sid, path in zip(support_ids, support_paths):
        visible = load(path)
        features = {'event_kind:'+event['kind'] for event in visible['events']}
        for event in visible['events']:
            if event['kind'] not in ('action','tool_call'):
                continue
            text = json.dumps(event, ensure_ascii=False)
            for name, pattern in [('read', r'\b(cat|sed|head|tail|grep|rg)\b'),
                                  ('edit', r'write_text|write\(|apply_patch|sed -i|replace\('),
                                  ('test', r'pytest|unittest|runtests|test_[A-Za-z]'),
                                  ('diff', r'git diff'), ('submit', r'COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT')]:
                if re.search(pattern, text):
                    features.add('action_family:'+name)
        support_pool.append({'id': sid, 'coverage_features': sorted(features)})
    variants = []
    for method in ('random','coverage','disagreement'):
        selection = select_support(support_pool, pool['groups'], method=method, count=2, seed=0)
        filtered = filter_candidates(task, [], selection['selected_ids'])
        variants.append({'method': method, 'selection': selection,
                         'survivor_ids': [[c['id'] if isinstance(c,dict) else c for c in g['survivors']] for g in filtered['groups']],
                         'outcome': 'Singleton pool unchanged; no independent selection gain can be estimated.',
                         'feature_extraction': 'Coverage uses deterministic full-pool event-kind/action-family features, never reference labels. Disagreement is zero because each group has one candidate.',
                         'selected_input_bytes': sum(p.stat().st_size for sid,p in zip(support_ids,support_paths) if sid in selection['selected_ids'])})
    ablations = [{'disabled': [kind], 'result': filter_candidates(task, [], support_ids, disabled_constraints=[kind])}
                 for kind in ('object_version','event_order')]
    save(OUT/'mechanism'/ (task_id+'.json'), {'task_id': task_id, 'singleton_reduction': True,
         'groups': len(pool['groups']), 'candidates': sum(len(g['candidates']) for g in pool['groups']),
         'selection_variants': variants, 'constraint_ablations': ablations,
         'support_features': support_pool,
         'feature_extraction_bytes': sum(p.stat().st_size for p in support_paths),
         'note': '无独立已验证语义约束且无候选分歧；覆盖使用事件类别和动作类别，可选集不同但唯一候选不能变化。不得宣称选样或约束消融有效。'})
    return {'task_id': task_id, 'groups': len(pool['groups']), 'criteria': len(criteria), 'mechanism_active': False}


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--task',required=True)
    args=parser.parse_args();print(json.dumps(prepare(args.task), ensure_ascii=False))
