import { $ } from "../../shared/dom.js";
import { businessNowMs } from "../clock/state.js";
import { draftPicks, groupSelected, selectedItems, validateSelection } from "../list/state-filters.js";
import { activityTimeText, modeOf } from "../list/state-labels.js";
import { S } from "../shell/state-store.js";
import { esc, hmsDay, toTs } from "../shell/state-time.js";
import { termsUpdateMode } from "../terms/view.js";

/* 计划栏草稿段的视图：地点开关、检查条、还差一步、票区与门禁推导。 */

import { termsLocked } from "../terms/state.js";
import { resultMode } from "./state-board.js";
import { preStartWarnings } from "./state-draft.js";
import { unresolvedSelectedPickedClashes } from "./state-auto-join.js";

/* 表格地点展开/收起：只改当前控件与 aria-expanded，不重绘整块，
 * 键盘焦点不会丢，也不会因此触发勾选或开始计划。 */
export function togglePlace(el) {
  if (!el || !el.getAttribute) return;
  const open = el.getAttribute("aria-expanded") === "true";
  el.setAttribute("aria-expanded", open ? "false" : "true");
  if (el.classList) el.classList.toggle("is-open", !open);
}

export function paintChecks() {
  const box = $("#plan-checks");
  const warns = preStartWarnings();
  S.preWarnCount = warns.length;
  paintPrewarn(warns);
  paintPrewarnJump(warns.length);
  if (S.busy) {
    box.innerHTML = "";
    return;
  }
  /* 有提醒时底栏只摆跳转按钮（原型 pw-jump），检查小签让位；没提醒才照旧摆小签 */
  box.hidden = warns.length > 0;
  box.innerHTML = planCheckList(warns.length).map((c) => '<span class="chk" data-tone="' + (c.ok ? "ok" : "no")
    + '"><i aria-hidden="true">' + (c.ok ? "✓" : "!") + "</i>" + esc(c.text) + "</span>").join("");
}

/* 底栏的提醒跳转按钮：条数与显隐跟着提醒走；点击滚动在 view-controls 接线 */
export function paintPrewarnJump(count) {
  const btn = $("#btn-prewarn-jump");
  const text = $("#prewarn-jump-text");
  if (!btn || !text) return;
  btn.hidden = !(count > 0);
  text.textContent = "有 " + count + " 条提醒，开始前先看一眼";
}

export function paintPrewarn(warns) {
  const box = $("#plan-prewarn");
  if (!box) return;
  /* 分组卡挪进了主体：结果页不放上一轮的提醒（运行中提醒本来就为空），只在草稿有提醒时出现 */
  const show = warns.length > 0 && !resultMode();
  const card = $("#plan-prewarn-card");
  if (card) card.hidden = !show;
  box.hidden = !show;
  box.innerHTML = warns.map((w) => '<li data-tone="' + w.tone + '"><span>' + esc(w.text) + "</span>"
    + (w.act ? '<button type="button" data-act="' + w.act + '">' + esc(w.label) + "</button>" : "") + "</li>").join("");
}

/* 加入计划前的检查条（决策 014 第 7 条，原型 renderVals 的 checks）：
 * 有未满足的只列未满足的（!）；全满足时有开始前提醒就不显示，没有提醒就只留一条 ✓。
 * 开始前提醒只提醒不拦，有提醒时主按钮改叫「仍然开始报名计划」。 */
export function planCheckList(warnCount) {
  if (S.runtime.error) return [{ ok: false, text: "程序组件缺失" }];
  if (termsLocked()) {
    const newer = typeof termsUpdateMode === "function" && termsUpdateMode();
    return [{ ok: false, text: S.terms.unknown ? "条款状态没能确认" : (newer ? "还没有同意新版条款" : "还没有同意使用条款") }];
  }
  const misses = [];
  const login = (S.login.view || {}).state;
  if (!S.demo && login !== "ok") {
    misses.push(login === "unknown" || login === "checking" ? "登录状态待确认"
      : login === "bad" ? "登录已失效" : login === "pending" ? "正在登录" : "还没有登录");
  }
  if (!S.demo && businessNowMs() === null) misses.push("北京时间待校准");
  if (misses.length) return misses.map((text) => ({ ok: false, text: text }));
  if (warnCount > 0) return [];
  return [{ ok: true, text: selectedItems().length ? "登录、北京时间和举办时间都没问题" : "登录和北京时间都没问题" }];
}

/* 「还差一步」（原型 blockers）：开始按钮禁用时写清缺什么，能就地解决的给一个动作 */
export function startBlocker() {
  if (S.busy) return null;
  if (S.runtime.error) return { text: "程序组件缺失，看顶部提示" };
  /* 取消报名进行中：学校动作互斥（X3），写在最前面，与原型 blockers 的第二条一致 */
  if (S.cancel.busyId) return { text: "正在取消报名，等它结束再开始" };
  if (termsLocked()) {
    const newer = typeof termsUpdateMode === "function" && termsUpdateMode();
    return { text: S.terms.unknown ? "先重新确认条款" : (newer ? "先同意新版条款" : "先同意使用条款"),
             act: "terms-open", label: "查看条款" };
  }
  if (!S.demo) {
    const login = (S.login.view || {}).state;
    if (S.login.present === false || login === "none") return { text: "还没有登录", act: "login", label: "去登录" };
    if (login === "bad") return { text: "登录已失效", act: "login", label: "重新登录" };
    if (login === "unknown") return { text: "登录状态还没确认", act: "refresh", label: "刷新" };
    /* 代码独有：学校接口正在校验（checking）——已经在查了，不再给「刷新」 */
    if (login === "checking") return { text: "登录状态还没确认" };
    if (login === "pending") return { text: S.autoLogin ? "正在自动登录" : "正在登录" };
  }
  if (businessNowMs() === null && !S.demo) return { text: "北京时间还没校准", act: "clock-sync", label: "重新校准" };
  if (S.listState !== "ready") return { text: "活动列表还没加载", act: "refresh", label: "刷新" };
  if (!S.selected.size) {
    return S.items.length ? { text: "先在时刻表勾选活动" } : { text: "学校还没有可选的活动", act: "refresh", label: "刷新" };
  }
  const pickedClashes = unresolvedSelectedPickedClashes(S.autoJoin);
  if (pickedClashes.length) return { text: "有 " + pickedClashes.length + " 场和规则已选的撞时间，先选报哪个" };
  const validation = validateSelection();
  if (validation.errors.length || validation.conflicts.length) return { text: "已选场次有问题，看上面的提醒" };
  return null;
}

export function paintWhy() {
  const box = $("#plan-why");
  if (!box) return;
  const plan = $("#btn-plan");
  const blocker = plan && plan.disabled && !S.starting ? startBlocker() : null;
  box.hidden = !blocker;
  box.innerHTML = blocker ? "<span>还差一步：" + esc(blocker.text) + "</span>"
    + (blocker.act ? '<button type="button" data-act="' + blocker.act + '">' + esc(blocker.label) + "</button>" : "") : "";
}

/* 草稿里的已选场次：按开放批次分组，每场一张票，可逐场移除（运行中和结果页不显示） */
export function paintTickets() {
  const box = $("#plan-tickets");
  if (!box) return;
  const items = S.busy || resultMode() ? [] : selectedItems();
  /* 选了但不足 3 场时，清单末尾一个虚线空位提示去左边继续勾（原型 tk-more）；修改中不给 */
  const more = $("#plan-tickets-more");
  if (more) more.hidden = !items.length || items.length >= 3 || !!S.editing;
  if (!items.length) {
    box.innerHTML = "";
    return;
  }
  const groups = groupSelected(items);
  box.innerHTML = groups.map((group) => {
    /* 批次头照原型 batches：已开放的批次写「现在」，预报名写 hms（HH:MM:SS，跨天加「明天 / 后天」）；
     * 草稿里只剩「现在」这一组时，组头与上方「N 场立即报名」重复，不再画 .bh。 */
    const instant = modeOf(group.items[0]) === "instant_signup";
    const count = group.items.length;
    const note = instant ? "立即报名 " + count + " 场"
      : (count > 1 ? "预报名，同时提交 " + count + " 场" : "预报名 1 场");
    const at = toTs(group.key);
    const head = groups.length === 1 && instant
      ? ""
      : '<div class="bh"><b>' + esc(instant ? "现在" : (at === null ? "待公布" : hmsDay(at))) + "</b><span>" + esc(note) + "</span></div>";
    return head
      + group.items.map((item) => '<div class="tk"><div><b title="' + esc(item.name) + '">' + esc(item.name)
        + "</b><small>" + esc(activityTimeText(item)) + "</small>"
        + (item.cancel_allowed === false ? '<small class="nr">报后不可退</small>' : "")
        + '</div><button type="button" data-remove="'
        + esc(String(item.id)) + '" aria-label="' + esc("从计划移除「" + item.name + "」") + '">'
        + '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>').join("");
  }).join("");
}

/* 计划在跑时的草稿区（决策 019 的 2026-12-05 修订）：列出还没进计划的勾选，
 * 点一次全加进去。票面与草稿态共用 groupSelected 与 activityTimeText，
 * 没加进去的那场把原因写在票下。计划没在跑、没有勾选或在停止时整块收起。 */
export function paintRunningDraft() {
  const box = $("#run-draft");
  if (!box) return;
  const running = ["ready", "running"].indexOf(String(S.plan.status || "")) >= 0;
  /* 计划刚接纳、任务还没推过来时分不清哪些已进计划，先不画草稿，免得刚开始的场次闪一下 */
  const items = running && !S.stopping && S.selected.size && S.plan.tasks.size ? draftPicks() : [];
  if (!items.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  const aj = S.autoJoin || {};
  const skipped = aj.appendSkipped && typeof aj.appendSkipped === "object" ? aj.appendSkipped : {};
  const pending = !!aj.appendManyPending;
  const count = items.length;
  box.hidden = false;
  box.innerHTML = '<p class="dtitle">你勾的 ' + count + ' 场 · 还没进计划<span>草稿</span></p>'
    + '<div class="dtk">' + groupSelected(items).map((group) => {
      const instant = modeOf(group.items[0]) === "instant_signup";
      const at = toTs(group.key);
      const note = instant ? "立即报名 " + group.items.length + " 场" : "预报名 " + group.items.length + " 场";
      return '<div class="bh"><b>' + esc(instant ? "现在" : (at === null ? "待公布" : hmsDay(at))) + "</b><span>" + esc(note) + "</span></div>"
        + group.items.map((item) => {
          const id = String(item.id);
          const why = String(skipped[id] || "");
          return '<div class="tk"><div><b title="' + esc(item.name) + '">' + esc(item.name) + "</b>"
            + "<small>" + esc(activityTimeText(item)) + "</small>"
            + (why ? '<small class="dskip">' + esc(why) + "</small>" : "")
            + '</div><button type="button" data-remove="' + esc(id) + '" aria-label="'
            + esc("从草稿移除「" + item.name + "」") + '">'
            + '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>';
        }).join("");
    }).join("") + "</div>"
    + '<button type="button" class="bb bb-primary" data-append-many="1"' + (pending ? " disabled" : "") + ">"
    + (pending ? "正在加入…" : "把勾选的 " + count + " 场加进计划") + "</button>"
    + '<small class="dnote">按正在跑的计划的尝试时长报，草稿里另设的不带过去</small>';
}

/* 尝试设置一行概括：「尝试 2 分钟，不限次数」，点「修改」才展开三个控件；只在草稿态显示（原型 isDraft） */
export function paintPolicyLine() {
  const line = $("#policy-line");
  if (!line) return;
  const hide = S.busy || resultMode();
  line.hidden = hide;
  if (hide) {
    const edit = $("#policy-edit");
    if (edit) edit.hidden = true;
    const btn = $("#btn-policy");
    if (btn) {
      btn.textContent = "修改";
      btn.setAttribute("aria-expanded", "false");
    }
  }
  const choices = (S.retryOptions && S.retryOptions.choices) || [];
  const picked = choices.filter((c) => Number(c.value) === Number(S.retryPolicy.retry_for_s))[0];
  const cap = Number(S.retryPolicy.max_attempts) || 0;
  /* GL06 概括行照原型 retryText：自动延长只写四个字，括号里的「最多 25 分钟」留给下拉选项 */
  const retryText = picked ? (Number(picked.value) === -1 ? "自动延长" : picked.label) : "2 分钟";
  $("#policy-text").innerHTML = "尝试 <b>" + esc(retryText) + "</b>，<b>"
    + (cap > 0 ? "最多 " + cap + " 次" : "不限次数") + "</b>";
}
