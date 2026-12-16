import { $ } from "../../shared/dom.js";
import { isEligibleForPlan, signStartPending, signedClash } from "../list/state-filters.js";
import { S } from "../shell/state-store.js";
import { esc, toTs } from "../shell/state-time.js";
/* 规则已选与计划在跑时「加进计划」的视图拼装（纯 DOM 字符串，不发请求）。 */
import { RUNNING_STATUSES } from "./state-task.js";
import { clashWithPicked, pickedById } from "./state-auto-join.js";

export function rulePickedRow(item) {
  return pickedById(S.autoJoin).get(String(item && item.id)) || null;
}

export function ruleCardClass(item) {
  return rulePickedRow(item) ? " is-rule-picked" : "";
}

/* 第二层右侧：规则已选标签与「撤掉」 */
export function ruleTagHtml(item) {
  const row = rulePickedRow(item);
  if (!row) return "";
  const enter = String(row.enter_text || "");
  /* 决策 014 按钮主次：破坏性动作「撤掉」用砖红文字按钮 */
  return '<span class="aj-tag">规则已选' + (enter ? " · " + esc(enter) + " 进计划" : "") + "</span>"
    + '<button class="btn btn-text bad btn-mini aj-unpick" type="button" data-act="aj-unpick"'
    + ' data-id="' + esc(String(row.id)) + '">撤掉</button>';
}

/* 计划里还没结束、且与这一场举办时间重叠的场次 */
function planTaskOverlap(item) {
  if (!S.busy || !S.plan.id) return null;
  const start = toTs(item.act_start);
  const end = toTs(item.act_end);
  if (!start || !end) return null;
  let hit = null;
  S.plan.tasks.forEach((task) => {
    if (hit || RUNNING_STATUSES.indexOf(String(task.status)) < 0) return;
    if (String(task.activity_id) === String(item.id)) return;
    const other = S.byId.get(String(task.activity_id)) || task;
    const s = toTs(other.act_start);
    const e = toTs(other.act_end);
    if (s && e && start < e && s < end) hit = other;
  });
  return hit;
}

/* 计划在跑时能「加进计划」：可报、不在草稿与规则已选里、不与已报名/计划场次/规则已选重叠 */
export function appendEligible(item) {
  if (!S.busy || !S.plan.id || S.stopping) return false;
  if (["ready", "running"].indexOf(String(S.plan.status)) < 0) return false;
  if (!isEligibleForPlan(item) || item.signed || S.selected.has(String(item.id))) return false;
  if (rulePickedRow(item) || signedClash(item) || signStartPending(item)) return false;
  let inPlan = false;
  S.plan.tasks.forEach((task) => {
    if (String(task.activity_id) === String(item.id)) inPlan = true;
  });
  if (inPlan) return false;
  if (planTaskOverlap(item) || clashWithPicked(item, S.autoJoin)) return false;
  return true;
}

/* 第二层右侧：计划在跑时的「加进计划」 */
export function appendButtonHtml(item) {
  if (!appendEligible(item)) return "";
  const id = String(item.id);
  const pending = String((S.autoJoin || {}).appendPendingId || "") === id;
  return '<button class="btn btn-line btn-mini aj-append" type="button" data-append-plan="' + esc(id) + '"'
    + (pending ? " disabled" : "") + ">" + (pending ? "正在加入…" : "加进计划") + "</button>";
}

/* 第四层：与计划里场次重叠的提醒；与规则已选撞时间时由用户选报哪场 */
export function ruleLayer4Html(item) {
  /* 被规则场次顶掉勾选的那张卡：优先写「已按规则报」。规则任务本身也在计划里，
   * 先判重叠会把它遮成「和计划重叠」，用户就看不出规则已经报了这场 */
  const replaced = ((S.autoJoin || {}).ruleReplaced || {})[String(item.id)];
  if (replaced && !S.selected.has(String(item.id))) {
    return '<div class="note-b">已按规则报「' + esc(String(replaced.name || replaced.ruleId || "这一场")) + "」</div>";
  }
  const overlap = planTaskOverlap(item);
  if (overlap) {
    return '<div class="note-w">与计划里的「' + esc(String(overlap.name || "这一场")) + "」时间重叠</div>";
  }
  const row = clashWithPicked(item, S.autoJoin);
  if (!row) return "";
  const id = String(item.id);
  const asked = S.selected.has(id) || String((S.autoJoin || {}).clashAskId || "") === id;
  if (!asked) return "";
  /* 不选会怎样要写明（决策 019 的 2026-12-05 修订）：时刻取规则那一行的进计划时刻，
   * 没有就退回「到点」，别让用户猜 */
  const enter = String(row.enter_text || "");
  const fallback = enter ? "不选的话，" + enter + " 按规则报它" : "不选的话，到点按规则报它";
  return '<div class="note-w aj-clash" role="alert">和规则已选的「' + esc(String(row.name || row.id))
    + '」撞时间，报哪个？<span class="aj-ask"><small>' + esc(fallback) + '</small>'
    + '<button class="btn btn-line btn-mini" type="button" data-aj-clash="mine"'
    + ' data-id="' + esc(id) + '" data-rule-id="' + esc(String(row.id)) + '">报这场</button>'
    + '<button class="btn btn-line btn-mini" type="button" data-aj-clash="rule"'
    + ' data-id="' + esc(id) + '">报规则那场</button></span></div>';
}

/* 计划栏的「规则已选 N 场 · 到点自动报」一块 */
export function paintPickedBlock() {
  const box = $("#aj-picked");
  if (!box) return;
  const rows = S.autoJoin && Array.isArray(S.autoJoin.picked) ? S.autoJoin.picked : [];
  if (!rows.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  box.hidden = false;
  box.innerHTML = '<header><b>规则已选 ' + rows.length + ' 场 · 到点自动报</b>'
    + "<small>开放前 10 分钟进计划</small></header><ul>"
    + rows.map((row) => {
      const when = String(row.open_text || "") + (row.open_text ? " 开放" : "");
      const enter = row.enter_text ? " · " + esc(String(row.enter_text)) + " 进计划" : "";
      return '<li><span class="aj-name">' + esc(String(row.name || row.id)) + "</span>"
        + '<span class="aj-when">' + esc(when) + enter + "</span>"
        + '<span class="aj-tag">规则已选 · ' + esc(String(row.type || "其他")) + "</span>"
        + '<button class="btn btn-text bad btn-mini" type="button" data-act="aj-unpick"'
        + ' data-id="' + esc(String(row.id)) + '">撤掉</button>'
        + (row.last_error ? '<small class="aj-err">' + esc(String(row.last_error)) + "</small>" : "")
        + "</li>";
    }).join("") + "</ul>";
}
