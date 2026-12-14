/* 仅测试环境加载的 pywebview 替身（QA 服务注入，生产页面原样加载）。
 *
 * 约束：
 * - 方法名与载荷字段先对照生产 Api（local/app.py）与页面消费点；
 * - 未实现的方法直接抛错，绝不提供「万能成功桩」；
 * - 不发任何学校 / GitHub 请求，不保存真实会话，只在内存里记录调用；
 * - QA 通过 window.__QA_STATE 在场景中途切换行为，通过 window.__QA_EMIT 推事件。
 *
 * @author Env0i
 */
(function () {
  "use strict";

  const scenario = String(window.__QA_SCENARIO || "valid");
  const calls = (window.__QA_CALLS = []);
  const state = (window.__QA_STATE = window.__QA_STATE || {});

  const DEFAULTS = {
    valid: { check: "valid", list: "ok", start: "accept" },
    unlogged: { check: "none", list: "empty", start: "reject" },
    checking: { check: "slow", list: "slow", start: "accept" },
    unknown: { check: "unknown", list: "fail", start: "reject" },
    empty: { check: "valid", list: "empty", start: "accept" },
    list_fail: { check: "valid", list: "fail", start: "accept" },
    /* 没登录/登录失效 + 列表失败：空态标题必须走各自分支（tick.js listErrorCopy）；
     * start 语义跟随同类——未登录/失效都不放行开始 */
    list_fail_unlogged: { check: "none", list: "fail", start: "reject" },
    /* 用户图2 的会话形状：拒绝过本版条款（横幅）+ 未登录——顶栏宽度守护用 */
    unlogged_declined: { check: "none", list: "empty", start: "reject", termsMode: "declined" },
    list_fail_expired: { check: "expired", list: "fail", start: "reject" },
    component: { check: "valid", list: "component", start: "reject" },
    demo: { check: "valid", list: "ok", start: "accept", demo: true },
    skipped: { check: "valid", list: "ok", start: "accept" },
    reconcile_hang: { check: "valid", list: "ok", start: "hang" },
    reconcile_lost: { check: "valid", list: "ok", start: "pending" },
    legacy_session: { check: "valid_no_estimate", list: "ok", start: "accept" },
    login_ok: { check: "valid", list: "ok", start: "accept", loginDone: true, loginOk: true },
    /* 条款门（§5.1）的四种真实形状：后端缺字段 / 未同意 / 已拒绝本版 /
     * 拒绝的是旧版（版本更新后要重新门禁）。默认场景给「已同意本版」，
     * 否则每条场景都会被条款门禁停用，断言全部跑偏。 */
    terms_absent: { check: "valid", list: "ok", start: "accept", termsMode: "absent" },
    terms_unaccepted: { check: "valid", list: "ok", start: "accept", termsMode: "unaccepted" },
    terms_declined: { check: "valid", list: "ok", start: "accept", termsMode: "declined" },
    terms_declined_old: { check: "valid", list: "ok", start: "accept", termsMode: "declined_old" },
    terms_mismatch: { check: "valid", list: "ok", start: "accept", termsMode: "mismatch" },
  }[scenario] || { check: "valid", list: "ok", start: "accept" };

  ["check", "list", "start", "demo", "planId", "busy", "termsMode"].forEach((key) => {
    if (state[key] === undefined && DEFAULTS[key] !== undefined) state[key] = DEFAULTS[key];
  });
  if (state.planId === undefined) state.planId = "qa-plan";
  if (state.busy === undefined) state.busy = false;
  /* 计划接纳代次（P1）：生产 Api 每次最终接纳新计划递增；qa-plan 视为第二次
   * 接纳（代次 2），旧计划 qa-plan-old 携带代次 1。 */
  if (state.planGen === undefined) state.planGen = 2;

  /* ---------------------------------------------------------- 条款门 */
  /* bootstrap.terms 与 Api.accept_terms 的形状对照 local/app.py 与
   * local/ui/controllers/terms.js。默认「已同意本版」：老场景原本没有 terms，
   * 前端 markTermsUnknown 后登录/列表/开始全被停用，断言只会假失败；缺字段
   * 是真实缺陷形状，所以由 termsMode=absent 显式制造，而不是当作默认。 */
  const TERMS_VERSION = "2026-12-14-r9";
  const TERMS_DECLINED_OLD = "2026-10-05-r1";
  /* 随包 LICENSE 原文（与仓库根 LICENSE 逐字一致）：生产 Api.get_license_text
   * 从安装目录读，QA 离线所以内嵌同文。state.licenseFail=true 注入失败。 */
  const MIT_LICENSE_TEXT = [
    "MIT License",
    "",
    "Copyright (c) 2026 Author",
    "",
    "Permission is hereby granted, free of charge, to any person obtaining a copy",
    "of this software and associated documentation files (the \"Software\"), to deal",
    "in the Software without restriction, including without limitation the rights",
    "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell",
    "copies of the Software, and to permit persons to whom the Software is",
    "furnished to do so, subject to the following conditions:",
    "",
    "The above copyright notice and this permission notice shall be included in all",
    "copies or substantial portions of the Software.",
    "",
    "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR",
    "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,",
    "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE",
    "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER",
    "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,",
    "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE",
    "SOFTWARE.",
  ].join("\n");
  if (state.termsMode === undefined) state.termsMode = "accepted";

  function termsInfo() {
    const mode = String(state.termsMode || "accepted");
    /* 后端缺 terms 字段：前端必须 fail closed（未知态），不得当未同意放行 */
    if (mode === "absent") return null;
    /* 后端自报版本与内嵌全文不同：前端要在发请求前就拒绝，否则旧副本
     * 能替新后端「同意当前版」（acceptTerms 的 documentVersion 门） */
    if (mode === "mismatch") {
      return { version: "2026-99-99-r9", accepted_version: "", accepted_at: "" };
    }
    if (mode === "accepted") {
      return { version: TERMS_VERSION, accepted_version: TERMS_VERSION,
               accepted_at: "2026-10-30 09:00:00" };
    }
    return { version: TERMS_VERSION, accepted_version: "", accepted_at: "" };
  }

  function prefsInfo() {
    /* 必须与 state/store.js 的 TOUR_VERSION 一致，否则首次引导会盖住所有开始计划的 QA 场景 */
    const prefs = { welcome_seen: true, tour_version: 3,
                    retry_policy: { retry_for_s: 120, max_attempts: 0 } };
    /* save_prefs 落在 state.savedPrefs：生产 get_prefs 把 ui.json 整份偏好
     * 原样回放进 bootstrap.prefs，filter（q/status/time/sort/checkin/checkout
     * 六键）也必须透传，否则「保存 → F5 → 恢复」整环在浏览器级断链。 */
    if (state.savedPrefs && state.savedPrefs.filter) {
      prefs.filter = state.savedPrefs.filter;
    }
    /* 拒绝过的版本存在 prefs 里：ingestTerms 只在它等于当前版本时恢复
     * declined（=不重弹）；旧版号则重新门禁（版本更新后必须再同意） */
    if (state.termsMode === "declined") prefs.terms_declined_version = TERMS_VERSION;
    if (state.termsMode === "declined_old") prefs.terms_declined_version = TERMS_DECLINED_OLD;
    return prefs;
  }

  /* 独立北京时间（决策 012）：固定权威 epoch + 页面单调经过时长。
   * 字段形状与生产 BusinessClock.snapshot() 相同：epoch_s 只对应 tick_s，
   * sampled_tick_s 是快照生成时刻，age_s = sampled - tick。
   * 绝不每次用 Date.now 造新 epoch——那会把「旧采样/旧代次/过期」都伪装成
   * 新鲜授时，掩盖真实缺陷。
   * 可注入项：state.clockEpochS（权威基准）、state.clockAgeS（授时年龄）、
   * state.clockUncertaintyS（采样时误差）、state.clockUnavailable（失去授时）、
    * state.clockInitialUnavailable（首校时未完成）、clockSyncStatus（同步阶段）。
   * age>900 由桥按生产规则收成 unavailable。 */
  const QA_EPOCH_S = 1793016000;          /* 2026-10-26 20:00:00 +08:00 */
  const perfNowMs = () => (typeof performance !== "undefined"
    && typeof performance.now === "function")
    ? performance.now() : Date.now();
  const QA_TICK_BASE_S = 1000;                        /* 桥装载时单调 tick 基准 */
  if (state.clockGen === undefined) state.clockGen = 1;
  if (state.clockRound === undefined) state.clockRound = 1;

  function qaTickS() {
    /* 单调读数：tick = 1000 + performance.now()/1000，与生产 GetTickCount64
     * 语义同形（只前进，不随墙钟跳变）。 */
    return 1000 + perfNowMs() / 1000;
  }

  function clockEpochS() {
    const value = Number(state.clockEpochS);
    return Number.isFinite(value) ? value : QA_EPOCH_S;
  }

  /* 业务当前时刻：固定基准 + 桥装载后的单调经过时长。 */
  function clockNowS() {
    return clockEpochS() + (qaTickS() - QA_TICK_BASE_S);
  }

  function clockAgeS() {
    const injected = Number(state.clockAgeS);
    if (Number.isFinite(injected)) return Math.max(0, injected);
    return Math.max(0, qaTickS() - QA_TICK_BASE_S);
  }

  function clockSnapshot(generation) {
    const gen = Number(generation || state.clockGen || 1);
    const sampleTick = qaTickS();
    const age = clockAgeS();
    const fail = state.clockUnavailable === true || state.clockInitialUnavailable === true;
    const syncStatus = state.clockSyncStatus || (state.clockInitialUnavailable === true
      ? "syncing" : (fail ? "failed" : "succeeded"));
    if (fail || age > 900) {
      return { schema: 1, owner_id: "qa-clock", generation: gen,
               state: "unavailable", sync_status: syncStatus, sync_round: state.clockRound,
               epoch_s: null, tick_s: null, sampled_tick_s: null,
               uncertainty_s: 0.0,
               source: state.demo ? "演示时间（离线，非真实授时）" : "qa-ntp",
               age_s: fail ? null : age,
               reason: state.clockInitialUnavailable ? "正在获取北京时间（QA 注入）"
                 : fail ? "暂时无法获取北京时间（QA 注入）"
                 : "锚点超过 900 秒未重校" };
    }
    const stateName = age > 300 ? "holdover" : "ready";
    /* 采样时误差可注入：生产快照的 uncertainty_s 已包含到采样点的漂移，
     * 夹具不得再用「不含 age 的弱化数值」掩盖 UI 重复累计。 */
    const injectedUncertainty = Number(state.clockUncertaintyS);
    const uncertainty = Number.isFinite(injectedUncertainty)
      ? Math.max(0, injectedUncertainty)
      : (0.2 + 100e-6 * age);
    return { schema: 1, owner_id: "qa-clock", generation: gen,
             state: stateName, sync_status: syncStatus, sync_round: state.clockRound,
             /* epoch 与 tick 是同一授时锚点；sampled 只表示文档生成时刻 */
             epoch_s: clockNowS() - age, tick_s: sampleTick - age,
             sampled_tick_s: sampleTick,
             uncertainty_s: uncertainty,
             source: state.demo ? "演示时间（离线，非真实授时）" : "qa-ntp",
             age_s: age,
             reason: stateName === "holdover"
               ? "沿用上次校时（" + Math.round(age) + " 秒未重校）"
               : "北京时间已同步" };
  }

  function planAnnotated(payload) {
    /* 生产 Api 的内部桥接事件统一携带接纳代次：桥必须复刻，否则会掩盖
     * 「旧计划事件不得改写当前计划」的真实归属行为。 */
    return Object.assign({}, payload, { plan_generation: Number(state.planGen) || 1 });
  }

  function record(name, args) {
    calls.push({ name: name, args: args || [], at: Date.now() });
  }

  function pad(n) {
    return String(n).padStart(2, "0");
  }

  /* 学校时间固定按 UTC+8 文本生成：页面按同一口径解析，换本机时区也不漂。
   * 活动时刻基于桥的业务时钟（固定权威 epoch），不随沙箱 Date.now 位移——
   * OS 墙钟注入 ±8h/±30 天时，活动列表仍锚定同一份北京时间。 */
  function schoolText(offsetSec) {
    const d = new Date((clockNowS() + (offsetSec || 0)) * 1000 + 8 * 3600 * 1000);
    return d.getUTCFullYear() + "-" + pad(d.getUTCMonth() + 1) + "-" + pad(d.getUTCDate())
      + " " + pad(d.getUTCHours()) + ":" + pad(d.getUTCMinutes()) + ":" + pad(d.getUTCSeconds());
  }

  function item(id, name, openOffset, endOffset, place, extra) {
    return Object.assign({
      id: id,
      name: name,
      sign_start: schoolText(openOffset),
      sign_end: schoolText(endOffset),
      act_start: schoolText(openOffset + 86400),
      act_end: schoolText(openOffset + 86400 + 7200),
      place: place,
      signed: false,
      checkin_required: true,
      checkout_required: false,
      /* 与 list --json 同形（R2）：报后能不能取消 / 能不能报，三态，默认不知道 */
      cancel_allowed: null,
      can_sign: null,
    }, extra || {});
  }

  const LONG_PLACE = "目标学校教学实训楼A区四层实训中心A401多功能报告厅（入场请从东门刷校园卡，经连廊上四层，报告厅在最里侧）";

  /* 列表行：state.cancelAllowed = { <活动id>: true|false|null } 让 QA 给某一场指定 cancel_allowed，
   * state.canSign 同理；取消成功后 state.cancelledIds 里的场次变成未报名（生产是后端缓存置假）。 */
  function items() {
    const cancelled = state.cancelledIds || [];
    return rawItems().map(function (row) {
      const out = Object.assign({}, row);
      const allow = state.cancelAllowed || {};
      const sign = state.canSign || {};
      if (Object.prototype.hasOwnProperty.call(allow, row.id)) out.cancel_allowed = allow[row.id];
      if (Object.prototype.hasOwnProperty.call(sign, row.id)) out.can_sign = sign[row.id];
      if (cancelled.indexOf(row.id) >= 0) out.signed = false;
      return out;
    });
  }

  function rawItems() {
    return [
      item("a-future", "人工智能前沿讲座", 5400, 9000, "学术报告厅 A101"),
      item("a-open", "校园歌手大赛决赛", -120, 7200, LONG_PLACE, { checkin_required: false }),
      /* 已报名活动占用的举办时段是真实冲突基线：它的举办时间必须在过去，
       * 不能和待选活动重叠，否则每个「选一场」场景都会被正确的冲突门禁拦住。 */
      item("a-signed", "志愿服务分享会", -3600, 7200, "青年之家",
           { signed: true, act_start: schoolText(-2 * 86400),
             act_end: schoolText(-2 * 86400 + 7200) }),
      item("a-closed", "已截止的历史活动", -86400, -7200, "老图书馆"),
      /* 学校确实没给开放时间：与「本机暂时没有可信现在」是两种不同情况 */
      { id: "a-nosign", name: "开放时间未公布", sign_start: "", sign_end: "",
        act_start: schoolText(3 * 86400), act_end: schoolText(3 * 86400 + 7200),
        place: "学生活动中心", signed: false,
        checkin_required: true, checkout_required: false,
        cancel_allowed: null, can_sign: null },
      item("a-long", "2026年秋季学期大学生创新创业训练计划项目立项申报宣讲暨优秀项目经验分享交流会（第二场）",
           86400, 90000, "线上会议"),
      item("a-same-1", "同名活动", 7200, 10800, "体育馆"),
      item("a-same-2", "同名活动", 10800, 14400, "体育场"),
    ];
  }

  function loginInfo() {
    if (state.demo) {
      /* 生产 demo 的 session_present 是 null：桥必须复刻，否则会掩盖真实缺陷 */
      return { hours_left: null, session_present: null, estimated_expires_at: null,
               saved_at: null };
    }
    const mode = state.check;
    if (mode === "none") {
      return { hours_left: null, session_present: false, estimated_expires_at: null, saved_at: null };
    }
    if (mode === "expired") {
      return { hours_left: 0, session_present: true, estimated_expires_at: null, saved_at: null };
    }
    if (mode === "unknown") {
      return { hours_left: null, session_present: true, estimated_expires_at: null, saved_at: null };
    }
    if (mode === "valid_no_estimate") {
      /* 旧 saved_at 时代登录：学校校验有效但没有任何估算锚点——
       * 界面必须显示有效且不编造「约剩 N 小时」。 */
      return { hours_left: null, session_present: true, estimated_expires_at: null, saved_at: null };
    }
    return { hours_left: 5.5, session_present: true, estimated_expires_at: null, saved_at: null };
  }

  function clockPayload() {
    if (state.check === "unknown") {
      return { source: "http_date", state: "unknown", offset_s: null,
               uncertainty_s: null, rtt_s: null, checked_at: Math.floor(Date.now() / 1000) };
    }
    return { source: "http_date", state: "ok", offset_s: 0, uncertainty_s: 1.2,
             rtt_s: 0.2, checked_at: Math.floor(Date.now() / 1000) };
  }

  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  /* 生产 check 事件带上次校验时刻（app._last_check_fields）：胶囊写「HH:MM 校验」，不写剩余时间。
   * 失败的几种也带（结论归 expired / unknown），与后端同形。固定文本只供显示，不参与任何计时。 */
  const QA_LAST_CHECK_AT = "2026-11-03 14:20:03";

  function checkPayload(rid, mode) {
    if (mode === "none") {
      return { ok: false, result: "none", session_present: false, hours_left: null,
               last_check_at: QA_LAST_CHECK_AT, last_check_state: "unknown",
               request_id: rid, text: "本机还没有登录" };
    }
    if (mode === "expired") {
      return { ok: false, result: "expired", session_present: true, hours_left: 0,
               last_check_at: QA_LAST_CHECK_AT, last_check_state: "expired",
               request_id: rid, text: "登录态已过期（4001）" };
    }
    if (mode === "unknown") {
      return { ok: false, result: "unknown", session_present: true, hours_left: null,
               last_check_at: QA_LAST_CHECK_AT, last_check_state: "unknown",
               request_id: rid, text: "接口异常：URLError" };
    }
    return { ok: true, result: "valid", session_present: true,
             hours_left: mode === "valid_no_estimate" ? null : 5.5,
             estimated_expires_at: null, saved_at: null,
             last_check_at: QA_LAST_CHECK_AT, last_check_state: "valid",
             request_id: rid, clock: clockPayload() };
  }

  /* 生产 Api.check 只负责排队并立即回执，真实结论走 window.onBackend.check。
   * 桥必须同样分两步，否则界面会把「回执」当成终态而永远停在检查中。 */
  function check(rid) {
    record("check", [rid]);
    if (state.check === "hang") {
      return Promise.resolve({ ok: true, queued: true, request_id: rid });
    }
    if (state.nextCheckSkipped === true) {
      /* 已推过终态但后端仍在 finally 的 owner：真实 Api.check 会回
       * skipped + 原 request_id，若原操作刚好结束还会把终态一起带回来。 */
      state.nextCheckSkipped = false;
      const answer = { ok: true, queued: true, skipped: "已在检查登录态",
                       request_id: state.skipCheckId || "qa-old-check" };
      if (state.skipCheckResult) answer.result = state.skipCheckResult;
      return Promise.resolve(answer);
    }
    if (state.delayCheckMs) {
      /* 旧轮 ack 延迟回来：用于证明它不会收口后来的新一轮 */
      const wait = state.delayCheckMs;
      state.delayCheckMs = 0;
      return delay(wait).then(() => ({ ok: true, queued: true, request_id: rid }));
    }
    const mode = state.check;
    setTimeout(() => {
      window.onBackend.check(checkPayload(rid, mode));
    }, mode === "slow" ? 1200 : 60);
    return Promise.resolve({ ok: true, queued: true, request_id: rid });
  }

  function listPayload(rid, mode) {
    if (mode === "empty") return { ok: true, request_id: rid, items: [] };
    if (mode === "fail") {
      return { ok: false, request_id: rid, text: "接口异常：URLError", runtime_error: null };
    }
    if (mode === "component") {
      return { ok: false, request_id: rid, text: "程序组件缺失",
               runtime_error: "worker_missing" };
    }
    return { ok: true, request_id: rid, items: items() };
  }

  function listActivities(rid) {
    record("list_activities", [rid]);
    if (state.list === "hang") {
      return Promise.resolve({ ok: true, queued: true, request_id: rid });
    }
    if (state.nextListSkipped === true) {
      state.nextListSkipped = false;
      const answer = { ok: true, queued: true, skipped: "已经在拉活动列表",
                       request_id: state.skipListId || "qa-old-list" };
      if (state.skipListResult) answer.result = state.skipListResult;
      return Promise.resolve(answer);
    }
    if (state.delayListMs) {
      const wait = state.delayListMs;
      state.delayListMs = 0;
      return delay(wait).then(() => ({ ok: true, queued: true, request_id: rid }));
    }
    const mode = state.list;
    setTimeout(() => {
      window.onBackend.activities(listPayload(rid, mode));
    }, mode === "slow" ? 1200 : 60);
    return Promise.resolve({ ok: true, queued: true, request_id: rid });
  }

  function startPlan(payload, headed, policy, rid) {
    record("start_plan", [payload, headed, policy, rid]);
    const mode = state.start;
    if (mode === "hang") return new Promise(() => {});
    if (mode === "pending") {
      return Promise.resolve({ ok: true, queued: true, pending: true, request_id: rid });
    }
    if (mode === "reject") {
      return Promise.resolve({ ok: false, text: "已经有一个计划在运行，先停止或等它结束",
                               request_id: rid });
    }
    const ack = { ok: true, queued: true, plan_id: state.planId,
                  plan_generation: Number(state.planGen) || 1, request_id: rid };
    if (state.earlyTerminalBeforeAck) {
      /* 终态早于 ack：先推 plan/task/plan_done（已完成），延迟再回执 ack——
       * 用于证明 startPlan 的迟到 ack 不得把已结束计划重新置忙（P1）。 */
      state.earlyTerminalBeforeAck = false;
      setTimeout(() => {
        window.onBackend.plan(planAnnotated({ plan_id: state.planId,
                                              status: "running", tasks: [] }));
        window.onBackend.task(planAnnotated({
          plan_id: state.planId, task_id: "t1", activity_id: "a-future",
          name: "人工智能前沿讲座", status: "success", stop_reason: "success",
          attempts: 1 }));
        window.onBackend.plan_done(planAnnotated({ plan_id: state.planId,
                                                   status: "completed",
                                                   summary: { total: 1,
                                                              counts: { success: 1 } } }));
      }, 30);
      return delay(state.earlyAckDelayMs || 500).then(() => ack);
    }
    if (state.earlyEventsBeforeAck) {
      /* 合法新计划的事件可能早于 start_plan 的 ack（协调器在另一线程 emit）：
       * 先推计划/任务事件，延迟再回执 ack，用于证明 ack 不清已收任务。 */
      state.earlyEventsBeforeAck = false;
      setTimeout(() => {
        window.onBackend.plan(planAnnotated({ plan_id: state.planId, status: "running",
                                              tasks: [] }));
        window.onBackend.task(planAnnotated({
          plan_id: state.planId, task_id: "t1", activity_id: "a-future",
          name: "人工智能前沿讲座", status: "submitting", attempts: 2 }));
      }, 30);
      return delay(state.earlyAckDelayMs || 400).then(() => ack);
    }
    setTimeout(() => {
      window.onBackend.plan(planAnnotated({ plan_id: state.planId,
                                            status: "running", tasks: [] }));
    }, 60);
    return Promise.resolve(ack);
  }

  function startRequestState(rid) {
    record("start_request_state", [rid]);
    const mode = state.start;
    if (mode === "hang" || state.queryHang === true) return new Promise(() => {});
    if (state.queryState === "rejected") {
      return Promise.resolve({ ok: false, state: "rejected", request_id: rid,
                               text: "本机拒绝：已有计划在运行" });
    }
    if (state.queryState === "finished") {
      return Promise.resolve({
        ok: true, state: "accepted", plan_id: state.planId, request_id: rid,
        plan_generation: Number(state.planGen) || 1,
        running: false, finished: true,
        snapshot: { status: "completed", summary: { total: 1, counts: { success: 1 } },
                    tasks: [{ task_id: "t1", activity_id: "a-future", name: "人工智能前沿讲座",
                              status: "success", stop_reason: "success", attempts: 1 }] },
      });
    }
    if (mode === "pending" || state.queryState === "pending") {
      return Promise.resolve({ ok: true, state: "pending", request_id: rid });
    }
    return Promise.resolve({ ok: true, state: "accepted", plan_id: state.planId,
                             plan_generation: Number(state.planGen) || 1,
                             running: true, request_id: rid });
  }

  function stopPlan(planId) {
    record("stop_plan", [planId]);
    state.busy = false;
    setTimeout(() => {
      window.onBackend.plan_done(planAnnotated({ plan_id: planId, status: "stopped",
                                                 summary: { total: 0, counts: { canceled: 0 } } }));
    }, 40);
    return Promise.resolve({ ok: true, text: "已停止计划" });
  }

  /* 旧计划 qa-plan-old（代次 1）迟到的三类事件：生产 Api 不会转发它们，
   * 这里直接注入 onBackend 是在检验 UI 层的归属路由——B（代次 2）运行中或
   * 已结束时都不得被改写。request_id 来自真实调用参数（qa-plan-old 的对账）。 */
  function injectStalePlanEvents() {
    const old = "qa-plan-old";
    window.onBackend.plan({ plan_id: old, plan_generation: 1, request_id: "rid-old",
                            status: "running", tasks: [] });
    window.onBackend.task({ plan_id: old, plan_generation: 1, request_id: "rid-old",
                            task_id: "t-old", activity_id: "a-signed",
                            name: "志愿服务分享会", status: "success",
                            stop_reason: "success", attempts: 1 });
    window.onBackend.plan_done({ plan_id: old, plan_generation: 1, request_id: "rid-old",
                                 status: "completed",
                                 summary: { total: 1, counts: { success: 1 } } });
  }

  function savePrefs(prefs) {
    record("save_prefs", [prefs]);
    if (state.prefsBusy === true) {
      return Promise.resolve({ ok: false, error: "prefs_busy", text: "设置暂未保存，另一个窗口正在保存数据。" });
    }
    state.savedPrefs = Object.assign({}, state.savedPrefs || {}, prefs);
    return Promise.resolve({ ok: true });
  }

  const methods = {
    front_ready: () => { record("front_ready", []); return Promise.resolve({ ok: true }); },
    bootstrap: () => {
      record("bootstrap", []);
      const info = {
        version: "1.1.1",
        prefs: prefsInfo(),
        login: loginInfo(),
        lifecycle: null,
        busy: !!state.busy,
        demo: !!state.demo,
        update_check: null,
        business_clock: clockSnapshot(1),
      };
      /* absent 模式刻意不写 terms 键：那是 bootstrap 缺字段的真实形状 */
      const terms = termsInfo();
      if (terms) info.terms = terms;
      if (window.__QA_HELP) info.help = window.__QA_HELP;
      /* 数据准备注入点：给 F5 恢复场景提供计划快照，仍然走真实 boot() 路径 */
      if (window.__QA_PLAN) {
        info.plan = window.__QA_PLAN;
        info.busy = ["ready", "running"].indexOf(String(window.__QA_PLAN.status || "")) >= 0;
      }
      return Promise.resolve(info);
    },
    check: check,
    list_activities: listActivities,
    /* 决策 019：自动加入（QA 只回空状态；场景要预置时改 window.__QA_STATE.autoJoin） */
    auto_join_state: () => {
      record("auto_join_state", []);
      const st = state.autoJoin || {};
      return Promise.resolve(Object.assign({ ok: true, demo: false, missing: [], feishu: false,
        today: 0, paused: false, picked: [], notices: [],
        settings: { enabled: false, types: [], skip_no_cancel: true, daily_limit: 0,
                    min_points: 0, confirmed_at: "" } }, st));
    },
    set_auto_join: (settings) => {
      record("set_auto_join", [settings]);
      state.autoJoin = Object.assign({}, state.autoJoin || {}, { settings: settings || {} });
      return methods.auto_join_state();
    },
    auto_join_editing: (on) => { record("auto_join_editing", [on]); return Promise.resolve({ ok: true }); },
    auto_join_unpick: (activityId) => { record("auto_join_unpick", [activityId]); return Promise.resolve({ ok: true }); },
    /* 决策 021：自动启动与「没跑完的计划」提醒。QA 默认给关闭态、空提醒；
     * 场景要预置时改 window.__QA_STATE.autostart / .unfinishedPlan。 */
    autostart_state: () => {
      record("autostart_state", []);
      const st = state.autostart || {};
      return Promise.resolve(Object.assign({ enabled: false, status: "off", mode: "standalone",
        feishu: false }, st));
    },
    set_autostart: (on, confirmed) => {
      record("set_autostart", [!!on, !!confirmed]);
      const st = state.autostart || {};
      if (on && !st.enabled && !confirmed) return Promise.resolve({ need_confirm: true });
      state.autostart = Object.assign({}, st, { enabled: !!on, status: on ? "ok" : "off" });
      return Promise.resolve({ ok: true, state: state.autostart });
    },
    fix_autostart_entry: () => {
      record("fix_autostart_entry", []);
      state.autostart = Object.assign({}, state.autostart || {}, { enabled: true, status: "ok" });
      return Promise.resolve({ ok: true, state: state.autostart });
    },
    unfinished_plan_notice: () => {
      record("unfinished_plan_notice", []);
      const rows = Array.isArray(state.unfinishedPlan) ? state.unfinishedPlan : [];
      return Promise.resolve({ rows: rows, count: rows.length, text: rows.length ? "上次的报名计划没跑完。" : "" });
    },
    dismiss_unfinished_plan: () => {
      record("dismiss_unfinished_plan", []);
      state.unfinishedPlan = [];
      return Promise.resolve({ cleared: true });
    },
    append_to_plan: (activityId) => { record("append_to_plan", [activityId]); return Promise.resolve({ ok: true }); },
    /* 一次追加多场：默认全部加进；QA 用 window.__QA_STATE 的 appendMany 改成
     * { added: [...], skipped: [{id, error, text}] } 看逐场结果与草稿里的原因行。 */
    append_many_to_plan: (activityIds) => {
      const ids = Array.isArray(activityIds) ? activityIds.map(String) : [];
      record("append_many_to_plan", [ids]);
      const answer = state.appendMany;
      if (answer && typeof answer === "object") {
        return Promise.resolve({ ok: true, added: (answer.added || []).map(String), skipped: answer.skipped || [] });
      }
      return Promise.resolve({ ok: true, added: ids, skipped: [] });
    },
    start_plan: startPlan,
    start_request_state: startRequestState,
    stop_plan: stopPlan,
    cancel_task: (taskId) => { record("cancel_task", [taskId]); return Promise.resolve({ ok: true }); },
    /* 生产 Api.cancel_signup(activity_id) 的回执：{ok, kind, reason?, message?}，
     * kind 取 cancelled / refused / unknown / precheck_failed / busy。默认回 cancelled。
     * QA 用 window.__QA_STATE 改：cancel = 对象（原样当回执，如 {ok:false,kind:"refused",
     * message:"…"}）或 "hang"（永不返回，看「正在取消…」）；cancelDelayMs = 回执延迟；
     * cancelEmit = true 时 cancelled 之后像生产一样推一次 activities（request_id 为空，
     * 被取消的场次变未报名）。 */
    cancel_signup: (activityId) => {
      record("cancel_signup", [activityId]);
      const mode = state.cancel;
      if (mode === "hang") return new Promise(() => {});
      const answer = (mode && typeof mode === "object")
        ? Object.assign({}, mode) : { ok: true, kind: "cancelled" };
      const finish = () => {
        if (answer.kind === "cancelled" && state.cancelEmit === true) {
          state.cancelledIds = (state.cancelledIds || []).concat([String(activityId)]);
          setTimeout(() => {
            window.onBackend.activities({ ok: true, request_id: "", items: items() });
          }, 0);
        }
        return answer;
      };
      const wait = Number(state.cancelDelayMs) || 0;
      return wait > 0 ? delay(wait).then(finish) : Promise.resolve(finish());
    },
    save_prefs: savePrefs,
    /* 飞书提醒（S7）：保存只回写 feishu_webhook 一个键，测试消息走同一条 webhook 通道。
     * QA 不连外网，回执按生产成功形状给；window.__QA_STATE.feishu 可换成失败回执。 */
    save_feishu_webhook: (url) => {
      const answer = state.feishu && typeof state.feishu === "object"
        ? Object.assign({}, state.feishu) : { ok: true };
      const saved = String(url || "").trim();
      return Promise.resolve(Object.assign({ url: saved, text: saved ? "已保存，飞书提醒会发到这个群。"
        : "地址已清空，不再发飞书提醒。" }, answer));
    },
    test_feishu_webhook: (url) => {
      const answer = state.feishu && typeof state.feishu === "object"
        ? Object.assign({}, state.feishu) : { ok: true };
      return Promise.resolve(Object.assign({ text: "测试消息已发出，去群里看看。" }, answer));
    },
    /* 生产 Api.accept_terms(document_version) 的回执形状：前端要求
     * version/accepted_version/accepted_at 三项齐全且 accepted_version===version
     * 才解锁，缺一项就只提示、不改状态——所以桥必须给出完整回执。 */
    accept_terms: (documentVersion) => {
      const doc = String(documentVersion || "");
      record("accept_terms", [doc]);
      if (doc !== TERMS_VERSION) {
        return Promise.resolve({ ok: false, error: "terms_version_mismatch",
                                 text: "本份条款与程序要求的版本不一致。" });
      }
      state.termsMode = "accepted";
      return Promise.resolve({ ok: true, terms: termsInfo() });
    },
    /* 生产 Api.get_license_text 的镜像：成功回包内嵌 MIT 全文；
     * state.licenseFail=true 时回人话失败（不抛异常，与生产失败形状一致），
     * QA 通过 window.__QA_CALLS 断言「一次激活恰一次调用」。 */
    get_license_text: () => {
      record("get_license_text", []);
      if (state.licenseFail === true) {
        return Promise.resolve({ ok: false,
                                 text: "没有找到随包的 LICENSE 文件（安装目录、程序目录与仓库根都没有）。请重新下载完整版本，或到仓库首页查看 MIT 许可证全文。" });
      }
      return Promise.resolve({ ok: true, text: MIT_LICENSE_TEXT });
    },
    login: () => {
      record("login", []);
      if (state.loginDone === true) {
        /* 生产 Api.login 只回执「已排队」；真实结论走 done 事件（kind=login）。
         * state.loginOk/loginReason 控制成功或失败，loginDelayMs 控制耗时。 */
        const ok = state.loginOk !== false;
        const reason = String(state.loginReason || "");
        setTimeout(() => {
          window.onBackend.done({ kind: "login", ok: ok, reason: reason });
        }, Number(state.loginDelayMs) > 0 ? Number(state.loginDelayMs) : 80);
      }
      return Promise.resolve({ ok: true, queued: true });
    },
    open_data: () => { record("open_data", []); return Promise.resolve({ ok: true }); },
    window_visibility: () => { record("window_visibility", []); return Promise.resolve({ hidden: false }); },
    /* 这些是生产 UI 的本机操作桥：QA 不打开文件选择框、不启动下载或关窗，
     * 但必须返回真实调用方能消费的最小回执，否则拆分后的页面一点击就抛
     * no_such_method，场景连到业务断言之前就失真。 */
    download_advanced_feature: (key) => {
      record("download_advanced_feature", [key]);
      return Promise.resolve({ ok: true, queued: true });
    },
    cancel_advanced_feature_download: (key) => {
      record("cancel_advanced_feature_download", [key]);
      return Promise.resolve({ ok: true, text: "已取消下载。" });
    },
    /* settings-gap B2：已装好但没启用的组件点「启用」。QA 不改任何偏好，只回最小回执。 */
    enable_advanced_feature: (key) => {
      record("enable_advanced_feature", [key]);
      return Promise.resolve({ ok: true, feature: String(key || ""), enabled: true });
    },
    /* settings-gap B3：组件位置只给电脑端。QA 不暴露真实路径，short 用示意形式，path 恒为空串。 */
    advanced_component_location: (key) => {
      record("advanced_component_location", [key]);
      return Promise.resolve({ ok: true, path: "", short: "\u2026\\advanced\\" + String(key || ""), exists: false });
    },
    open_advanced_component_dir: (key) => {
      record("open_advanced_component_dir", [key]);
      return Promise.resolve({ ok: true, opened: "component" });
    },
    inspect_advanced_component: (key, path) => {
      record("inspect_advanced_component", [key, path]);
      return Promise.resolve({ ok: false, text: "QA 场景不读取本机组件文件。" });
    },
    pick_advanced_component: (key) => {
      record("pick_advanced_component", [key]);
      return Promise.resolve({ ok: true, canceled: true, text: "已取消选择。" });
    },
    request_window_close: (action) => {
      record("request_window_close", [action]);
      return Promise.resolve({ ok: true, action: String(action || "") });
    },
    /* 生产 Api.ask_window_close：推 window_close_ask 事件让界面出三选，回执带同一份判定依据。
     * state.trayOk / phoneRunning / phoneLive 控制「隐藏到后台」能不能用。 */
    ask_window_close: () => {
      record("ask_window_close", []);
      const payload = { plan_running: !!state.busy, default_action: "ask",
                        tray_ok: state.trayOk !== false, phone_running: !!state.phoneRunning,
                        phone_live: !!state.phoneLive };
      setTimeout(() => window.onBackend.window_close_ask(payload), 0);
      return Promise.resolve(Object.assign({ ok: true }, payload));
    },
    /* 生产 Api.withdraw_terms：计划在跑就拒绝（plan_running）；否则清空同意版本，回执带撤回时刻 */
    withdraw_terms: () => {
      record("withdraw_terms", []);
      if (state.busy) {
        return Promise.resolve({ ok: false, error: "plan_running",
                                 text: "报名计划正在运行，结束后再撤回。" });
      }
      state.termsMode = "unaccepted";
      return Promise.resolve({ ok: true, terms: Object.assign(termsInfo(),
        { withdrawn_at: "2026-11-03 10:00:00" }) });
    },
    /* 生产 Api.relogin_*（设计 9.3）：QA 不连学校，只回执「已开始」；进度由场景自己发 phone_relogin 事件。
     * state.reloginRefuse 为字符串时按该错误码拒绝（例如 plan_late）。 */
    relogin_begin: (username, password, save) => {
      /* 账号密码不进调用记录：QA 证据里不留输入值，只留有没有带、保不保存 */
      record("relogin_begin", [username ? "typed" : "saved", !!save]);
      if (state.reloginRefuse) {
        return Promise.resolve({ ok: false, error: String(state.reloginRefuse),
                                 text: "QA：按场景拒绝这次重新登录。" });
      }
      return Promise.resolve({ ok: true, flow_id: "qa-flow-1", mode: state.reloginMode || "manual" });
    },
    relogin_submit: (flowId, challengeId, code) => {
      record("relogin_submit", [flowId, challengeId, code ? "code" : ""]);
      return Promise.resolve({ ok: true, accepted: true });
    },
    relogin_cancel: (flowId) => {
      record("relogin_cancel", [flowId]);
      return Promise.resolve({ ok: true });
    },
    relogin_auto_once: () => {
      record("relogin_auto_once", []);
      if (state.reloginRefuse) {
        return Promise.resolve({ ok: false, error: String(state.reloginRefuse),
                                 text: "QA：按场景拒绝这次重新登录。" });
      }
      return Promise.resolve({ ok: true, flow_id: "qa-flow-auto", mode: "auto" });
    },
    set_phone_access_preferences: (channel) => {
      record("set_phone_access_preferences", [channel]);
      return Promise.resolve({ ok: true, preferred_channel: String(channel || "") });
    },
    /* 本机快照读取（生产 Api.clock_snapshot 同名）：UI 每 10 秒轮询、
     * visibility 恢复与 business_clock 事件后都会调它；不实现会被
     * pollClockNow 的 catch 判成「暂时无法读取时间状态」。 */
    clock_snapshot: () => {
      record("clock_snapshot", []);
      return Promise.resolve(clockSnapshot(state.clockGen));
    },
    sync_clock: (rid) => {
      record("sync_clock", [rid]);
      state.clockRound += 1;
      state.clockSyncStatus = "syncing";
      return delay(120).then(() => {
        const failed = state.clockSyncFails || state.clockUnavailable || state.clockInitialUnavailable;
        const gen = Number(state.clockGen || 1) + (failed ? 0 : 1);
        state.clockGen = gen;
        state.clockSyncStatus = failed ? "failed" : "succeeded";
        if (window.onBackend && window.onBackend.business_clock) {
          window.onBackend.business_clock(clockSnapshot(gen));
        }
        return { ok: true, queued: true, request_id: rid };
      });
    },
    open_latest_release: () => { record("open_latest_release", []); return Promise.resolve({ ok: true }); },
    schedule_cached: () => {
      record("schedule_cached", []);
      return Promise.resolve({ ok: false, error: "unconfigured", configured: false,
        text: "这个版本没带学校课表的地址，课表和撞课提示都用不了；报名不受影响。" });
    },
    schedule_query: (weeks) => {
      record("schedule_query", [weeks || []]);
      return Promise.resolve({ ok: false, error: "unconfigured", configured: false,
        text: "这个版本没带学校课表的地址，课表和撞课提示都用不了；报名不受影响。" });
    },
    check_update: (rid) => {
      record("check_update", [rid]);
      setTimeout(() => {
        /* checked_at 与生产 _result（update_check.py:110）同为 ISO 串，且走桥内
         * 权威业务时刻 clockNowS：给 epoch 秒会被前端 Date.parse 判 NaN，
         * 「检查时间」行被隐藏（B11 验收发现的替身失真）。 */
        window.onBackend.update({ request_id: rid, state: "current",
                                  current_version: "1.1.1", latest_version: "1.1.1", url: "",
                                  checked_at: new Date(clockNowS() * 1000).toISOString() });
      }, 120);
      return Promise.resolve({ ok: true, queued: true, request_id: rid });
    },
  };

  const api = new Proxy(methods, {
    get(target, prop) {
      if (typeof prop !== "string") return target[prop];
      if (prop in target) return target[prop];
      throw new Error("runtime_bridge: 未实现的方法 " + prop);
    },
  });

  window.pywebview = { api: api };
  window.__QA_EMIT = (kind, payload) => window.onBackend[kind](payload);
  window.__QA_EMIT_STALE = injectStalePlanEvents;
  /* 防止开两份（GL01）：照生产 Api._on_second_open 的顺序推 second_open 与运行记录，
   * 供截图出「工具已经开着」横幅。at 是权威业务秒；失去授时时给 null，与后端同口径。
   * 页面还没有 second_open 处理函数时只推运行记录，不抛错。 */
  window.__QA_SECOND_OPEN = () => {
    const down = state.clockUnavailable === true || state.clockInitialUnavailable === true;
    const payload = { at: down ? null : clockNowS() };
    const backend = window.onBackend || {};
    if (typeof backend.second_open === "function") backend.second_open(payload);
    if (typeof backend.log === "function") backend.log("又打开了一次，已切回这个窗口");
    return payload;
  };
  /* 权威业务时刻（秒）：QA 断言用它对照 DOM 时钟，不硬编码具体日期。
   * Date.now 被注入 ±8h/±30 天时它不受影响（只走 performance 单调外推）。 */
  window.__QA_CLOCK_NOW = clockNowS;
  window.__QA_CLOCK_STATE = () => clockSnapshot(state.clockGen);
  window.__QA_CALLS = calls;
  window.__QA_STATE = state;
  document.dispatchEvent(new Event("pywebviewready"));
})();
