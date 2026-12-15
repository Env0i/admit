import { $ } from "../../shared/dom.js";
import { setCloseSchedulePort, setOpenSchedulePort, setScheduleReloadPort } from "../../shared/ports.js";
import { _monoMs, clockPopOpenNow } from "../clock/state.js";
import { planTaskBlocksAutoRefresh } from "../list/actions-auto-refresh.js";
import { loginEntry } from "../login/actions-relogin.js";
import { closeScore } from "../score/actions.js";
import { autoJoinLocate } from "../shell/actions-auto-join.js";
import { api, hasBridge } from "../shell/actions-bridge.js";
import { render } from "../shell/actions-render.js";
import { closeSettings } from "../shell/actions-settings.js";
import { S, msg } from "../shell/state-store.js";
import { closeStatusCards, statusCardOpen } from "../shell/view-status-cards.js";
import { tourVisible } from "../shell/view-tour.js";
import { termsLocked } from "../terms/state.js";
import { hasStoredWeeks, schedResolveWeek, schedValidWeek } from "./state.js";
import { closeSchedPop, paintSchedPopActivity, paintSchedPopCourse, paintSchedule, schedTogglePicker } from "./view.js";

/* 课表编排层：顶栏开合、互斥、本机缓存读取、单飞与代次去重、6 小时静默更新与键盘交互。
 * 不 import list/actions-selection.js（后者调 openSchedule，单向依赖避免成环）。
 * @author Env0i
 */

const SCHED_AUTO_INTERVAL_MS = 6 * 3600 * 1000;
const SCHED_AUTO_CHECK_MS = 5 * 60 * 1000;
const SCHED_DIALOG_SELS = [
  "#dlg-terms", "#dlg-terms-intro", "#dlg-terms-update", "#help",
  "#dlg-relogin", "#dlg-close", "#dlg-components", "#dlg-desc",
  "#dlg-auto-join", "#dlg-autostart",
];

let schedAutoTimer = null;

function markSchedAutoActive() {
  S.schedule.openedOnce = true;
  if (S.schedule.lastAutoMs === null) S.schedule.lastAutoMs = _monoMs();
}

function applySchedResult(res, keepWeek) {
  const payload = res && typeof res === "object" ? res : null;
  if (!payload) return;
  S.schedule.data = payload;
  if (payload.ok === false) {
    S.schedule.error = String(payload.error || "worker");
    S.schedule.errorText = String(payload.text || "");
  } else {
    S.schedule.error = "";
    S.schedule.errorText = "";
  }
  if (!keepWeek || S.schedule.week === null) {
    const cw = schedValidWeek(payload.current_week);
    if (cw) S.schedule.week = cw;
  }
  if (hasStoredWeeks(payload)) markSchedAutoActive();
}

/* 启动与条款同意后只读本机课表（不联网），供卡片第四行使用。 */
export function loadScheduleCache() {
  if (!hasBridge()) return Promise.resolve(null);
  return api("schedule_cached").then((res) => {
    applySchedResult(res, true);
    render();
    return res;
  }).catch(() => null);
}

/* 单飞查询；切周传 supersede=true 递增序号作废旧回包。 */
export function querySchedule(weeks, opts) {
  const options = opts || {};
  if (!hasBridge()) return Promise.resolve(null);
  if (S.schedule.loading && !options.supersede) return Promise.resolve(null);
  S.schedule.seq = (S.schedule.seq || 0) + 1;
  const seq = S.schedule.seq;
  S.schedule.loading = true;
  if (!options.background && S.schedule.open) paintSchedule();
  const arg = Array.isArray(weeks) ? weeks.map(Number).filter((w) => schedValidWeek(w) !== null) : [];
  let req;
  try {
    req = api("schedule_query", arg);
  } catch (err) {
    req = Promise.reject(err);
  }
  return req.then((res) => {
    if (seq !== S.schedule.seq) return null;
    S.schedule.loading = false;
    applySchedResult(res, true);
    if (S.schedule.openedOnce && res && res.ok) S.schedule.lastAutoMs = _monoMs();
    render();
    return res;
  }).catch((err) => {
    if (seq !== S.schedule.seq) return null;
    S.schedule.loading = false;
    S.schedule.error = "bridge";
    S.schedule.errorText = "页面与本机程序的连接断了，请重开窗口再试。" + (msg(err) ? "（" + msg(err) + "）" : "");
    if (S.schedule.open) paintSchedule();
    return null;
  });
}

function schedScrollFocus(focusDay) {
  const chart = $("#sched-chart");
  if (!chart) return;
  const firstOvl = chart.querySelector ? chart.querySelector(".sched-ovl") : null;
  /* 指定了哪一天就滚到那天；从顶栏打开没指定时，竖向滚到第一处撞课所在的那天（决策 023） */
  const lane = focusDay
    ? chart.querySelector && chart.querySelector('[data-sched-lane="' + focusDay + '"]')
    : firstOvl && firstOvl.closest && firstOvl.closest("[data-sched-lane]");
  if (lane && lane.scrollIntoView) lane.scrollIntoView({ block: "nearest" });
  if (window.innerWidth < 1100 && typeof chart.scrollLeft === "number") {
    const firstHit = firstOvl || (chart.querySelector && chart.querySelector(".sched-now"));
    if (firstHit && firstHit.offsetLeft) chart.scrollLeft = Math.max(0, firstHit.offsetLeft - 140);
  }
}

export function openSchedule(targetWeek, focusDay) {
  const sheet = $("#schedule");
  const btn = $("#btn-schedule");
  if (!sheet) return;
  closeScore(false);
  closeSettings(false);
  closeStatusCards(false);
  S.schedule.open = true;
  markSchedAutoActive();
  const explicit = schedValidWeek(targetWeek);
  if (explicit) S.schedule.week = explicit;
  else if (S.schedule.week === null) S.schedule.week = schedResolveWeek(S.schedule);
  sheet.hidden = false;
  if (btn) btn.setAttribute("aria-expanded", "true");
  closeSchedPop();
  schedTogglePicker(false);
  paintSchedule();
  const closeBtn = $("#btn-sched-close");
  if (closeBtn && closeBtn.focus) closeBtn.focus();
  schedScrollFocus(focusDay);
  if (!hasBridge()) return;
  S.schedule.seq = (S.schedule.seq || 0) + 1;
  const openSeq = S.schedule.seq;
  api("schedule_cached").then((res) => {
    if (openSeq !== S.schedule.seq || !S.schedule.open) return;
    applySchedResult(res, !!explicit);
    paintSchedule();
    schedScrollFocus(focusDay);
    if (res && (res.configured === false || res.error === "terms_required")) return;
    const wk = explicit || schedResolveWeek(S.schedule);
    void querySchedule(wk ? [wk] : [], { supersede: true });
  }).catch(() => {});
}

export function closeSchedule(restoreFocus) {
  const sheet = $("#schedule");
  const btn = $("#btn-schedule");
  if (!sheet || !S.schedule.open) return;
  S.schedule.open = false;
  closeSchedPop();
  schedTogglePicker(false);
  sheet.hidden = true;
  if (btn) btn.setAttribute("aria-expanded", "false");
  if (restoreFocus && btn && btn.focus) btn.focus();
}

export function switchScheduleWeek(week) {
  const wk = schedValidWeek(week);
  if (!wk) return;
  S.schedule.week = wk;
  closeSchedPop();
  schedTogglePicker(false);
  paintSchedule();
  void querySchedule([wk], { supersede: true });
}

/* 6 小时静默更新的业务前置（不含窗口可见性）。 */
export function scheduleAutoDue() {
  if (!S.schedule.openedOnce || S.schedule.lastAutoMs === null) return false;
  if (_monoMs() - S.schedule.lastAutoMs < SCHED_AUTO_INTERVAL_MS) return false;
  if (S.demo || !hasBridge() || termsLocked() || !S.online) return false;
  if (S.schedule.data && S.schedule.data.configured === false) return false;
  if (S.schedule.loading || planTaskBlocksAutoRefresh()) return false;
  return true;
}

export function scheduleAutoTick() {
  if (!scheduleAutoDue()) return Promise.resolve(false);
  if (document.hidden || S.windowHidden) return Promise.resolve(false);
  const go = (hiddenByBackend) => {
    if (hiddenByBackend || document.hidden || S.windowHidden || !scheduleAutoDue()) return false;
    S.schedule.lastAutoMs = _monoMs();
    const cw = schedValidWeek(S.schedule.data && S.schedule.data.current_week);
    const nextWeeks = cw && cw < 22 ? [cw + 1] : [];
    void querySchedule(nextWeeks, { background: true });
    return true;
  };
  return api("window_visibility").then((res) => go(!!(res && res.hidden)), () => go(false));
}

function schedAnyOpenDialog() {
  if (SCHED_DIALOG_SELS.some((sel) => { const d = $(sel); return !!(d && d.open); })) return true;
  const list = document.querySelectorAll ? document.querySelectorAll("dialog[open]") : [];
  for (let i = 0; i < list.length; i += 1) {
    if (list[i] && list[i].open) return true;
  }
  return false;
}

function schedStopAskOpen() {
  const ask = $("#plan-stop-ask");
  return !!(ask && !ask.hidden);
}

function onSchedKeydown(event) {
  if (!S.schedule.open) return;
  if (schedAnyOpenDialog() || statusCardOpen() || clockPopOpenNow() || schedStopAskOpen() || tourVisible()) return;
  const key = event.key;
  if (key === "Escape") {
    if (event.stopPropagation) event.stopPropagation();
    const pop = $("#sched-pop");
    if (pop && !pop.hidden) { closeSchedPop(); return; }
    const picker = $("#sched-picker");
    if (picker && !picker.hidden) { schedTogglePicker(false); return; }
    closeSchedule(true);
    return;
  }
  const wk = schedResolveWeek(S.schedule);
  if (key === "ArrowLeft" && wk && wk > 1) switchScheduleWeek(wk - 1);
  else if (key === "ArrowRight" && wk && wk < 22) switchScheduleWeek(wk + 1);
}

/* 小卡贴着点中的票签或课块：先放下方，放不下翻到上方，左右不出窗口。 */
function schedPlacePop(anchor) {
  const pop = $("#sched-pop");
  if (!pop || pop.hidden || !anchor || typeof anchor.getBoundingClientRect !== "function") return;
  const vw = Number(window.innerWidth) || 0;
  const vh = Number(window.innerHeight) || 0;
  if (!vw || !vh) return;
  const r = anchor.getBoundingClientRect();
  const w = Number(pop.offsetWidth) || 0;
  const h = Number(pop.offsetHeight) || 0;
  const left = Math.max(8, Math.min(r.left, vw - w - 8));
  let top = r.bottom + 6;
  if (top + h > vh - 8) top = Math.max(8, r.top - h - 6);
  Object.assign(pop.style, { left: left + "px", top: top + "px", right: "auto", bottom: "auto" });
}

function onSchedClick(event) {
  const t = event.target;
  if (!t || !t.closest) return;
  const locate = t.closest("[data-sched-locate]");
  if (locate) { closeSchedule(false); autoJoinLocate(locate.dataset.schedLocate); return; }
  const pickWk = t.closest("[data-sched-week]");
  if (pickWk) { switchScheduleWeek(Number(pickWk.dataset.schedWeek)); return; }
  const jump = t.closest("[data-sched-jump-day]");
  if (jump) { schedScrollFocus(jump.dataset.schedJumpDay); return; }
  const actBtn = t.closest("[data-sched-act]");
  if (actBtn) { paintSchedPopActivity(actBtn.dataset.schedAct, actBtn.dataset.schedDate); schedPlacePop(actBtn); return; }
  const clsBtn = t.closest("[data-sched-course]");
  if (clsBtn) { paintSchedPopCourse(clsBtn.dataset.schedDate, clsBtn.dataset.schedCidx); schedPlacePop(clsBtn); return; }
  const actionBtn = t.closest("[data-sched-action]");
  if (actionBtn) {
    if (actionBtn.dataset.schedAction === "login") loginEntry();
    else if (actionBtn.dataset.schedAction === "query") {
      const wk = schedResolveWeek(S.schedule);
      void querySchedule(wk ? [wk] : []);
    }
    return;
  }
  if (!t.closest("#sched-pop")) closeSchedPop();
  if (!t.closest("#sched-picker") && !t.closest("#btn-sched-pick")) schedTogglePicker(false);
}

export function wireSchedule() {
  setCloseSchedulePort(() => closeSchedule(false));
  setScheduleReloadPort(() => { void loadScheduleCache(); });
  setOpenSchedulePort(openSchedule);
  const btn = $("#btn-schedule");
  const sheet = $("#schedule");
  if (!btn || !sheet) return;
  btn.addEventListener("click", () => { if (S.schedule.open) closeSchedule(true); else openSchedule(); });
  /* 轨道横向滚动后小卡会和票签脱开，直接收起 */
  sheet.addEventListener("scroll", () => closeSchedPop(), true);
  /* 时间区变宽变窄后活动名占的分钟数跟着变，重画一遍让票签按新宽度排行 */
  window.addEventListener("resize", () => { if (S.schedule.open) paintSchedule(); });
  const closeBtn = $("#btn-sched-close");
  if (closeBtn) closeBtn.addEventListener("click", () => closeSchedule(true));
  const prev = $("#btn-sched-prev");
  if (prev) prev.addEventListener("click", () => { const w = schedResolveWeek(S.schedule); if (w && w > 1) switchScheduleWeek(w - 1); });
  const next = $("#btn-sched-next");
  if (next) next.addEventListener("click", () => { const w = schedResolveWeek(S.schedule); if (w && w < 22) switchScheduleWeek(w + 1); });
  const pick = $("#btn-sched-pick");
  if (pick) pick.addEventListener("click", () => schedTogglePicker());
  const todayBtn = $("#btn-sched-today");
  if (todayBtn) todayBtn.addEventListener("click", () => {
    const cw = schedValidWeek(S.schedule.data && S.schedule.data.current_week);
    if (cw) switchScheduleWeek(cw);
  });
  const queryBtn = $("#btn-sched-query");
  if (queryBtn) queryBtn.addEventListener("click", () => {
    const w = schedResolveWeek(S.schedule);
    void querySchedule(w ? [w] : []);
  });
  sheet.addEventListener("click", onSchedClick);
  document.addEventListener("keydown", onSchedKeydown);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) scheduleAutoTick().catch(() => {}); });
  window.addEventListener("focus", () => { scheduleAutoTick().catch(() => {}); });
  if (schedAutoTimer === null) {
    schedAutoTimer = setInterval(() => { scheduleAutoTick().catch(() => {}); }, SCHED_AUTO_CHECK_MS);
  }
}
