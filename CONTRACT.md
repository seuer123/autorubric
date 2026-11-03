# Agent Rubric Lab implementation contract

Local Python application, standard library HTTP server, vanilla browser UI. Bind only 127.0.0.1. No model weights or GPU required. External calls require configured credentials and an explicit positive local cost ceiling. Do not expose credentials through API, UI, logs or exports.

## Dataset

`data/*.json`: `{schema_version:1, provenance:{kind:"public"|"fixture",source_url,revision,notes}, tasks:[...]}`.

Task: `{id,title,domain,split:"dev"|"test"|"demo",goal,policy,tools:[],requirements:[],trajectories:[],provenance:{...}}`.
Requirement: `{id,text,source,condition,evidence_needed}`.
Trajectory: `{id,model,role:"support"|"query",steps:[{id,role,content,tool_name?,arguments?,result?}],features:{requirement_id:{state:"satisfied"|"violated"|"na"|"unknown",evidence:[step_id],path:string}},provenance:{...}}`.
Features are unverified weak annotations and never reference labels. Only support features may enter selection or generation. Public imported records may have no requirements/features until live preprocessing. Hidden expected actions, rewards and user-only goals must not enter generation or evaluation prompts. Keep hidden reference metadata in a separate audit file.

## Engine

Module `lab/engine.py`: `select_trajectories(task,method,budget,seed=0)` returns `{method,selected_ids,estimated_tokens,budget,coverage,relations,trace,feature_source}`. Methods `rules`, `random`, `coverage`, `relations`; prompt selection handled in API layer. Complete support trajectories only. Cost includes selected logs, weak features, relation notes; calculate the final serialized payload. Token estimate explicitly identified as conservative estimate until provider tokenizer exists. Relation rewards count only when both endpoints selected, deduplicate by requirement/state/path group. Coverage baseline sees same feature pool and counts requirement status and path coverage. Inspect rule applicability and evidence, never create negative relations from unknown/na. Stable seeded ordering. Stop when no feasible positive gain. Single and pair candidates for relations, single greedy baseline.

Helpers `selection_material(task,ids)` returns visible task context + chosen support logs/features/relations, `estimate_tokens(value)`; `build_fixture_rubric(task,selection)` and `evaluate_fixture(task,rubric,trajectory)` are deterministic plumbing demonstrations, prominently marked simulated, never scientific results. Engine has no model/network calls. Tests may be added/run because user explicitly requested verification.

## HTTP API

JSON errors `{error,message}`; all mutations local POST.
- GET `/api/status`: `{live_configured,model,base_url,budget_usd,spent_usd,fixture_notice}` (no secrets).
- GET `/api/tasks`: `{tasks:[{id,title,domain,split,trajectory_count,support_count,query_count,provenance,features_ready}]}`.
- GET `/api/tasks/{id}` full visible task.
- POST `/api/import` accepts normalized dataset; validate role split and unique ids.
- POST `/api/annotate` `{task_id}` live support preprocessing (may require API config).
- POST `/api/select` `{task_id,method,budget,seed}` -> engine result.
- POST `/api/rubrics` `{task_id,method,budget,seed,mode:"fixture"|"live"}` -> stored rubric `{id,task_id,mode,method,created_at,frozen:true,selection,criteria:[{id,requirement_id,text,source,condition,evidence_needed,decision_rules}],cost}`.
- GET `/api/rubrics?task_id=...` -> `{rubrics:[...]}`.
- POST `/api/evaluate` `{task_id,rubric_id,trajectory_id,mode}` -> `{id,task_id,rubric_id,trajectory_id,mode,judgments:[{criterion_id,state,evidence,reason}],cost}`; query only, frozen rubric.
- GET `/api/runs?task_id=...` -> `{runs:[...]}`.
- GET `/api/export?task_id=...` -> downloadable visible dataset + selections/rubrics/runs/provenance; never credentials.

Frontend may present API errors as actionable messages. Fixture buttons available only for provenance.kind=fixture. For public data with absent model config, show data audit and permit import/browsing; never manufacture live generated rubrics/scores.
