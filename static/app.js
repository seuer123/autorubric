"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const state = {
    status: null, summaries: [], task: null, trajectoryId: null,
    selection: null, rubrics: [], rubricId: null, runs: [], runId: null,
    tab: "data", busy: false, loadVersion: 0, newRubrics: new Set(), newRuns: new Set(),
    experiments: null, experimentsLoading: false,
    research: null, researchLoading: false, probe: null, probeLoading: false,
    tauGuide: null, coding: null, codingLoading: false, codingTask: null, codingTaskVersion: 0,
    webLoaded: false, webLoading: false,
    chinese: null, chineseLoading: false, chineseTrajectoryId: null,
  };
  const methods = {
    rules: { name: "仅任务规则", description: "不选择支持轨迹，作为仅依赖任务说明与规则的对照。" },
    random: { name: "随机选择", description: "按固定随机种子选择预算内的完整支持轨迹，作为选样对照。" },
    coverage: { name: "状态与路径覆盖", description: "覆盖要求对应的判断状态与执行路径；与关系方法读取同一组弱标注。" },
    combined: { name: "覆盖与难例组合", description: "将状态/路径覆盖与弱标注的违规密度代理等权组合；默认权重尚未经开发集调优。" },
    relations_no_contrast: { name: "移除正反关系收益", description: "机制消融：保持候选材料一致，仅关闭正反关系的选择收益。" },
    relations_no_alternative: { name: "移除合法替代收益", description: "机制消融：保持候选材料一致，仅关闭合法替代关系的选择收益。" },
    relations_single: { name: "逐条加入轨迹", description: "机制消融：使用相同关系目标，每次只加入单条轨迹。" },
    relations: { name: "要求关系选择", description: "历史候选方法：当前目标已被状态／路径阈值覆盖等价复算，不能当作新的关系信息贡献；仍保留用于对照。" },
    prompt: { name: "模型提示选样", description: "共享编译特征和精确子集成本，并允许一次计费的预算反馈；仍失败则保留失败。" },
  };
  const states = {
    satisfied: { name: "满足", tone: "success" }, violated: { name: "违反", tone: "danger" },
    na: { name: "不适用", tone: "neutral" }, unknown: { name: "证据不足", tone: "warning" },
  };
  const roleNames = { user: "用户", assistant: "智能体", tool: "工具返回", system: "系统", environment: "环境" };
  const featureNames = {
    requirements: "要求覆盖", requirement: "要求覆盖", requirement_coverage: "要求覆盖",
    contrast: "正反关系", contrasts: "正反关系", contrast_coverage: "正反关系覆盖",
    alternative: "合法替代", alternatives: "合法替代", alternative_coverage: "合法替代覆盖",
    states: "状态覆盖", state: "状态覆盖", paths: "路径覆盖", path: "路径覆盖",
    state_path: "状态与路径", relation: "要求关系", relations: "要求关系", score: "覆盖收益",
    positive_negative: "正反对照", legal_alternative: "合法替代", requirement_id: "对应要求",
    source: "来源", evidence: "证据",
  };

  function node(tag, className, text) {
    const value = document.createElement(tag);
    if (className) value.className = className;
    if (text !== undefined && text !== null) value.textContent = String(text);
    return value;
  }
  function replace(container, ...children) {
    container.replaceChildren(...children.filter(Boolean));
  }
  function textValue(value) {
    if (value === undefined || value === null || value === "") return "未提供";
    if (typeof value === "string") return value;
    return JSON.stringify(value, null, 2);
  }
  function number(value, decimals = 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed.toLocaleString("zh-CN", { maximumFractionDigits: decimals }) : "—";
  }
  function date(value) {
    if (!value) return "时间未记录";
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString("zh-CN", { hour12: false });
  }
  function badge(text, tone = "neutral") { return node("span", `badge ${tone}`, text); }
  function button(text, className, callback) {
    const element = node("button", `button ${className}`, text);
    element.type = "button";
    if (callback) element.addEventListener("click", callback);
    return element;
  }
  function empty(title, description) {
    const element = node("div", "empty");
    element.append(node("h4", "", title), node("p", "", description));
    return element;
  }
  function details(label, content) {
    const element = node("details", "details");
    element.append(node("summary", "", label), content);
    return element;
  }
  function pre(value) { return node("pre", "pre", textValue(value)); }
  function linkedSource(url, label) {
    if (typeof url !== "string") return null;
    try {
      const parsed = new URL(url);
      if (!["https:", "http:"].includes(parsed.protocol)) return null;
      const link = node("a", "", label);
      link.href = parsed.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      return link;
    } catch (_) { return null; }
  }
  function notice(message, tone = "success") {
    $("notice").textContent = message;
    $("notice").className = `notice ${tone}`;
    $("notice").hidden = !message;
    $("notice").setAttribute("role", tone === "error" ? "alert" : "status");
  }
  async function api(path, body) {
    let response;
    try {
      response = await fetch(path, body === undefined ? { headers: { Accept: "application/json" }, cache: "no-store" } : {
        method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(body),
      });
    } catch (_) {
      throw new Error("无法连接本地服务。请确认服务仍在运行，然后点击“刷新数据与状态”。");
    }
    let result;
    try { result = await response.json(); } catch (_) {
      throw new Error(`服务返回了无法读取的数据（HTTP ${response.status}）。请检查本地服务日志后重试。`);
    }
    if (!response.ok || !result || result.error) {
      throw new Error(result?.message || `请求未完成（HTTP ${response.status}）。`);
    }
    return result;
  }
  async function refreshStatus() {
    state.status = await api("/api/status");
    renderStatus();
  }
  function isFixture() { return state.task?.provenance?.kind === "fixture"; }
  function liveAvailable() { return Boolean(state.status?.live_configured) && !state.status?.api_disabled; }
  function trajectories(role) { return (state.task?.trajectories || []).filter((item) => !role || item.role === role); }
  function hasFeatures() {
    const supports = trajectories("support");
    return Boolean(state.task?.requirements?.length && supports.length && supports.every((item) => Object.keys(item.features || {}).length));
  }
  function currentRubric() { return state.rubrics.find((item) => item.id === state.rubricId); }
  function evaluateRubric() { return state.rubrics.find((item) => item.id === $("evaluation-rubric").value); }
  function currentRun() { return state.runs.find((item) => item.id === state.runId); }
  function config() {
    const budget = Number($("selection-budget").value);
    const seed = Number($("selection-seed").value);
    if (!Number.isSafeInteger(budget) || budget < 100 || budget > 2000000) throw new Error("请输入 100–2,000,000 之间的整数输入预算。");
    if (!Number.isSafeInteger(seed) || seed < 0) throw new Error("随机种子必须是大于或等于 0 的整数。");
    return { task_id: state.task.id, method: $("selection-method").value, budget, seed };
  }
  function origin(item, kind) {
    if (item.mode === "fixture") return { text: "人工示例 · 仅验证流程", tone: "warning" };
    if (item.cached || item.cache_hit || item.cost?.cached || item.cost?.cache_hit) return { text: "模型 API · 缓存命中", tone: "query" };
    const newlyCreated = kind === "rubric" ? state.newRubrics.has(item.id) : state.newRuns.has(item.id);
    return { text: newlyCreated ? "模型 API · 本次生成" : "模型 API 历史回放 · 无新调用", tone: newlyCreated ? "success" : "query" };
  }
  function setBusy(busy, message = "正在处理…") {
    state.busy = busy;
    $("busy-notice").hidden = !busy;
    $("busy-text").textContent = message;
    updateControls();
  }
  async function action(message, operation) {
    if (state.busy) return;
    notice("");
    setBusy(true, message);
    try { await operation(); }
    catch (error) {
      if (state.task) $("task-select").value = state.task.id;
      notice(error.message || String(error), "error");
    }
    finally {
      try { await refreshStatus(); } catch (_) { /* Keep the meaningful operation error visible. */ }
      setBusy(false);
    }
  }

  function renderStatus() {
    const status = state.status;
    $("connection-badge").className = `badge ${status ? (liveAvailable() ? "success" : "neutral") : "danger"}`;
    $("connection-badge").textContent = status ? (status.api_disabled ? "Codex 离线实验 · API 已禁用" : liveAvailable() ? "模型 API 可用" : "本地浏览模式") : "服务未连接";
    const entries = status ? [
      ["本轮模式", status.api_disabled ? "Codex 离线记录" : liveAvailable() ? "模型 API 可用" : "本地浏览"],
      ["历史 API 模型", status.model || "未指定"],
      ["历史调用上限", `$${number(status.budget_usd, 4)}`],
      ["历史账本费用", `$${number(status.spent_usd, 4)}`],
    ] : [["服务", "无法读取状态"]];
    replace($("runtime-status"), ...entries.flatMap(([key, value]) => [node("dt", "", key), node("dd", "", value)]));
    updateControls();
  }
  function renderTaskMenu() {
    replace($("task-select"));
    if (!state.summaries.length) {
      const option = node("option", "", "暂无任务，请导入规范 JSON");
      option.value = "";
      $("task-select").append(option);
      return;
    }
    for (const task of state.summaries) {
      const guide = state.tauGuide?.tasks?.[task.id];
      const option = node("option", "", guide ? `${guide.title_zh} · ${task.id}` : task.title || task.id);
      option.value = task.id;
      $("task-select").append(option);
    }
    if (state.task) $("task-select").value = state.task.id;
  }
  function renderWorkspaceHeading() {
    const experiment = state.tab === "experiments";
    const research = state.tab === "research";
    const coding = state.tab === "coding", chinese = state.tab === "chinese", web = state.tab === "web";
    const guide = state.tauGuide?.tasks?.[state.task?.id];
    $("workspace-title").textContent = web ? "网页任务" : coding ? "Coding 先导验证" : chinese ? "中文工具调用案例" : research ? "方案与诊断" : experiment ? "批量实验与参考复核" : guide?.title_zh || state.task?.title || state.task?.id || "从执行记录，到可检查的评测准则";
    $("workspace-description").textContent = web ? "WebArena 官方测试任务 · 2026 年 12 月 2 日" : coding ? "公开轨迹、强提示词对照和候选筛选：分别查看有无增量及其证据。" : chinese ? "点披萨并记录花费：任务来自公开数据，工具在本地执行，来源性质明确标注。" : research ? "从真实记录区分问题来源，在有限候选空间中展示准则生成机制。" : experiment ? "查看真实批量进展、强模型参考一致性与已记录费用。" : "先选择支持轨迹，生成并冻结准则，再评价独立的新轨迹。";
    document.querySelector(".app-layout").classList.toggle("standalone-view", coding || chinese || web);
  }
  function renderTaskSidebar() {
    renderWorkspaceHeading();
    const task = state.task;
    if (!task) {
      replace($("task-meta"));
      replace($("source-card"), node("h3", "", "尚未选择任务"), node("p", "", "导入公开轨迹或选择内置人工示例开始。"));
      return;
    }
    const splitNames = { dev: "开发任务", test: "测试任务", demo: "演示任务" };
    replace($("task-meta"), badge(task.domain || "未分类"), badge(splitNames[task.split] || task.split || "未分组"), badge(`${trajectories("support").length} 支持`, "support"), badge(`${trajectories("query").length} 被评`, "query"));
    const provenance = task.provenance || {};
    const isPublic = provenance.kind === "public";
    $("source-card").className = `source-card${isFixture() ? " fixture" : ""}`;
    replace($("source-card"), node("h3", "", isFixture() ? "人工示例 · 仅验证流程" : isPublic ? "公开数据 · 来源可追溯" : "用户导入 · 来源待核验"),
      node("p", "", isFixture() ? "这里的人工轨迹与确定性准则用于演示数据流，不是实证实验结果。" : isPublic ? "公开历史轨迹；执行环境版本未完全核实，仅用于探索验证。" : "新准则生成与新轨迹评价需要模型 API。已保存版本可直接回放，不发起新调用。"));
    if (isPublic) $("source-card").append(node("p", "", "当前要求和弱标注状态以任务记录为准。已保存版本可直接回放，不发起新调用。"));
    if (provenance.notes) $("source-card").append(isPublic ? details("导入时来源备注（原文）", pre(provenance.notes)) : node("p", "", textValue(provenance.notes)));
    if (provenance.revision) $("source-card").append(node("p", "", `数据版本：${provenance.revision}`));
    const link = linkedSource(provenance.source_url, "查看数据来源 ↗");
    if (link) $("source-card").append(link);
  }
  function renderContext() {
    const task = state.task;
    if (!task) { replace($("task-context"), empty("选择一项任务", "数据载入后，可以查看任务规则、支持轨迹与独立被评轨迹。")); return; }
    const card = node("section", "card context-card");
    const body = node("div", "card-body");
    const heading = node("div", "context-head");
    heading.append(node("h4", "", "可见任务目标"), badge(task.id));
    const goal = node("div");
    const guide = state.tauGuide?.tasks?.[task.id];
    const domain = state.tauGuide?.domains?.[task.domain];
    goal.append(heading, node("p", "goal prose", guide?.goal_zh || textValue(task.goal)));
    if (guide) {
      goal.append(node("p", "reading-focus", `阅读重点：${guide.focus}`), details("查看英文任务原文", node("p", "prose small", textValue(task.goal))));
      goal.append(node("p", "muted small", state.tauGuide.notice));
    }
    body.append(goal);
    if (domain) {
      const policy = details("中文政策要点 · 不是新增评分标准", bulletList(domain.policy_points));
      policy.open = true; body.append(policy);
    }
    body.append(details(domain ? "查看完整英文政策与工具原文" : "任务政策与工具说明", (() => {
      const block = node("div");
      block.append(node("p", "prose small", textValue(task.policy)));
      if (task.tools?.length) block.append(details(`工具说明 · ${task.tools.length} 项`, pre(task.tools)));
      return block;
    })()));
    const requirementList = node("ul", "requirements-list");
    for (const requirement of task.requirements || []) {
      const item = node("li", "requirement-item");
      item.append(node("strong", "", `${requirement.id} · ${requirement.text || "未命名要求"}`));
      for (const [label, value] of [["依据", requirement.source], ["适用条件", requirement.condition], ["所需证据", requirement.evidence_needed]]) {
        if (value) item.append(node("p", "muted", `${label}：${textValue(value)}`));
      }
      requirementList.append(item);
    }
    body.append(details(`候选要求 · ${(task.requirements || []).length} 项`, requirementList.childElementCount ? requirementList : node("p", "muted small", "尚未提取候选要求。可以先浏览原始记录；配置模型后在“预算选样”中预处理。")));
    card.append(body);
    replace($("task-context"), card);
  }
  function renderTrajectoryList() {
    const list = $("trajectory-list");
    replace(list);
    $("trajectory-total").textContent = `${trajectories().length} 条`;
    for (const role of ["support", "query"]) {
      const group = trajectories(role);
      list.append(node("div", "trajectory-group-label", role === "support" ? `支持轨迹 · 参与生成 (${group.length})` : `被评轨迹 · 独立保留 (${group.length})`));
      if (!group.length) list.append(node("p", "muted small", "暂无此类轨迹"));
      for (const trajectory of group) {
        const item = node("button", `trajectory-button${trajectory.id === state.trajectoryId ? " active" : ""}${role === "query" ? " is-query" : ""}`);
        item.type = "button";
        item.setAttribute("aria-pressed", trajectory.id === state.trajectoryId ? "true" : "false");
        item.append(node("div", "trajectory-id", trajectory.id), node("div", "trajectory-model", trajectory.model || "模型未记录"));
        const caption = node("div", "trajectory-caption");
        caption.append(badge(role === "support" ? "Support" : "Query", role), node("span", "", `${(trajectory.steps || []).length} 条记录`));
        item.append(caption);
        item.addEventListener("click", () => {
          state.trajectoryId = trajectory.id;
          renderTrajectoryList();
          renderDataTimeline();
        });
        list.append(item);
      }
    }
  }
  function renderTimeline(trajectory, container, header, highlighted = []) {
    replace(container);
    replace(header);
    if (!trajectory) {
      header.append(node("h4", "", "执行时间线"));
      container.append(empty("选择一条轨迹", "按消息、工具调用与返回结果查看执行过程。"));
      return;
    }
    const title = node("div");
    title.append(node("h4", "", trajectory.id), node("p", "", trajectory.model || "模型未记录"));
    header.append(title, badge(trajectory.role === "query" ? "Query · 不参与生成" : "Support · 可参与生成", trajectory.role));
    const timeline = node("ol", "timeline");
    const highlightedIds = new Set(highlighted.map(String));
    const guide = state.tauGuide?.trajectories?.[trajectory.id];
    const toolNames = state.tauGuide?.domains?.[state.task?.domain]?.tool_names || {};
    if (guide) container.append(node("div", "info-block", guide.summary));
    if (guide?.key_events) {
      const jump = node("div", "reading-jumps");
      jump.append(node("span", "muted small", "中文关键事件："));
      for (const id of Object.keys(guide.key_events)) jump.append(button(id, "quiet compact", () => {
        const target = Array.from(container.querySelectorAll("[data-step-id]")).find((row) => row.dataset.stepId === id);
        if (target) target.scrollIntoView({ block: "center", behavior: "smooth" });
      }));
      container.append(jump);
    }
    for (const [index, step] of (trajectory.steps || []).entries()) {
      const id = String(step.id ?? index);
      const role = step.role || "environment";
      const row = node("li", `step ${["tool", "user", "assistant"].includes(role) ? role : "environment"}${highlightedIds.has(id) ? " highlight" : ""}`);
      row.dataset.stepId = id;
      const top = node("div", "step-top");
      top.append(node("span", "step-label", `${roleNames[role] || role}${step.tool_name ? ` · ${toolNames[step.tool_name] || step.tool_name}` : ""}`), node("span", "step-id", id));
      row.append(top);
      const translation = guide?.key_events?.[id];
      if (translation) row.append(node("div", "step-translation", translation));
      if (step.content !== undefined && step.content !== null && step.content !== "") {
        const original = node("div", "step-content", textValue(step.content));
        row.append(translation || (domainGuideAvailable() && role === "system") ? details("查看英文原文", original) : original);
      }
      if (step.tool_name && toolNames[step.tool_name]) row.append(node("p", "muted small", step.tool_name));
      if (step.arguments !== undefined && step.arguments !== null) {
        const block = details("调用参数", pre(step.arguments));
        block.open = true;
        row.append(block);
      }
      if (step.result !== undefined && step.result !== null) {
        const block = details("工具结果", pre(step.result));
        block.open = true;
        row.append(block);
      }
      if (step.content === undefined && step.arguments === undefined && step.result === undefined) row.append(node("p", "muted small", "此条记录未提供消息内容。"));
      timeline.append(row);
    }
    container.append(timeline.childElementCount ? timeline : empty("暂无消息", "此轨迹没有可展示的执行消息。"));
    if (trajectory.role === "support" && Object.keys(trajectory.features || {}).length) {
      container.append(details("查看选样弱标注（未经独立核验）", pre(trajectory.features)));
    }
  }
  function renderDataTimeline() {
    renderTimeline(trajectories().find((item) => item.id === state.trajectoryId), $("timeline-container"), $("timeline-header"));
  }
  function domainGuideAvailable() { return Boolean(state.tauGuide?.domains?.[state.task?.domain]); }
  function bulletList(items) {
    const list = node("ul", "research-list");
    for (const item of Array.isArray(items) ? items : []) list.append(node("li", "", typeof item === "string" ? item : item.text || item.description || textValue(item)));
    return list;
  }
  function metric(label, value, description) {
    const element = node("div", "metric");
    element.append(node("div", "metric-label", label), node("div", "metric-value", value), node("p", "metric-description", description));
    return element;
  }
  function selectionIds(record) {
    return record.added_ids || record.candidate_ids || record.ids || record.selected_ids || record.added || [];
  }
  function explainTrace(record) {
    if (typeof record === "string") return record;
    if (record.reason || record.explanation) return textValue(record.reason || record.explanation);
    const pieces = [];
    const ids = selectionIds(record);
    if (Array.isArray(ids) && ids.length) pieces.push(`加入 ${ids.join(" + ")}`);
    const gain = record.gain ?? record.marginal_gain ?? record.utility_gain;
    const cost = record.cost ?? record.token_cost ?? record.added_tokens ?? record.incremental_tokens;
    if (gain !== undefined) pieces.push(`新增覆盖收益 ${number(gain, 4)}`);
    if (cost !== undefined && typeof cost !== "object") pieces.push(`新增输入估计 ${number(cost)} 字节`);
    const ratio = record.ratio ?? record.gain_per_token;
    if (ratio !== undefined) pieces.push(`收益 / 长度 ${number(ratio, 6)}`);
    return pieces.length ? pieces.join(" · ") : "选样记录见下方原始字段。";
  }
  function relationSummary(relation) {
    if (typeof relation === "string") return relation;
    const id = relation.requirement_id || relation.requirement || "未命名要求";
    const type = relation.type || relation.kind || "关系";
    const ids = relation.trajectory_ids || relation.pair || relation.ids || relation.endpoints || [];
    const name = featureNames[type] || type;
    return `${id} · ${name}${Array.isArray(ids) && ids.length ? ` · ${ids.join(" ↔ ")}` : ""}`;
  }
  function renderSelection() {
    const result = state.selection;
    const container = $("selection-result");
    if (!result) {
      replace(container, empty("尚未计算选样", "选择方法与输入预算后，查看完整轨迹集合、覆盖信息和逐轮选择记录。"));
      return;
    }
    const metrics = node("div", "metric-grid");
    metrics.append(metric("选中完整轨迹", `${(result.selected_ids || []).length} 条`, methods[result.method]?.name || result.method), metric("输入长度估计", number(result.estimated_tokens), "保守估计 · 非供应商精确计费"), metric("预算使用", Number(result.budget) > 0 ? `${number(100 * Number(result.estimated_tokens || 0) / Number(result.budget), 1)}%` : "—", `预算 ${number(result.budget)} 字节`));
    replace(container, metrics);
    container.append(node("div", "info-block", "这里的覆盖收益用于选择生成材料，不是对智能体的质量评分；某要求被观察到违规，也属于该要求的可见证据。"));
    const grid = node("div", "selection-grid");
    const selected = node("section", "card");
    const header = node("div", "card-header");
    header.append(node("h4", "", "所选支持轨迹"), badge("弱标注 · 非参考真值"));
    selected.append(header);
    if (!(result.selected_ids || []).length) selected.append(node("div", "card-body muted small", result.method === "rules" ? "本次仅使用任务规则，不加入支持轨迹。" : "当前预算或可用信息下未选入轨迹。可检查预算、日志长度和弱标注。"));
    for (const id of result.selected_ids || []) {
      const trajectory = trajectories("support").find((item) => item.id === id);
      const item = node("div", "selected-item");
      const top = node("div", "item-head");
      top.append(node("strong", "", id), button("查看轨迹", "quiet small", () => openTrajectory(id)));
      item.append(top, node("p", "", trajectory?.model || "模型未记录"));
      const matching = (Array.isArray(result.trace) ? result.trace : []).find((entry) => {
        const ids = selectionIds(entry);
        return Array.isArray(ids) && ids.includes(id);
      });
      item.append(node("p", "", matching ? explainTrace(matching) : (result.method === "random" ? "按指定随机种子与预算选入；无质量排序含义。" : "由当前选择方法选入，完整过程见下方选样记录。")));
      if (trajectory?.features) {
        const chips = node("div", "chips");
        for (const [requirement, feature] of Object.entries(trajectory.features)) {
          const info = states[feature.state] || { name: feature.state || "未标注", tone: "neutral" };
          chips.append(badge(`${requirement} · ${info.name}`, info.tone));
        }
        item.append(chips);
      }
      selected.append(item);
    }
    const coverage = node("section", "card");
    const coverageHeader = node("div", "card-header");
    coverageHeader.append(node("h4", "", "覆盖与关系"));
    coverage.append(coverageHeader);
    const body = node("div", "card-body");
    const list = node("ul", "mini-list");
    if (result.coverage && typeof result.coverage === "object") {
      for (const [key, value] of Object.entries(result.coverage)) {
        const entry = node("li");
        const description = value && typeof value === "object" && Object.hasOwn(value, "covered") && Object.hasOwn(value, "total")
          ? `${number(value.covered)} / ${number(value.total)} 项${Number.isFinite(value.ratio) ? ` · ${number(value.ratio * 100, 1)}%` : ""}${Number(value.total) === 0 ? " · 无可用关系或类别" : ""}`
          : textValue(value);
        entry.append(node("strong", "", featureNames[key] || key), node("p", "muted prose", description));
        list.append(entry);
      }
    }
    body.append(list.childElementCount ? list : node("p", "muted small", "该方法未返回覆盖细项。"));
    const relations = Array.isArray(result.relations) ? result.relations : Object.values(result.relations || {});
    if (relations.length) {
      const relationList = node("ul", "mini-list");
      for (const relation of relations) {
        const entry = node("li", "", relationSummary(relation));
        entry.append(details("关系原始记录", pre(relation)));
        relationList.append(entry);
      }
      body.append(details(`关系记录 · ${relations.length} 项`, relationList));
    }
    coverage.append(body);
    grid.append(selected, coverage);
    container.append(grid);
    const traceCard = node("section", "card trace-card");
    const traceHeader = node("div", "card-header");
    traceHeader.append(node("h4", "", "逐轮选样记录"));
    traceCard.append(traceHeader);
    const trace = Array.isArray(result.trace) ? result.trace : [];
    for (const [index, record] of trace.entries()) {
      const row = node("div", "trace-row");
      row.append(node("h5", "", `第 ${index + 1} 步`), node("p", "", explainTrace(record)), details("查看记录字段", pre(record)));
      traceCard.append(row);
    }
    if (!trace.length) traceCard.append(node("div", "card-body muted small", "本次没有逐轮选择记录。"));
    container.append(traceCard);
    if (result.stop_reason || result.feature_source) container.append(details("估计口径与来源", pre({ stop_reason: result.stop_reason, feature_source: result.feature_source, token_estimator: result.token_estimator || result.estimator || "UTF-8 字节保守估计，非供应商精确 token 数" })));
  }
  function renderGenerationConfig() {
    const method = $("selection-method").value;
    $("method-description").textContent = methods[method]?.description || "";
    $("generation-config").textContent = `${methods[method]?.name || method} · 输入预算 ${number($("selection-budget").value)} 字节 · 随机种子 ${$("selection-seed").value || "0"}`;
    const mode = $("generation-mode").value;
    let explanation = mode === "fixture"
      ? "确定性人工示例，不调用模型；结果仅用于检查流程与界面。"
      : "调用配置的模型生成准则；服务器保存选样材料，并冻结生成版本。实际调用受本地费用上限约束。";
    if (state.status?.api_disabled && mode !== "fixture") explanation = "本轮已禁用模型 API。这里保留历史冻结版本；新增 Codex 实验请查看“Coding 先导”。";
    if (["coverage", "relations", "prompt"].includes(method) && !hasFeatures()) {
      explanation += " 当前支持弱标注尚未齐备，请到“预算选样”完成预处理，或选择仅任务规则、随机方法。";
    }
    $("generation-explanation").textContent = explanation;
    $("features-status").textContent = hasFeatures() ? "全部支持轨迹已有弱标注" : "支持弱标注尚未齐备；可先选择规则或随机方法";
  }
  function renderRubrics() {
    const versions = $("rubric-versions");
    replace(versions);
    for (const [index, rubric] of state.rubrics.entries()) {
      const item = node("button", `version-button${rubric.id === state.rubricId ? " active" : ""}`);
      item.type = "button";
      const source = origin(rubric, "rubric");
      item.append(node("strong", "", `版本 ${index + 1} · ${methods[rubric.method]?.name || rubric.method || "准则"}`), node("small", "", date(rubric.created_at)), node("small", "", source.text));
      item.addEventListener("click", () => {
        state.rubricId = rubric.id;
        if (rubric.frozen) $("evaluation-rubric").value = rubric.id;
        renderRubrics(); updateControls();
      });
      versions.append(item);
    }
    const container = $("rubric-detail");
    const rubric = currentRubric();
    if (!rubric) {
      replace(container, empty("尚无冻结准则", isFixture() ? "可以先运行人工示例验证完整流程，或在配置模型后生成真实版本。" : "公开数据需要模型 API 生成准则。未配置时可浏览与导出数据。"));
      return;
    }
    const heading = node("div", "rubric-heading");
    const name = node("div");
    name.append(node("h4", "", `准则 ${rubric.id}`), node("p", "", `支持轨迹：${(rubric.selection?.selected_ids || []).join("、") || "仅任务规则"}`));
    const chips = node("div", "chips");
    const source = origin(rubric, "rubric");
    chips.append(badge(rubric.frozen ? "已冻结" : "尚未冻结", rubric.frozen ? "success" : "warning"), badge(source.text, source.tone));
    heading.append(name, chips);
    replace(container, heading);
    if (rubric.mode === "fixture") container.append(node("p", "inline-warning", "人工示例 · 以下准则为流程演示，不是模型生成效果或研究结论。"));
    else container.append(node("p", "info-block", `${rubric.model ? `生成模型：${rubric.model}。` : ""}真实模型输出仍需独立参考标注核验；页面展示的是生成与冻结记录，不是方法有效性结论。`));
    const criteria = node("div", "criteria-list");
    for (const criterion of rubric.criteria || []) {
      const card = node("section", "card criterion-card");
      const top = node("div", "criterion-top");
      top.append(badge(criterion.id), badge(`要求 ${criterion.requirement_id || "未关联"}`, "support"));
      card.append(top, node("h4", "", criterion.text || "未提供准则描述"));
      const definitions = node("dl", "definition-grid");
      for (const [label, value] of [["规则来源", criterion.source], ["适用条件", criterion.condition], ["所需证据", criterion.evidence_needed]]) {
        definitions.append(node("dt", "", label), node("dd", "", textValue(value)));
      }
      card.append(definitions);
      const rules = node("div", "rule-block");
      rules.append(node("div", "muted small", "判断规则"));
      if (criterion.decision_rules && typeof criterion.decision_rules === "object" && !Array.isArray(criterion.decision_rules)) {
        const ruleList = node("dl", "definition-grid");
        for (const [key, value] of Object.entries(criterion.decision_rules)) ruleList.append(node("dt", "", states[key]?.name || key), node("dd", "", textValue(value)));
        rules.append(ruleList);
      } else rules.append(node("p", "prose small", textValue(criterion.decision_rules)));
      card.append(rules);
      criteria.append(card);
    }
    container.append(criteria.childElementCount ? criteria : empty("该版本没有准则条目", "请检查生成记录。空准则不能证明任务评价有效。"));
    if (rubric.cost !== undefined) container.append(details("成本与调用记录", pre(rubric.cost)));
    if (rubric.selection) container.append(details("本版本选样快照", pre(rubric.selection)));
  }
  function renderEvaluationControls() {
    const previousRubric = $("evaluation-rubric").value;
    const previousQuery = $("evaluation-query").value;
    replace($("evaluation-rubric"));
    replace($("evaluation-query"));
    const available = state.rubrics.filter((item) => item.frozen);
    if (!available.length) {
      const option = node("option", "", "请先生成并冻结准则"); option.value = ""; $("evaluation-rubric").append(option);
    }
    for (const [index, rubric] of available.entries()) {
      const option = node("option", "", `版本 ${index + 1} · ${methods[rubric.method]?.name || rubric.method} · ${rubric.mode === "fixture" ? "人工示例" : "模型 API"}`);
      option.value = rubric.id; $("evaluation-rubric").append(option);
    }
    if (available.some((item) => item.id === previousRubric)) $("evaluation-rubric").value = previousRubric;
    else if (available.length) $("evaluation-rubric").value = available[available.length - 1].id;
    const queries = trajectories("query");
    if (!queries.length) {
      const option = node("option", "", "没有独立被评轨迹"); option.value = ""; $("evaluation-query").append(option);
    }
    for (const trajectory of queries) {
      const option = node("option", "", `${trajectory.id} · ${trajectory.model || "模型未记录"}`);
      option.value = trajectory.id; $("evaluation-query").append(option);
    }
    if (queries.some((item) => item.id === previousQuery)) $("evaluation-query").value = previousQuery;
    updateControls();
  }
  function evidenceIds(evidence) {
    if (!Array.isArray(evidence)) return evidence ? [String(evidence)] : [];
    return evidence.map((item) => typeof item === "string" || typeof item === "number" ? String(item) : String(item.step_id || item.id || "")).filter(Boolean);
  }
  function renderEvaluation() {
    replace($("evaluation-history"));
    for (const [index, run] of state.runs.entries()) {
      const item = node("button", `version-button${run.id === state.runId ? " active" : ""}`);
      item.type = "button";
      item.append(node("strong", "", `记录 ${index + 1} · ${run.trajectory_id}`), node("small", "", origin(run, "run").text));
      item.addEventListener("click", () => {
        state.runId = run.id;
        $("evaluation-rubric").value = run.rubric_id;
        $("evaluation-query").value = run.trajectory_id;
        renderEvaluation(); updateControls();
      });
      $("evaluation-history").append(item);
    }
    const container = $("evaluation-result");
    const run = currentRun();
    if (!run) {
      replace(container, empty("尚无评价记录", "选择冻结准则和独立被评轨迹后，逐项查看结论及对应证据。"));
      $("evaluation-evidence").hidden = true;
      return;
    }
    const rubric = state.rubrics.find((item) => item.id === run.rubric_id);
    const query = trajectories("query").find((item) => item.id === run.trajectory_id);
    const heading = node("div", "result-heading");
    const title = node("div");
    title.append(node("h4", "", `被评轨迹：${run.trajectory_id}`), node("p", "", `冻结准则 ${run.rubric_id} · 评价记录 ${run.id}`));
    const source = origin(run, "run");
    heading.append(title, badge(source.text, source.tone));
    replace(container, heading);
    if (run.mode === "fixture") container.append(node("p", "inline-warning", "人工示例 · 这些判断用于验证流程，不能作为模型能力或方法效果的证据。"));
    const judgments = Array.isArray(run.judgments) ? run.judgments : [];
    const counts = node("div", "state-counts");
    for (const [key, info] of Object.entries(states)) counts.append(badge(`${info.name} ${judgments.filter((item) => item.state === key).length}`, info.tone));
    container.append(counts);
    const list = node("div", "criteria-list");
    for (const judgment of judgments) {
      const info = states[judgment.state] || { name: "未知输出状态", tone: "warning" };
      const criterion = rubric?.criteria?.find((item) => item.id === judgment.criterion_id);
      const card = node("section", `card judgment-card ${Object.hasOwn(states, judgment.state) ? judgment.state : "unknown"}`);
      const top = node("div", "item-head");
      top.append(node("strong", "", `${judgment.criterion_id} · ${criterion?.text || "准则描述未载入"}`), badge(info.name, info.tone));
      card.append(top, node("p", "", judgment.reason || "未提供判断理由"));
      const evidence = evidenceIds(judgment.evidence);
      const evidenceRow = node("div", "evidence-links");
      evidenceRow.append(node("span", "", evidence.length ? "定位证据" : "未引用证据"));
      for (const id of evidence) {
        const link = node("button", "evidence-link", id);
        link.type = "button";
        link.addEventListener("click", () => locateEvidence(query, id));
        evidenceRow.append(link);
      }
      card.append(evidenceRow);
      list.append(card);
    }
    container.append(list.childElementCount ? list : empty("未返回分项判断", "该记录未包含可展示的分项评价，请检查模型输出。"));
    if (run.cost !== undefined) container.append(details("成本与调用记录", pre(run.cost)));
    $("evaluation-evidence").hidden = !query;
    if (query) renderTimeline(query, $("evaluation-timeline"), $("evaluation-timeline-header"));
  }
  function locateEvidence(query, id) {
    if (!query) { notice("该评价引用的被评轨迹未载入，无法定位证据。", "error"); return; }
    const exists = (query.steps || []).some((step, index) => String(step.id ?? index) === id);
    if (!exists) { notice(`引用 ${id} 不在该轨迹的可见记录中。此处需要人工复核，界面不会补造证据。`, "warning"); return; }
    $("evaluation-evidence").hidden = false;
    renderTimeline(query, $("evaluation-timeline"), $("evaluation-timeline-header"), [id]);
    const row = Array.from($("evaluation-timeline").querySelectorAll("[data-step-id]")).find((item) => item.dataset.stepId === id);
    if (row) row.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "center" });
  }
  function updateControls() {
    const task = Boolean(state.task), busy = state.busy, live = liveAvailable(), fixture = isFixture();
    const method = $("selection-method").value;
    const needsFeatures = ["coverage", "relations", "prompt"].includes(method);
    const selectionReady = !needsFeatures || hasFeatures();
    $("task-select").disabled = busy || !state.summaries.length;
    $("refresh-button").disabled = busy;
    $("import-button").disabled = busy;
    $("export-button").disabled = busy || !task;
    for (const id of ["selection-method", "selection-budget", "selection-seed"]) $(id).disabled = busy || !task;
    const promptOption = $("selection-method").querySelector('option[value="prompt"]');
    promptOption.disabled = !live || fixture;
    $("select-button").disabled = busy || !task || !selectionReady || (method === "prompt" && (!live || fixture));
    $("select-button").textContent = method === "prompt" ? "运行提示选样（API）" : "计算选样";
    $("select-button").title = selectionReady ? "按当前配置选择完整支持轨迹" : "覆盖与关系方法需要全部支持轨迹的弱标注，可先预处理或改用随机、仅规则方法";
    $("annotate-button").disabled = busy || !task || fixture || !live || !trajectories("support").length || Boolean(state.rubrics.length);
    $("annotate-button").title = fixture ? "人工示例已有演示特征，不进行真实标注" : state.status?.api_disabled ? "本轮已禁用模型 API；历史弱标注仍可查看" : state.rubrics.length ? "已有冻结准则，重新标注需要导入新的任务版本" : live ? "调用模型提取候选要求与支持轨迹弱标注，计入费用" : "模型 API 当前不可用";
    const fixtureOption = $("generation-mode").querySelector('option[value="fixture"]');
    const liveOption = $("generation-mode").querySelector('option[value="live"]');
    fixtureOption.disabled = !fixture;
    liveOption.disabled = !live || fixture;
    if (fixture) $("generation-mode").value = "fixture";
    if (!fixture && $("generation-mode").value === "fixture") $("generation-mode").value = "live";
    $("generation-mode").disabled = busy || !task || (!fixture && !live);
    $("generate-button").disabled = busy || !task || !selectionReady || (method === "prompt" && (!live || fixture)) || ($("generation-mode").value === "fixture" ? !fixture : !live);
    $("generate-button").title = !fixture && !live ? "本地回放模式；新增 Codex 记录请查看 Coding 先导" : "使用当前选样方法、预算与随机种子生成冻结版本";
    $("configuration-hint").hidden = !task || fixture || live;
    $("configuration-hint").textContent = state.status?.api_disabled ? "本轮使用 Codex 完成实验，模型 API 已禁用。可浏览、导出并回放已有准则和判断；新增实验在“Coding 先导”单独展示。" : "当前处于本地浏览模式，可浏览、导出并回放已有准则和判断。缺失的生成或评分记录保持缺失。";
    for (const id of ["evaluation-rubric", "evaluation-query"]) $(id).disabled = busy || !task;
    const rubric = evaluateRubric();
    const canEvaluate = rubric && rubric.frozen && $("evaluation-query").value && (rubric.mode === "fixture" ? fixture : live);
    $("evaluate-button").disabled = busy || !canEvaluate;
    $("evaluation-mode-note").textContent = rubric ? (rubric.mode === "fixture" ? "人工示例 · 确定性流程验证" : live ? "模型 API · 费用计入本地上限" : "历史判断可回放；本轮不通过模型 API 评价新轨迹") : "只有独立 Query 轨迹可在这里评价";
    renderGenerationConfig();
  }
  function reported(value, suffix = "") {
    return value === null || value === undefined || !Number.isFinite(Number(value)) ? "未记录" : `${number(value)}${suffix}`;
  }
  function reportedMoney(value) {
    return value === null || value === undefined || !Number.isFinite(Number(value)) ? "未完整记录" : `$${Number(value).toFixed(6)}`;
  }
  function experimentTable(headers, rows, captionText) {
    const wrap = node("div", "experiment-table-wrap");
    const table = node("table", "experiment-table");
    table.append(node("caption", "sr-only", captionText));
    const head = node("thead"), headRow = node("tr");
    for (const title of headers) { const cell = node("th", "", title); cell.scope = "col"; headRow.append(cell); }
    head.append(headRow); table.append(head);
    const body = node("tbody");
    for (const values of rows) {
      const row = node("tr");
      for (const value of values) {
        const cell = node("td");
        cell.append(value instanceof Node ? value : document.createTextNode(String(value)));
        row.append(cell);
      }
      body.append(row);
    }
    table.append(body); wrap.append(table); return wrap;
  }
  function agreement(value) {
    return value == null || !Number.isFinite(Number(value)) ? "未提供" : `${(Number(value) * 100).toFixed(1)}%`;
  }
  function renderSilverReference(reference) {
    const card = node("section", "card experiment-report-card silver-reference-card");
    const head = node("div", "card-header");
    const statusNames = { stopped_service_errors: "已停止 · 服务失败", stage_failures: "存在失败 · 比较不可用", records_unverified: "停止记录待核验", binding_invalid: "绑定待核验", unavailable: "比较不可用" };
    head.append(node("h4", "", "强模型银标准 · 参考复核记录"), badge(reference.available ? "报告已保存" : statusNames[reference.status] || "待完成／未提供", reference.available ? "query" : statusNames[reference.status] ? "warning" : "neutral"));
    card.append(head, node("p", "experiment-table-note", reference.message || "暂无绑定本实验的报告。"));
    if (reference.packet_id) {
      const scope = reference.scope || {};
      const stats = node("div", "metric-grid silver-reference-stats");
      stats.append(metric("参考模型", reference.model || "未记录", "模型标注，非独立人工真值"),
        metric("已登记范围", `${reported(scope.task_count)} 任务 / ${reported(scope.query_count)} Query`, `${reported(scope.requirement_count)} 项任务级要求；主标签 repeat ${reference.primary_repeat ?? "未记录"}`),
        metric("每方法固定分母", reported(scope.fixed_denominator), "只覆盖已登记要求与 Query；不代表全任务准确率"));
      card.append(stats);
    }
    const stages = reference.stage_progress;
    if (stages?.available) {
      const requirements = stages.requirements, labels = stages.labels, primary = stages.primary, second = stages.repeat1;
      const progress = node("div", "metric-grid silver-reference-stats");
      progress.append(metric("要求抽取完成", `${reported(requirements.complete)} / ${reported(requirements.planned)} 任务`, `失败 ${reported(requirements.failed)} · 无记录 ${reported(requirements.missing)} · 非法 ${reported(requirements.invalid)}`),
        metric("标签阶段完成", `${reported(labels.complete)} / ${reported(labels.planned)}`, `失败 ${reported(labels.failed)} · 无记录 ${reported(labels.missing)} · 非法 ${reported(labels.invalid)}`),
        metric("已识别标签调用", `${reported(labels.known_unique_calls)} 次`, `其中 ${reported(labels.known_failed_calls)} 次失败；重试仍计调用，不增加预定阶段分母`),
        metric("主参考 repeat 0", `${reported(primary.complete)} / ${reported(primary.planned)} Query`, `完整标签 ${reported(primary.complete_cells)} / ${reported(primary.planned_cells)} 格；缺失／非法 ${reported(primary.unavailable_cells)} 格`),
        metric("复核 repeat 1", `${reported(second.complete)} / ${reported(second.planned)} Query`, `完整标签 ${reported(second.complete_cells)} / ${reported(second.planned_cells)} 格；不得替代主参考`),
        metric("完整方法比较", "不可用", stages.mapping_status === "not_started" ? "映射未启动；没有方法一致性或 F1" : "尚无完整绑定报告；不从部分记录生成指标"));
      card.append(progress, node("p", "experiment-table-note", `${stages.note} ${stages.stopped_service_errors ? "停止状态与阶段文件摘要已核对；刷新页面不会恢复调用。" : "本页只展示已保存状态，不推断后台进程仍在运行。"}`));
    } else if (stages?.message) {
      card.append(node("p", "experiment-table-note", stages.message));
    }
    if (reference.available) {
      const repeat = reference.repeat_check || {};
      const stability = node("div", "silver-reference-stability");
      stability.append(node("h5", "", "参考重复稳定性"), node("p", "muted small",
        `覆盖调整后一致性 ${agreement(repeat.coverage_adjusted_label_match?.rate)}（${reported(repeat.coverage_adjusted_label_match?.numerator)} / ${reported(repeat.planned_cells)}）；实际可比较 ${reported(repeat.valid_repeat1_cells)} 格，缺失 ${reported(repeat.missing_repeat1_cells)} 格，非法 ${reported(repeat.invalid_repeat1_cells)} 格。`),
        node("p", "muted small", `主调用来源 ${reported(repeat.primary_unique_execution_count)} 次，第二次来源 ${reported(repeat.repeat1_unique_execution_count)} 次；复用主调用 ${reported(repeat.reused_primary_execution_count)} 次。独立执行覆盖 ${agreement(repeat.distinct_execution_coverage?.rate)}；不同调用不等于统计独立。`));
      card.append(stability);
      const missingKeys = ["missing_or_ambiguous_candidate_slot", "missing_rubric", "missing_or_ambiguous_mapping", "reference_not_fully_mapped", "invalid_mapping_criterion", "ambiguous_full_mapping"];
      const runKeys = ["missing_or_ambiguous_run", "failed_run", "invalid_judgments_schema", "missing_or_duplicate_criterion_judgment", "invalid_judgment", "invalid_candidate_schema"];
      const totalErrors = (row, keys) => keys.reduce((sum, key) => sum + (Number(row.error_counts?.[key]) || 0), 0);
      const rows = (reference.groups || []).map((row) => [methods[row.method]?.name || row.method,
        `r${row.repeat_id}`, agreement(row.task_macro_four_state_agreement),
        `${reported(row.pooled_four_state_agreement?.numerator)} / ${reported(row.fixed_denominator)}`,
        reported(totalErrors(row, missingKeys)), reported(totalErrors(row, runKeys)), reported(row.error_counts?.state_disagreement || 0)]);
      card.append(experimentTable(["方法", "重复", "任务等权四态一致性", "一致格 / 固定分母", "准则缺失／映射问题", "评分缺失／非法／失败", "有效状态分歧"], rows, "保存的模型参考一致性及失败原因"),
        node("p", "experiment-table-note", "前列为任务等权平均，计数列为所有格汇总，权重口径不同。缺项与失败保留分母；不据此生成方法有效性结论。"));
      const cost = reference.reference_costs || {};
      card.append(node("p", "experiment-table-note", `参考调用已识别成本 ${reportedMoney(cost.identified_reference_cost_usd)}。它已包含在全库账本中，与主方法成本分开列出，不再相加计费。`));
      const details = node("details", "silver-reference-details");
      details.append(node("summary", "", "查看保存报告与逐项失败明细"), node("pre", "", JSON.stringify(reference.raw_report, null, 2)));
      card.append(details);
    }
    if (reference.plan_digest) {
      card.append(node("p", "experiment-table-note experiment-fingerprint", `参考包 ${reference.packet_id} · ${reference.binding === "frozen_candidate_groups" ? "已匹配主实验方法组" : "按主冻结登记，尚无候选映射报告"}\n计划摘要 ${reference.plan_digest}${reference.main_freeze_digest ? `\n主冻结 ${reference.main_freeze_digest}` : ""}`));
    }
    return card;
  }
  function renderExperiments() {
    const data = state.experiments;
    if (!data) return;
    const inventory = data.inventory || {}, ledger = data.project_ledger || {};
    replace($("experiment-inventory"),
      metric("公开任务", reported(inventory.public_task_count), `开发 ${reported(inventory.splits?.dev)} · 保留集 ${reported(inventory.splits?.test)}；排除人工示例`),
      metric("真实来源轨迹", reported(inventory.trajectory_count), `Support ${reported(inventory.support_count)} · Query ${reported(inventory.query_count)}`),
      metric("来源模型", reported(inventory.model_count), "按可见数据实际统计，不是评测模型排名"),
      metric("全库账本估算", reportedMoney(ledger.amount_usd), `${reported(ledger.call_count)} 条调用记录；包含其他实验及保守预留`));
    const select = $("experiment-select");
    replace(select);
    for (const experiment of data.experiments || []) {
      const option = node("option", "", `${experiment.experiment_id} · ${experiment.split === "dev" ? "开发" : "保留集"} · ${date(experiment.started_at)} · ${experiment.task_ids.length} 任务`);
      option.value = experiment.experiment_id; select.append(option);
    }
    if (!select.options.length) { const option = node("option", "", "尚无已保存实验"); option.value = ""; select.append(option); }
    select.value = data.selected_experiment_id || "";
    const content = $("experiment-content");
    replace(content);
    if ((data.notices || []).length) content.append(node("p", "inline-warning", data.notices.join("\n")));
    const experiment = data.selected;
    if (!experiment) {
      content.append(empty("尚无批量实验清单", "公开数据规模与全库账本仍可查看；本页不会自动生成实验或补造进度。"));
      return;
    }
    content.append(node("p", "inline-warning", experiment.reference_note));
    const summary = node("section", "card experiment-summary");
    const heading = node("div", "item-head");
    heading.append(node("h4", "", experiment.experiment_id), badge(experiment.exploratory ? "探索性实验 · 非正式效果证据" : "效果尚未验证", "warning"));
    summary.append(heading,
      node("p", "muted small", `${experiment.protocol_version} · ${experiment.model || "模型未记录"} · 重复编号 ${experiment.repeat_id ?? "未记录"} · ${experiment.task_ids.length} 个任务 · ${experiment.methods.length} 种方法`),
      node("p", "experiment-fingerprint", `协议指纹 ${experiment.protocol_hash}`),
      node("p", "muted small", `材料比例 ${experiment.budget_ratio == null ? "未记录" : `${number(experiment.budget_ratio * 100)}%`} · ${experiment.selection_config_status === "fixed_default_not_tuned" ? "固定默认配置，尚未调优" : experiment.selection_config_status} · 清单更新 ${date(experiment.updated_at)}`),
      node("p", "muted small", experiment.note));
    content.append(summary);
    if (experiment.progress_update_note) content.append(node("p", "inline-warning", experiment.progress_update_note));
    const counts = experiment.counts || {};
    const stats = node("div", "metric-grid experiment-progress-stats");
    stats.append(metric("计划评价单元", reported(counts.planned), "任务 × 方法 × 固定 query 范围"),
      metric("已核对保存记录", reported(counts.completed), `另有 ${reported(counts.unknown)} 项记录待核验；不代表评分正确`),
      metric("评价失败", reported(counts.failed), "失败仍保留在计划分母内"),
      metric("上游阻塞", reported(counts.blocked), "预处理或准则生成未完成／失败"),
      metric("待运行", reported(counts.pending), "计划中尚无结果的评价单元"),
      metric("评价处理中", reported(counts.running), "只显示清单状态，不推断后台进程存活"));
    content.append(stats);
    content.append(renderSilverReference(experiment.silver_reference || {}));
    const progressCard = node("details", "card experiment-report-card experiment-collapsible");
    const progressHead = node("summary", "experiment-detail-summary");
    progressHead.append(node("strong", "", "逐任务 × 方法进展"), node("span", "muted small", `${experiment.rows?.length || 0} 组 · 已保存 ${reported(counts.completed)} / ${reported(counts.planned)} · 展开查看明细`));
    progressCard.append(progressHead);
    const labels = { complete: ["记录齐备", "success"], blocked: ["上游阻塞", "warning"], has_failures: ["存在失败", "danger"], record_missing: ["记录待核验", "warning"], running: ["处理中", "query"], pending: ["待运行", "neutral"] };
    const rows = (experiment.rows || []).map((row) => {
      const task = node("div", "experiment-task-cell");
      task.append(node("strong", "", row.task_id), node("small", "muted", row.task_title));
      const status = labels[row.status] || [row.status, "neutral"];
      const completed = `${reported(row.counts.completed)} / ${reported(row.denominator)}`;
      return [task, methods[row.method]?.name || row.method, completed,
        `${reported(row.counts.failed)} / ${reported(row.counts.blocked)} / ${reported(row.counts.pending)}`,
        `${reported(row.selected_count)} / ${reported(row.support_count)}`,
        `${reported(row.candidate_contrast_groups)} / ${reported(row.candidate_alternative_groups)}`,
        badge(status[0], status[1])];
    });
    progressCard.append(experimentTable(["任务", "方法", "保存 / 计划", "失败 / 阻塞 / 待运行", "选中 / 支持轨迹", "候选正反 / 替代组", "状态"], rows, "本实验各任务和方法的固定范围进展"),
      node("p", "experiment-table-note", "候选关系来自已保存选样快照，属于弱标注统计；未记录显示缺失，不当作 0。不同实验、协议指纹和开发修订不汇总。"));
    content.append(progressCard);
    const costs = experiment.cost_report || {};
    const costCard = node("details", "card experiment-report-card experiment-collapsible");
    const costHead = node("summary", "experiment-detail-summary");
    costHead.append(node("strong", "", "本实验成本明细"), node("span", "muted small", `新增付款估算 ${reportedMoney(costs.incremental_payment_estimate_usd)} · 展开查看分项`));
    costCard.append(costHead, node("p", "experiment-table-note", costs.note || "该实验未保存成本汇总。"));
    if (costs.available && costs.methods?.length) {
      const costRows = costs.methods.map((row) => [row.task_id, methods[row.method]?.name || row.method,
        reportedMoney(row.incremental_payment_estimate_usd), reportedMoney(row.original_execution_cost_usd),
        reportedMoney(row.shared_preprocessing_cost_usd), reportedMoney(row.standalone_with_preprocessing_usd)]);
      costCard.append(experimentTable(["任务", "方法", "本轮新增付款", "原始调用重建", "共享预处理", "独立运行含预处理"], costRows, "方法成本与全库账本分开列示"));
    }
    costCard.append(node("p", "experiment-table-note", "材料字节预算与供应商实际输入 token 分开记录。缓存不算独立重复；各方法的独立运行成本不能相加作为真实付款。"));
    content.append(costCard, node("p", "muted small", `只读快照 ${date(data.generated_at)} · 点击“刷新实验进展”更新；没有后台轮询。`));
  }
  async function loadExperiments(id = state.experiments?.selected_experiment_id) {
    if (state.experimentsLoading) return;
    state.experimentsLoading = true;
    $("experiment-refresh").disabled = true;
    $("experiment-select").disabled = true;
    $("panel-experiments").setAttribute("aria-busy", "true");
    try {
      state.experiments = await api(`/api/experiments${id ? `?experiment_id=${encodeURIComponent(id)}` : ""}`);
      renderExperiments();
    } finally {
      state.experimentsLoading = false;
      $("experiment-refresh").disabled = false;
      $("experiment-select").disabled = !state.experiments?.experiments?.length;
      $("panel-experiments").removeAttribute("aria-busy");
    }
  }
  function researchList(values) {
    const list = node("ul", "research-list");
    for (const value of values || []) list.append(node("li", "", textValue(value)));
    return list;
  }
  function researchState(value) {
    const item = states[value];
    return badge(item?.name || value || "未判断", item?.tone || "neutral");
  }
  function researchEvents(row) {
    const list = node("ol", "research-events");
    for (const event of row.events || []) {
      const item = node("li");
      item.append(node("code", "", event.id), node("span", "", event.text || event.type));
      list.append(item);
    }
    const box = node("div");
    box.append(node("p", "muted small", row.complete ? "该示例声明日志完整" : "该示例声明日志不完整"), list);
    return box;
  }
  async function openDiagnostic(item) {
    await loadTask(item.task_id);
    const run = state.runs.find((value) => value.id === item.run_id);
    const trajectoryId = item.trajectory_id || run?.trajectory_id;
    if (trajectoryId && state.task?.trajectories?.some((value) => value.id === trajectoryId)) {
      state.trajectoryId = trajectoryId;
      renderTrajectoryList();
      const trajectory = state.task.trajectories.find((value) => value.id === trajectoryId);
      renderTimeline(trajectory, $("timeline-container"), $("timeline-header"), item.event_ids || []);
      openTab("data");
      const first = $("timeline-container").querySelector(".highlight");
      (first || $("timeline-header")).scrollIntoView({ block: "center" });
    } else if (run) {
      state.runId = run.id; renderEvaluation(); openTab("evaluation");
    } else if (item.rubric_id && state.rubrics.some((value) => value.id === item.rubric_id)) {
      state.rubricId = item.rubric_id; renderRubrics(); openTab("rubrics");
    } else { openTab("data"); }
  }
  function renderResearch() {
    const data = state.research;
    if (!data) return;
    const overview = $("research-overview");
    replace(overview);
    const conclusion = node("section", "card research-conclusion");
    conclusion.append(node("h4", "", "本轮能确认的结论"), researchList([
      "当前关系目标可由状态／路径阈值覆盖等价复算，不能作为新增关系信息的证据。",
      "七个完成任务没有合法替代候选组，相关消融未改变选集；组件有效性没有得到验证。",
      "强模型参考不完整，完整一致率和 F1 不可用，不能据此给方法排名。",
      "下一步验证轨迹能否减少准则的遗漏与条件错误；候选机制尚未证明优于强提示或已有方法组合。",
    ]));
    overview.append(conclusion);
    const diagnostics = data.diagnostics || {};
    const heading = node("div", "section-heading research-heading");
    heading.append(node("h3", "", diagnostics.title || "真实实验案例诊断"));
    overview.append(heading);
    if (diagnostics.scope) overview.append(node("p", "muted small research-scope-note", diagnostics.scope));
    const cases = node("div", "research-cases");
    for (const item of diagnostics.cases || []) {
      const card = node("article", "card research-case");
      card.append(badge(item.category || "案例诊断", "query"), node("h4", "", item.title), node("p", "", item.finding), node("p", "muted", item.interpretation));
      if (item.limitation) card.append(node("p", "research-case-limit", item.limitation));
      const identifiers = node("div", "research-identifiers");
      for (const [label, value] of [["任务", item.task_id], ["轨迹", item.trajectory_id], ["准则", item.rubric_id], ["评价", item.run_id], ["事件", (item.event_ids || []).join("、")]]) {
        if (value) identifiers.append(node("p", "small", `${label}：${value}`));
      }
      card.append(details("查看记录编号", identifiers));
      if (item.task_id) card.append(button("打开原始记录", "secondary small", () => action("正在回放案例关联的原始记录…", () => openDiagnostic(item))));
      cases.append(card);
    }
    overview.append(cases.childElementCount ? cases : empty("暂无案例记录", "本地案例诊断文件尚未提供。"));
    const prototype = data.prototype;
    if (!prototype) return;
    $("research-prototype").hidden = false;
    $("prototype-title").textContent = prototype.title;
    $("prototype-description").textContent = prototype.description;
    $("prototype-notice").textContent = prototype.notice;
    $("prototype-policy").textContent = prototype.policy;
    $("prototype-scope").textContent = prototype.scope;
    $("probe-budget").max = prototype.supports.length;
    $("probe-budget").value = prototype.default_budget;
    const supportBox = $("probe-supports");
    replace(supportBox, node("legend", "", "生成用 Support · 人工开发标签"));
    for (const row of prototype.supports) {
      const card = node("div", "research-support");
      const label = node("label", "research-support-label");
      const check = node("input");
      check.type = "checkbox"; check.value = row.id; check.name = "probe-support";
      check.addEventListener("change", invalidateProbe);
      label.append(check, node("strong", "", `${row.id} · ${row.title}`));
      card.append(label, details("展开事件与开发标签", researchEvents(row)));
      const expanded = card.querySelector("details");
      expanded.append(node("p", "small", `人工开发标签：${states[row.expected]?.name || row.expected}`), node("p", "muted small", row.label_source));
      supportBox.append(card);
    }
    const grammar = node("div", "research-grammar");
    for (const item of prototype.grammar || []) grammar.append(node("p", "small", `${item.title}：${item.values.join(" / ")}`));
    const grammarDetails = details(`有限候选空间与实现边界 · ${prototype.candidate_count} 个候选`, (() => {
      const box = node("div"); box.append(grammar, researchList(prototype.limitations)); return box;
    })());
    grammarDetails.id = "prototype-grammar";
    if ($("prototype-grammar")) $("prototype-grammar").replaceWith(grammarDetails); else supportBox.after(grammarDetails);
    const next = $("research-next"); replace(next);
    const plan = diagnostics.next_experiment;
    if (plan) {
      const box = node("section", "card research-next-card");
      box.append(node("h4", "", "下一轮如何验证候选方法"));
      if (plan.hypothesis) box.append(node("p", "", plan.hypothesis));
      for (const [label, key] of [["公平对照", "comparators"], ["观察指标", "metrics"], ["收缩主张的条件", "stop_rules"]]) {
        if (plan[key]?.length) box.append(node("h5", "", label), researchList(plan[key]));
      }
      next.append(box);
    }
    state.probe = null; replace($("probe-result")); $("probe-status").textContent = "选择预算后运行；也可设为 0，观察没有轨迹约束时保留的歧义。";
    updateProbeControls();
  }
  function invalidateProbe() {
    if (state.probe) {
      state.probe = null;
      replace($("probe-result"));
      $("probe-status").textContent = "选择设置已改变，请重新筛选。旧结果已清除，避免混用不同配置。";
    }
    updateProbeControls();
  }
  function updateProbeControls() {
    const manual = $("probe-strategy").value === "manual";
    $("probe-run").disabled = state.probeLoading || state.researchLoading || !state.research?.prototype;
    $("probe-strategy").disabled = state.probeLoading;
    $("probe-budget").disabled = state.probeLoading;
    for (const check of document.querySelectorAll('input[name="probe-support"]')) check.disabled = state.probeLoading || !manual;
    $("probe-selection-hint").textContent = manual ? "仅勾选的 Support 进入筛选，未勾选的标签不会用于排除候选。Query 始终独立保留。" : "每步先按候选预测分歧选择 Support，再读取该条人工开发标签。下方勾选标记展示运行后实际选入的轨迹。";
  }
  function renderProbe() {
    const result = state.probe;
    const box = $("probe-result"); replace(box);
    if (!result) return;
    const selection = result.selection, generation = result.generation;
    if ($("probe-strategy").value === "automatic") {
      for (const check of document.querySelectorAll('input[name="probe-support"]')) check.checked = selection.selected_ids.includes(check.value);
    }
    const summary = node("div", "research-probe-summary");
    summary.append(badge("人工机制示例", "warning"), badge(`${selection.selected_ids.length} 条 Support`, "support"), badge(`${generation.survivor_ids.length} / ${generation.candidate_count} 个候选保留`, generation.ambiguity ? "warning" : "neutral"), badge("0 次模型调用 · $0"));
    box.append(summary);
    const stage1 = node("section", "research-stage");
    stage1.append(node("h4", "", "1  轨迹如何排除候选解释"));
    const steps = node("ol", "research-selection-steps");
    for (const step of selection.steps) {
      const line = node("li");
      const counts = Object.entries(step.prediction_counts || {}).map(([key, count]) => `${states[key]?.name || key} ${count}`).join("、");
      line.append(node("strong", "", `${step.support_id} · ${step.title}`), node("p", "small", `读取标签前的候选判断：${counts}。`), node("p", "small", `读取该条开发标签后，候选由 ${step.remaining_before} 个保留为 ${step.remaining_after} 个。`));
      steps.append(line);
    }
    stage1.append(steps.childElementCount ? steps : node("p", "muted", "未选入 Support，全部候选保留。"));
    const candidates = node("div", "research-candidates");
    for (const candidate of generation.candidates) {
      const content = node("div"); content.append(node("p", "", candidate.text));
      for (const rejection of candidate.rejections || []) {
        content.append(node("p", "small", `${rejection.support_id}：候选判为${states[rejection.predicted]?.name || rejection.predicted}，人工开发标签为${states[rejection.expected]?.name || rejection.expected}。${rejection.reason || ""}`), node("p", "muted small", `依据事件：${(rejection.evidence || []).join("、") || "无可引用事件"}`));
      }
      candidates.append(details(`${candidate.id} · ${candidate.retained ? "保留" : "排除"}`, content));
    }
    stage1.append(details("查看全部候选与逐项排除依据", candidates)); box.append(stage1);
    const stage2 = node("section", "research-stage");
    stage2.append(node("h4", "", "2  冻结生成结果"));
    const statusText = generation.status === "inconsistent" ? "没有一致候选，当前材料不足以生成有效准则。" : generation.ambiguity ? "仍有多个一致解释。保留歧义，不用 Query 标签挑选答案。" : "当前人工开发样例在预设语法内保留了一个候选。";
    stage2.append(node("p", "research-frozen-text", generation.rubric_text), node("p", "inline-warning", statusText), details("冻结版本标识", node("p", "research-identifiers small", generation.frozen_digest)));
    box.append(stage2);
    const stage3 = node("section", "research-stage"); stage3.append(node("h4", "", "3  在冻结后检查独立 Query"), node("p", "muted small", result.evaluation.notice));
    const queryList = node("div", "research-query-list");
    for (const row of result.evaluation.queries) {
      const card = node("article", "research-query");
      const title = node("div", "item-head"); title.append(node("strong", "", `${row.id} · ${row.title}`), researchState(row.state)); card.append(title);
      if (row.ambiguous) card.append(node("p", "small", `保留候选存在分歧：${row.possible_states.map((value) => states[value]?.name || value).join(" / ")}。`));
      card.append(node("p", "small", `人工示例参考：${states[row.expected]?.name || row.expected}；${row.agreement ? "本次判断与该示例参考一致" : "未形成与该示例参考一致的判断"}。`));
      if (row.reason) card.append(node("p", "muted small", row.reason));
      const query = state.research.prototype.queries.find((item) => item.id === row.id);
      if (query) card.append(details("展开独立轨迹事件", researchEvents(query)));
      if (row.evidence?.length) card.append(node("p", "muted small", `引用事件：${row.evidence.join("、")}`));
      queryList.append(card);
    }
    stage3.append(queryList); box.append(stage3);
    box.append(button("导出本次机制示例记录", "secondary", () => {
      const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob), link = node("a"); link.href = url; link.download = "autorubric-boundary-fixture.json";
      document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    }));
  }
  async function loadResearch() {
    if (state.researchLoading || state.probeLoading) return;
    state.researchLoading = true; $("research-refresh").disabled = true;
    $("panel-research").setAttribute("aria-busy", "true"); updateProbeControls();
    try { state.research = await api("/api/research"); renderResearch(); }
    finally { state.researchLoading = false; $("research-refresh").disabled = false; $("panel-research").removeAttribute("aria-busy"); updateProbeControls(); }
  }
  async function runProbe() {
    if (state.probeLoading) return;
    const budget = Number($("probe-budget").value);
    const maximum = state.research?.prototype?.supports.length || 0;
    if (!Number.isInteger(budget) || budget < 0 || budget > maximum) { $("probe-status").textContent = `请输入 0 到 ${maximum} 之间的整数预算。`; return; }
    const body = { selection_budget: budget };
    if ($("probe-strategy").value === "manual") body.support_ids = Array.from(document.querySelectorAll('input[name="probe-support"]:checked'), (item) => item.value);
    state.probeLoading = true; state.probe = null; replace($("probe-result")); updateProbeControls(); $("research-refresh").disabled = true;
    $("probe-status").textContent = "正在本地筛选候选；没有模型调用…";
    try { state.probe = await api("/api/research/probe", body); renderProbe(); $("probe-status").textContent = "机制示例已完成。结果仅用于理解筛选流程，不证明研究方法有效。"; }
    catch (error) { $("probe-status").textContent = error.message; }
    finally { state.probeLoading = false; updateProbeControls(); $("research-refresh").disabled = false; }
  }

  const pilotMethods = [
    { id: "A", name: "任务与仓库", text: "仅任务说明与固定仓库上下文，使用强提示生成准则。" },
    { id: "B", name: "再看最终补丁", text: "加入相同 Support 的最终补丁，检查代码产物的信息。" },
    { id: "C", name: "再看完整轨迹", text: "加入完整 Support，检查执行过程是否有额外信息。" },
    { id: "D", name: "强提示与反思", text: "相同信息下，使用检查与反思作为更强对照。" },
    { id: "E", name: "简单规则组合", text: "相同信息加固定规则，检查提升是否只是规则叠加。" },
    { id: "F", name: "候选解释筛选", text: "本轮每组仅一个候选，实际只编译准则；筛选机制尚未得到检验。" },
  ];
  function readable(value, fallback = "未记录") {
    return value === undefined || value === null ? fallback : typeof value === "string" ? value : typeof value === "number" || typeof value === "boolean" ? String(value) : textValue(value);
  }
  function dataCard(title, ...children) {
    const card = node("section", "card pilot-card");
    card.append(node("h4", "", title), ...children.filter(Boolean));
    return card;
  }
  function provenanceLinks(records) {
    const container = node("div", "pilot-sources");
    for (const record of Array.isArray(records) ? records : records ? [records] : []) {
      if (typeof record === "string") { container.append(node("p", "small", record)); continue; }
      const row = node("div", "pilot-source");
      row.append(node("strong", "", record.name || record.id || "公开来源"));
      const link = linkedSource(record.url || record.source_url || record.dataset_url, "打开原始来源 ↗");
      if (link) row.append(link);
      for (const key of ["observed", "not_established", "license", "selection_reason"]) {
        if (record[key]) row.append(node("p", "small", (key === "not_established" ? "尚未核实：" : key === "license" ? "许可：" : "") + readable(record[key])));
      }
      if (record.revision) row.append(node("p", "experiment-fingerprint", "版本：" + record.revision));
      container.append(row);
    }
    return container;
  }
  function downloadRecord(data, name) {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob), link = document.createElement("a");
    link.href = url; link.download = name; document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function criteriaRows(rubric) {
    if (Array.isArray(rubric)) return rubric;
    return rubric?.criteria || rubric?.rubric?.criteria || [];
  }
  function criterionCards(criteria) {
    const list = node("div", "criteria-list pilot-criteria");
    for (const criterion of criteria || []) {
      const card = node("article", "criterion-card");
      if (typeof criterion === "string") { card.append(node("p", "", criterion)); list.append(card); continue; }
      card.append(node("h4", "", readable(criterion.text || criterion.criterion || criterion.description || criterion.title)));
      if (criterion.id || criterion.criterion_id) card.append(badge(criterion.id || criterion.criterion_id));
      const fields = node("dl", "definition-grid");
      for (const [label, value] of [["依据", criterion.source || criterion.source_quote || criterion.source_spans], ["适用条件", criterion.condition || criterion.applicability], ["所需证据", criterion.evidence_needed || criterion.evidence], ["满足", criterion.satisfied_when], ["违反", criterion.violated_when], ["证据不足", criterion.unknown_when], ["判断规则", criterion.decision_rule || criterion.rule]]) {
        if (value !== undefined) fields.append(node("dt", "", label), node("dd", "", readable(value)));
      }
      card.append(fields); list.append(card);
    }
    return list;
  }
  const webMethods = { strong: "强任务准则", scoped: "范围与证据约束准则" };
  const webTasks = {
    "webarena.24": ["筛选提到定价不公的评论者", "四条轨迹的目标、初始商品和评论入口一致。两个站点副本显示的购物车件数相差 1。"],
    "webarena.40": ["核实驾车能否在一小时内到达影院", "四条轨迹的目标、初始地图坐标和去掉节点编号后的完整首屏文字一致。"],
  };
  function webTaskCard(task) {
    const [title, admission] = webTasks[task.id] || [task.id, ""];
    const card = dataCard(title, node("p", "muted small", task.id), node("p", "pilot-question", task.goal),
      node("p", "reading-focus", admission));
    const roles = task.roles.map((role) => [role.id, role.id.startsWith("S") ? "生成准则" : "冻结后评价", role.model, role.steps]);
    card.append(details("轨迹分工与初始页面", dataCard("记录来源",
      experimentTable(["轨迹", "用途", "来源模型", "步骤"], roles, "生成与评价轨迹分工"),
      node("p", "small", task.initial_title))));
    const criteria = node("div");
    for (const [method, text] of Object.entries(task.rubrics)) criteria.append(node("h5", "", webMethods[method]), bulletList(text));
    card.append(details("比较两套冻结准则", criteria));
    for (const query of task.queries) {
      const body = node("div");
      const outcome = query.reference_success == null ? "未定" : query.reference_success ? "成功" : "失败";
      const sideEffect = query.reference_side_effect == null ? "未定" : query.reference_side_effect ? "有" : "无";
      body.append(node("p", "small", `人工参考共 ${query.reference_count} 份，任务${outcome}，副作用${sideEffect}。`));
      for (const judgment of query.judgments) {
        body.append(node("h5", "", `${webMethods[judgment.method]} · ${judgment.state}`),
          node("p", "", judgment.evidence), node("p", "small muted", judgment.reason));
      }
      body.append(details("展开原始动作与页面文字节选", pre(query.excerpt)));
      card.append(details(`${query.id} · 人工判断${outcome} · 查看逐组判断`, body));
    }
    return card;
  }
  async function loadWeb() {
    state.webLoading = true;
    const target = $("web-overview");
    replace(target, node("p", "muted", "正在读取网页任务的本地实验记录…"));
    try {
      const data = await api("/api/web-pilot");
      const rows = Object.entries(data.by_method).map(([method, scores]) => [webMethods[method],
        `${scores.correct_success} / ${scores.known_success_reference}`,
        `${scores.correct_side_effect} / ${scores.known_side_effect_reference}`]);
      const result = dataCard("对照人工标注",
        experimentTable(["准则", "完成判断一致", "副作用判断一致"], rows, "两组在相同 Query 上的判断与人工标注的一致数"),
        node("p", "reading-focus", "两道任务各用两条 Support 生成准则，再对另外两条 Query 评分。四条 Query 中一条成功、三条失败，均无副作用。"),
        node("p", "small muted", "每组由同一作者编写三条准则，由同一名 Codex 评分者盲评后核对人工标注。样本仅含两道任务，未观测到的副作用和跨任务收益仍待检验。"));
      const source = linkedSource("https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/tree/" + data.revision, "查看固定版本的公开数据");
      if (source) result.append(source);
      replace(target, result, ...data.tasks.map(webTaskCard));
      state.webLoaded = true;
    } catch (error) {
      replace(target, empty("网页实验暂时无法读取", error.message), button("重新读取", "secondary", loadWeb));
    } finally { state.webLoading = false; }
  }
  async function loadCoding() {
    if (state.codingLoading) return;
    state.codingLoading = true; $("coding-refresh").disabled = true;
    try {
      state.coding = await api("/api/coding-pilot"); renderCoding();
      const tasks = state.coding.tasks || [];
      if (tasks.length) await loadCodingTask(state.codingTask?.id && tasks.some((row) => row.id === state.codingTask.id) ? state.codingTask.id : tasks[0].id);
    } catch (error) { replace($("coding-overview"), empty("先导记录暂时无法读取", error.message)); }
    finally { state.codingLoading = false; $("coding-refresh").disabled = false; }
  }
  function renderCoding() {
    const data = state.coding, container = $("coding-overview");
    if (!data) return;
    replace(container);
    const top = dataCard(data.title || "公开 coding agent 轨迹先导");
    top.append(badge("Codex 实验记录 · 不调用模型 API", "query"));
    if (data.status) top.append(node("p", "small", typeof data.status === "object" ? data.status.label || data.status.message || readable(data.status) : data.status));
    if (data.notice) top.append(node("p", "prose", data.notice));
    const summaries = data.results?.conclusions || data.results?.summary || data.conclusions;
    if (typeof summaries === "string") top.append(node("p", "pilot-conclusion", summaries));
    else if (Array.isArray(summaries)) top.append(bulletList(summaries));
    else top.append(node("p", "muted", "结论只依据已保存的对照结果；尚未完成或缺少参考的部分不会显示为零分。"));
    container.append(top);
    const methods = node("div", "pilot-methods");
    for (const method of pilotMethods) {
      const card = node("article", "pilot-method");
      card.append(badge(method.id, ["D", "E"].includes(method.id) ? "query" : "neutral"), node("h4", "", method.name), node("p", "", method.text));
      methods.append(card);
    }
    container.append(methods);
    const results = data.results || {};
    const comparisons = results.comparisons || [];
    if (comparisons.length) {
      const metricNames = { violation_miss_rate: "违规未检出率（越低越好）", false_violation_rate: "非违规项误罚率（越低越好）", silver_agreement: "银标准一致率（越高越好）" };
      const points = (v) => typeof v === "number" ? (v * 100).toFixed(1) + " 个百分点" : "不可计算";
      const rows = comparisons.map((row) => [
        row.label || row.comparison || row.id || "对照",
        metricNames[row.metric] || readable(row.metric || row.measure),
        points(row.difference ?? row.delta),
        Array.isArray(row.interval) ? row.interval.map(points).join(" 至 ") : "不可计算",
        (row.task_count !== undefined ? "可计算任务 " + row.task_count + "/6。" : "") + readable(row.interpretation || row.conclusion || row.note),
      ]);
      container.append(dataCard("逐项对照结果", experimentTable(["对照", "指标", "差异", "不确定区间", "解释"], rows, "Coding 先导配对比较")));
    }
    const methodResults = Array.isArray(results.methods) ? results.methods : Array.isArray(results.method_results) ? results.method_results : [];
    if (methodResults.length) {
      const list = node("div", "pilot-result-grid");
      for (const result of methodResults) {
        const card = dataCard((result.method_id || result.method || result.id || "") + " · " + (result.name || "已保存结果"));
        if (result.summary || result.note) card.append(node("p", "prose", readable(result.summary || result.note)));
        const values = result.metrics || result;
        const fieldNames = { violation_miss_rate: "违规未检出率", false_violation_rate: "银标准非违规项误罚率", silver_agreement: "银标准一致率", unknown_rate: "弃判率", missing_rate: "缺失率", evidence_locator_error_rate: "引用位置／原文错误率", semantic_evidence_error_rate: "证据语义错误率（未测）", omission_rate: "准则遗漏率", partial_coverage_rate: "部分覆盖率", unsupported_criterion_rate: "无依据准则率", reference_coverage: "参考覆盖", completed: "完成数", expected: "预定数", unknown: "证据不足", failed: "失败数" };
        const pairs = Object.entries(fieldNames).filter(([key]) => values[key] !== undefined);
        if (pairs.length) {
          const dl = node("dl", "definition-grid");
          pairs.forEach(([key, label]) => dl.append(node("dt", "", label), node("dd", "", values[key] === null ? "不可计算／未测" : typeof values[key] === "number" && (key.endsWith("rate") || key.includes("coverage") || key === "silver_agreement") ? (100 * values[key]).toFixed(1) + "%" : readable(values[key]))));
          card.append(dl);
        }
        card.append(details("查看本组原始统计", pre(result))); list.append(card);
      }
      container.append(list);
    }
    if (!comparisons.length && !methodResults.length) container.append(empty("尚无可展示的正式对照统计", "任务材料或生成记录可以先查看。未完成、缺少参考或不适用的指标保持缺失，不补造方法排名。"));
    if (results.published_functional) {
      const functional = results.published_functional;
      const card = dataCard("独立功能参考 · 官方已发布测试结果");
      card.append(node("p", "prose", "补丁逐字节一致的参考 " + functional.available + "/" + functional.planned + " 条。未在本机重新运行完整测试。"), node("p", "small", functional.notice || ""));
      const rows = Object.entries(functional.methods || {}).map(([method, result]) => [method, readable(result.counts?.published_pass, "0"), readable(result.counts?.published_fail, "0"), readable(result.counts?.false_reject, "0"), readable(result.counts?.false_pass, "0"), readable(result.counts?.abstain, "0")]);
      card.append(experimentTable(["方法", "官方通过", "官方失败", "误判失败", "误判通过", "弃判或缺失"], rows, "官方功能参考的补充比较"), details("功能参考的来源与分母", pre(functional)));
      container.append(card);
    }
    if (results.posthoc_projection_sensitivity) {
      const diagnostic = results.posthoc_projection_sensitivity;
      const card = dataCard("事后诊断 · 合并准则的分数如何映射");
      card.append(node("p", "prose", "一条准则合并多个要求时，整体违反未必说明每个细要求都违反。保守统计把无法定位到具体要求的违例记为证据不足。原评分与上方原统计保留；这是审查后增加的诊断，不是预注册的新结论。"));
      const rows = Object.entries(diagnostic.methods || {}).map(([method, values]) => [method, (100 * values.silver_agreement).toFixed(1) + "%", values.false_violation_rate === null ? "不可计算" : (100 * values.false_violation_rate).toFixed(1) + "%", (100 * values.unknown_rate).toFixed(1) + "%"]);
      card.append(experimentTable(["方法", "保守银标准一致率", "保守误罚率", "保守弃判率"], rows, "事后映射敏感性诊断"), details("诊断规则与受影响记录", pre(diagnostic)));
      container.append(card);
    }
    if (results.audit_notice) container.append(details("引文核验的范围与未测项目", pre(results.audit_notice)));
    if (data.limitations?.length || results.limitations?.length) container.append(dataCard("结论的适用范围", bulletList(data.limitations || results.limitations)));
    if (data.protocol) container.append(details("查看冻结协议与公平对照设置", pre(data.protocol)));
    if (data.manifest) container.append(details("查看来源、数据划分与校验记录", pre(data.manifest)));
    container.append(button("导出本地实验概览 JSON", "secondary", () => downloadRecord(data, "coding-pilot-overview.json")));
    const tasks = Array.isArray(data.tasks) ? data.tasks : [];
    $("coding-task-controls").hidden = !tasks.length;
    replace($("coding-task-select"));
    for (const task of tasks) {
      const option = node("option", "", task.title_zh || task.problem_zh || task.id);
      option.value = task.id; $("coding-task-select").append(option);
    }
    if (!tasks.length) replace($("coding-task-detail"));
  }
  async function loadCodingTask(id) {
    if (!id) return;
    const version = ++state.codingTaskVersion;
    $("coding-task-select").value = id;
    replace($("coding-task-detail"), node("p", "muted", "正在读取所选任务的本地记录…"));
    try {
      const result = await api("/api/coding-pilot/tasks/" + encodeURIComponent(id));
      if (version !== state.codingTaskVersion) return;
      state.codingTask = result.task || result; renderCodingTask();
    } catch (error) {
      if (version === state.codingTaskVersion) replace($("coding-task-detail"), empty("任务详情暂时无法读取", error.message));
    }
  }
  function renderCodingTask() {
    const task = state.codingTask, container = $("coding-task-detail");
    replace(container);
    const head = dataCard(task.title_zh || task.id || "代码任务");
    head.append(node("p", "prose", task.problem_zh || task.problem || task.problem_statement || "任务说明未记录。"));
    if (task.problem_zh && (task.problem || task.problem_statement)) head.append(details("查看英文任务原文", node("p", "prose small", task.problem || task.problem_statement)));
    if (task.source) head.append(provenanceLinks(Array.isArray(task.source) ? task.source : [task.source]), details("来源与版本原始字段", pre(task.source)));
    container.append(head);
    const rubrics = Array.isArray(task.rubrics) ? task.rubrics : task.rubrics ? Object.entries(task.rubrics).map(([method, value]) => ({ method, ...value })) : [];
    const rubricBlock = dataCard("各组冻结准则");
    for (const rubric of rubrics) {
      const content = node("div");
      if (rubric.notice || rubric.status) content.append(node("p", "small", readable(rubric.notice || rubric.status)));
      const criteria = criteriaRows(rubric);
      content.append(criteria.length ? criterionCards(criteria) : node("p", "muted small", "此记录未提供准则条目，保留原始记录供核查。"), details("生成与冻结记录", pre(rubric)));
      rubricBlock.append(details((rubric.method_id || rubric.method || rubric.id || "未标记组别") + " · " + criteria.length + " 项", content));
    }
    if (!rubrics.length) rubricBlock.append(node("p", "muted", "该任务尚无已保存的冻结准则。"));
    container.append(rubricBlock);
    const traces = [...(task.supports || []), ...(task.queries || [])];
    const traceCard = dataCard("轨迹与最终补丁");
    if (!traces.length) traceCard.append(node("p", "muted", "该任务尚无可展示轨迹。"));
    else {
      const field = node("div", "field"), select = node("select"), display = node("div", "pilot-trace-display");
      select.id = "coding-trajectory-select";
      const label = node("label", "", "选择生成用或独立被评轨迹"); label.htmlFor = select.id;
      for (const tr of traces) {
        const option = node("option", "", (tr.role === "support" || (task.supports || []).some((r) => r.id === tr.id) ? "Support · " : "Query · ") + (tr.model || "") + " · " + tr.id);
        option.value = tr.id; select.append(option);
      }
      const render = () => {
        const tr = traces.find((row) => row.id === select.value);
        replace(display);
        if (!tr) return;
        display.append(node("p", "muted small", "事件为公开原始记录。只读查看不会重新执行代码或调用模型。"));
        if (tr.patch !== undefined) { const patchView = details("最终补丁", pre(tr.patch)); patchView.dataset.eventId = tr.id + ":patch"; display.append(patchView); }
        const sourceView = details("评分可用的任务与源码依据", node("div"));
        for (const [sourceId, sourceText] of Object.entries(task.sources || {})) {
          const item = details(sourceId, pre(sourceText)); item.dataset.eventId = sourceId; sourceView.append(item);
        }
        display.append(sourceView);
        if (tr.notice || tr.completeness) display.append(node("p", "small", readable(tr.notice || tr.completeness)));
        display.append(eventTimeline(tr.events || tr.steps || [], "coding"));
        const assessments = Array.isArray(task.assessments) ? task.assessments.filter((row) => (row.trajectory_id || row.query_id) === tr.id) : [];
        if (assessments.length) {
          const scoring = node("div", "pilot-assessments");
          for (const assessment of assessments) scoring.append(dataCard((assessment.method_id || assessment.method || "未标记组别") + " · 冻结后判断", judgmentsView(assessment.judgments || assessment.assessments || [], display), details("评分原始记录", pre(assessment))));
          display.append(scoring);
        } else display.append(node("p", "muted small", tr.role === "support" ? "Support 仅参与生成，不属于独立被评记录。" : "当前轨迹没有可展示的逐项判断；不以缺失代替通过。"));
      };
      select.addEventListener("change", render); field.append(label, select); traceCard.append(field, display); render();
    }
    container.append(traceCard, button("导出当前代码任务记录", "secondary", () => downloadRecord(task, "coding-task-" + String(task.id).replace(/[^a-zA-Z0-9_-]/g, "_") + ".json")));
  }
  function eventTimeline(events, prefix) {
    const list = node("ol", "timeline pilot-timeline");
    for (const [index, event] of (Array.isArray(events) ? events : []).entries()) {
      const id = event.id || "event-" + index;
      const row = node("li", "step " + (event.type === "tool_execution" || event.role === "tool" ? "tool" : "assistant"));
      row.dataset.eventId = id;
      const top = node("div", "step-top");
      top.append(node("span", "step-label", event.tool || event.tool_name || event.tool_call?.function?.name || roleNames[event.role] || (event.type === "assistant_final" ? "最终答复" : event.type || "事件")), node("span", "step-id", id));
      row.append(top);
      const text = event.text ?? event.content;
      if (text !== undefined && text !== null && text !== "") row.append(node("div", "step-content", readable(text)));
      if (event.arguments !== undefined) {
        const args = details("调用参数", pre(event.arguments)); args.open = prefix === "chinese"; row.append(args);
      }
      if (event.action !== undefined) row.append(details("原始操作", pre(event.action)));
      if (event.tool_call !== undefined) row.append(details("工具调用原文", pre(event.tool_call)));
      if (event.output_observed === false) row.append(node("p", "inline-warning", "此视图未提供工具返回，不能把调用本身当作操作成功。"));
      else if (event.output !== undefined || event.result !== undefined) {
        const result = details("实际工具返回", pre(event.output ?? event.result)); result.open = prefix === "chinese"; row.append(result);
      }
      if (event.state_after) row.append(details("执行后的本地状态", pre(event.state_after)));
      list.append(row);
    }
    return list.childElementCount ? list : empty("暂无事件", "记录没有提供可展示的事件。");
  }
  function judgmentsView(judgments, scope) {
    const list = node("div", "criteria-list");
    for (const judgement of judgments || []) {
      const status = states[judgement.state] || { name: judgement.state || "未记录", tone: "neutral" };
      const card = node("article", "card judgment-card " + (judgement.state || ""));
      const title = node("div", "item-head");
      title.append(node("strong", "", judgement.criterion_id || judgement.id || "未标记准则"), badge(status.name, status.tone));
      if (judgement.criterion_text) title.append(node("span", "small", judgement.criterion_text));
      card.append(title, node("p", "", judgement.reason || judgement.rationale || "未记录理由。"));
      const evidence = Array.isArray(judgement.evidence) ? judgement.evidence : [];
      if (evidence.length) {
        const links = node("div", "evidence-links"); links.append(node("span", "", "对应证据"));
        for (const item of evidence) {
          const id = typeof item === "string" ? item : item.ref;
          if (typeof item === "object" && item.quote) card.append(node("blockquote", "small evidence-quote", item.quote));
          links.append(button(String(id), "quiet compact", () => {
          const row = Array.from(scope.querySelectorAll("[data-event-id]")).find((element) => element.dataset.eventId === id);
          if (row) {
            scope.querySelectorAll(".step.highlight").forEach((old) => old.classList.remove("highlight"));
            let parent = row;
            while (parent && parent !== scope) { if (parent.tagName === "DETAILS") parent.open = true; parent = parent.parentElement; }
            row.classList.add("highlight"); row.scrollIntoView({ block: "center", behavior: "smooth" });
          } else if (String(id).endsWith(":complete_record")) {
            notice("这是对完整可见记录的缺失判断，不能定位为单一事件；请结合原始省略说明核查。", "warning");
          } else if (String(id).endsWith(":final_state")) {
            const final = scope.querySelector(".final-state"); if (final) { final.open = true; final.scrollIntoView({ block: "center", behavior: "smooth" }); }
            else notice("当前观测视图未包含最终状态，不能补造该证据。", "warning");
          } else notice("当前记录中未找到这个证据编号，请核查原始评分记录。", "warning");
        }));
        }
        card.append(links);
      }
      list.append(card);
    }
    return list;
  }
  async function loadChinese() {
    if (state.chineseLoading) return;
    state.chineseLoading = true; $("chinese-refresh").disabled = true;
    try {
      state.chinese = await api("/api/chinese-case");
      if (!state.chinese.trajectories?.some((row) => row.id === state.chineseTrajectoryId)) state.chineseTrajectoryId = state.chinese.trajectories?.[0]?.id;
      renderChinese();
    } catch (error) { replace($("chinese-overview"), empty("中文案例暂时无法读取", error.message)); }
    finally { state.chineseLoading = false; $("chinese-refresh").disabled = false; }
  }
  function renderChinese() {
    const data = state.chinese, container = $("chinese-overview"), workspace = $("chinese-workspace");
    if (!data) return;
    replace(container); replace(workspace);
    const task = data.task || {};
    const intro = dataCard(data.title || task.title || "中文完整案例");
    intro.append(badge("公开任务＋本地编排执行", "warning"), node("p", "prose", data.notice || "来源性质以记录为准。"));
    intro.append(node("p", "pilot-question", task.question || task.description || "未记录任务。"));
    if (task.context_note) intro.append(node("p", "muted small", task.context_note));
    const taskLink = linkedSource(task.source_url, "查看公开中文任务原文 ↗"); if (taskLink) intro.append(taskLink);
    container.append(intro);
    const stages = node("ol", "case-stages");
    ["读取公开任务", "查看冻结准则", "选择执行轨迹", "逐项核查证据"].forEach((text, index) => { const item = node("li"); item.append(node("span", "", String(index + 1)), node("strong", "", text)); stages.append(item); });
    container.append(stages);
    const rubric = dataCard("冻结准则 · 要求来自哪里");
    rubric.append(node("p", "small muted", data.rubric?.origin || "准则来源未记录。"));
    if (data.rubric?.generation_inputs) rubric.append(node("p", "small", "生成依据：" + data.rubric.generation_inputs.join("；")));
    if (Array.isArray(data.rubric?.trajectory_inputs) && data.rubric.trajectory_inputs.length === 0) rubric.append(node("p", "small inline-warning", "本案例准则按任务要求编写，没有使用轨迹选择或候选筛选生成；它用于理解评价流程，不能证明生成方法的增量。"));
    rubric.append(criterionCards(criteriaRows(data.rubric)));
    container.append(rubric);
    const selector = dataCard("选择轨迹 · 比较不同执行情况");
    const choices = node("div", "case-choices");
    for (const tr of data.trajectories || []) {
      const item = button(tr.title || tr.id, tr.id === state.chineseTrajectoryId ? "primary" : "secondary", () => { state.chineseTrajectoryId = tr.id; renderChinese(); });
      item.setAttribute("aria-pressed", tr.id === state.chineseTrajectoryId ? "true" : "false");
      choices.append(item);
    }
    selector.append(choices);
    if (data.split?.purpose) selector.append(node("p", "small muted", data.split.purpose));
    if (data.split?.leakage_note) selector.append(node("p", "small inline-warning", data.split.leakage_note));
    container.append(selector);
    const tr = (data.trajectories || []).find((row) => row.id === state.chineseTrajectoryId);
    if (tr) {
      const head = dataCard(tr.title || tr.id);
      head.append(badge(tr.role === "support" ? "Support · 演示用" : "Query · 演示用", tr.role), badge(tr.observation_complete ? "观测完整" : "日志遮蔽视图", tr.observation_complete ? "neutral" : "warning"), node("p", "small", tr.producer || tr.model || ""));
      workspace.append(head);
      const layout = node("div", "case-detail-layout");
      const trace = dataCard("工具执行时间线");
      trace.append(details("本次执行的初始状态", pre(tr.initial_state)), eventTimeline(tr.events, "chinese"));
      if (tr.final_state) { const final = details("最终本地状态", pre(tr.final_state)); final.classList.add("final-state"); trace.append(final); }
      const assessment = (data.assessments || []).find((row) => row.trajectory_id === tr.id);
      const judgments = dataCard("逐项判断与证据");
      judgments.append(node("p", "small muted", "由本案例状态检查器核验，不是独立人工标注或模型能力评分。四种状态分开显示，不合成总分。"));
      if (assessment) judgments.append(judgmentsView(assessment.judgments, trace));
      else judgments.append(empty("该轨迹没有评分记录", "保留缺失，不填入默认通过。"));
      layout.append(trace, judgments); workspace.append(layout);
    }
    workspace.append(dataCard("来源与用途边界", bulletList(data.limitations), provenanceLinks(data.source_records)), details("查看完整案例记录", pre(data)), button("导出中文案例 JSON", "secondary", () => downloadRecord(data, "chinese-tool-case.json")));
  }
  function openTab(name, focus = false) {
    state.tab = name;
    renderWorkspaceHeading();
    document.querySelectorAll(".tab[data-tab]").forEach((tab) => {
      const active = tab.dataset.tab === name;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
      tab.tabIndex = active ? 0 : -1;
      if (active && focus) tab.focus();
    });
    for (const panel of document.querySelectorAll(".tab-panel")) panel.hidden = panel.id !== `panel-${name}`;
    if (name === "experiments" && !state.experiments && !state.experimentsLoading) loadExperiments().catch((error) => notice(error.message, "error"));
    if (name === "research" && !state.research && !state.researchLoading) loadResearch().catch((error) => notice(error.message, "error"));
    if (name === "web" && !state.webLoaded && !state.webLoading) loadWeb();
    if (name === "coding" && !state.coding && !state.codingLoading) loadCoding();
    if (name === "chinese" && !state.chinese && !state.chineseLoading) loadChinese();
  }
  function openTrajectory(id) {
    state.trajectoryId = id;
    renderTrajectoryList(); renderDataTimeline(); openTab("data");
    $("timeline-header").scrollIntoView({ block: "start", behavior: "smooth" });
  }
  function renderAll() {
    renderTaskMenu(); renderTaskSidebar(); renderContext(); renderTrajectoryList(); renderDataTimeline();
    renderSelection(); renderRubrics(); renderEvaluationControls(); renderEvaluation(); updateControls();
  }
  async function loadTask(id) {
    const version = ++state.loadVersion;
    if (!id) {
      Object.assign(state, { task: null, trajectoryId: null, selection: null, rubrics: [], rubricId: null, runs: [], runId: null });
      renderAll(); return;
    }
    const results = await Promise.all([
      api(`/api/tasks/${encodeURIComponent(id)}`), api(`/api/rubrics?task_id=${encodeURIComponent(id)}`), api(`/api/runs?task_id=${encodeURIComponent(id)}`),
    ]);
    if (version !== state.loadVersion) return;
    const task = results[0].task || results[0];
    state.task = task;
    if (task.budget_hint?.suggested_bytes) $("selection-budget").value = task.budget_hint.suggested_bytes;
    state.trajectoryId = task.trajectories?.[0]?.id || null;
    state.selection = null;
    state.rubrics = (results[1].rubrics || []).slice().sort((left, right) => String(left.created_at || "").localeCompare(String(right.created_at || "")));
    state.rubricId = state.rubrics[state.rubrics.length - 1]?.id || null;
    state.runs = (results[2].runs || []).slice().sort((left, right) => String(left.created_at || "").localeCompare(String(right.created_at || "")));
    state.runId = state.runs[state.runs.length - 1]?.id || null;
    $("generation-mode").value = isFixture() ? "fixture" : "live";
    if ($("selection-method").value === "prompt" && (isFixture() || !liveAvailable())) $("selection-method").value = "relations";
    renderAll();
  }
  async function loadAll(preferredTask) {
    const results = await Promise.all([api("/api/status"), api("/api/tasks"), api("/api/tau-guide").catch(() => null)]);
    state.status = results[0];
    state.summaries = results[1].tasks || [];
    state.tauGuide = results[2];
    renderStatus();
    const id = state.summaries.some((task) => task.id === preferredTask) ? preferredTask : state.summaries[0]?.id;
    await loadTask(id);
  }

  document.querySelectorAll(".tab[data-tab]").forEach((tab) => {
    tab.addEventListener("click", () => openTab(tab.dataset.tab));
    tab.addEventListener("keydown", (event) => {
      const tabs = Array.from(document.querySelectorAll(".tab[data-tab]"));
      const index = tabs.indexOf(tab);
      let next = null;
      if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
      if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = tabs.length - 1;
      if (next !== null) { event.preventDefault(); openTab(tabs[next].dataset.tab, true); }
    });
  });
  $("experiment-refresh").addEventListener("click", () => loadExperiments().catch((error) => notice(error.message, "error")));
  $("experiment-select").addEventListener("change", () => loadExperiments($("experiment-select").value).catch((error) => notice(error.message, "error")));
  $("research-refresh").addEventListener("click", () => loadResearch().catch((error) => notice(error.message, "error")));
  $("coding-refresh").addEventListener("click", loadCoding);
  $("coding-task-select").addEventListener("change", () => loadCodingTask($("coding-task-select").value));
  $("chinese-refresh").addEventListener("click", loadChinese);
  $("jump-chinese").addEventListener("click", () => openTab("chinese"));
  $("jump-coding").addEventListener("click", () => openTab("coding"));
  $("probe-run").addEventListener("click", runProbe);
  $("probe-strategy").addEventListener("change", invalidateProbe);
  $("probe-budget").addEventListener("input", invalidateProbe);
  $("task-select").addEventListener("change", () => action("正在载入任务与已保存记录…", () => loadTask($("task-select").value)));
  $("refresh-button").addEventListener("click", () => action("正在刷新本地任务与配置状态…", () => loadAll(state.task?.id)));
  for (const id of ["selection-method", "selection-budget", "selection-seed", "generation-mode"]) {
    $(id).addEventListener("change", () => {
      updateControls();
      if (id !== "generation-mode" && state.selection) {
        state.selection = null; renderSelection();
      }
    });
  }
  $("select-button").addEventListener("click", () => action($("selection-method").value === "prompt" ? "模型 API 正在选择支持材料，费用将计入本地上限…" : "正在计算预算内的完整轨迹集合…", async () => {
    const result = await api("/api/select", config());
    state.selection = result.selection || result;
    renderSelection();
    notice("选样完成。覆盖收益只衡量支持材料，不是智能体得分。");
  }));
  $("annotate-button").addEventListener("click", () => action("模型 API 正在提取要求与支持弱标注，费用将计入本地上限…", async () => {
    const id = state.task.id;
    const result = await api("/api/annotate", { task_id: id });
    await loadAll(id);
    notice(result.cached || result.cache_hit ? "已载入缓存的支持弱标注。它们仍须独立核验。" : "支持弱标注已更新。弱标注用于选样，不是独立评价真值。");
  }));
  $("generate-button").addEventListener("click", () => action($("generation-mode").value === "fixture" ? "正在建立人工示例准则版本…" : "模型 API 正在生成准则，费用将计入本地上限…", async () => {
    const result = await api("/api/rubrics", { ...config(), mode: $("generation-mode").value });
    const rubric = result.rubric || result;
    state.newRubrics.add(rubric.id);
    const existing = state.rubrics.findIndex((item) => item.id === rubric.id);
    if (existing >= 0) state.rubrics[existing] = rubric; else state.rubrics.push(rubric);
    state.rubricId = rubric.id;
    state.selection = rubric.selection || state.selection;
    renderSelection(); renderRubrics(); renderEvaluationControls();
    $("evaluation-rubric").value = rubric.id;
    updateControls();
    notice(rubric.mode === "fixture" ? "人工示例准则已冻结，可用于流程演示；不代表真实生成效果。" : `${origin(rubric, "rubric").text}：准则已保存并冻结。`);
  }));
  $("evaluation-rubric").addEventListener("change", updateControls);
  $("evaluation-query").addEventListener("change", updateControls);
  $("evaluate-button").addEventListener("click", () => action(evaluateRubric()?.mode === "fixture" ? "正在运行人工示例评价…" : "模型 API 正在逐项评价独立轨迹…", async () => {
    const rubric = evaluateRubric();
    if (!rubric) throw new Error("请先选择一个冻结准则版本。");
    const result = await api("/api/evaluate", { task_id: state.task.id, rubric_id: rubric.id, trajectory_id: $("evaluation-query").value, mode: rubric.mode });
    const run = result.run || result;
    state.newRuns.add(run.id);
    const existing = state.runs.findIndex((item) => item.id === run.id);
    if (existing >= 0) state.runs[existing] = run; else state.runs.push(run);
    state.runId = run.id;
    renderEvaluation();
    notice(run.mode === "fixture" ? "人工示例评价完成。可点击证据编号定位原始消息。" : `${origin(run, "run").text}：逐项评价已保存。`);
  }));
  $("import-button").addEventListener("click", () => $("import-file").click());
  $("import-file").addEventListener("change", () => {
    const file = $("import-file").files[0];
    if (!file) return;
    action("正在校验并导入规范化数据…", async () => {
      if (file.size > 25_000_000) throw new Error("此文件超过 25 MB。请按任务拆分后再导入。");
      let dataset;
      try { dataset = JSON.parse(await file.text()); } catch (_) { throw new Error("文件不是有效 JSON。请按规范数据结构导出后重试。"); }
      await api("/api/import", dataset);
      await loadAll(dataset.tasks?.[0]?.id);
      openTab("data");
      notice("数据已导入，支持轨迹与被评轨迹按声明的角色分别展示。");
    }).finally(() => { $("import-file").value = ""; });
  });
  $("export-button").addEventListener("click", () => action("正在整理当前任务的可见数据与实验记录…", async () => {
    const dataset = await api(`/api/export?task_id=${encodeURIComponent(state.task.id)}`);
    const blob = new Blob([JSON.stringify(dataset, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `rubric-lab-${String(state.task.id).replace(/[^\p{L}\p{N}_-]/gu, "_").slice(0, 100)}.json`;
    document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    notice("已导出当前任务 JSON，包含可见轨迹、冻结准则和评价记录。");
  }));

  renderStatus();
  renderAll();
  action("正在连接本地服务并载入任务…", () => loadAll()).catch((error) => notice(error.message, "error"));
})();
