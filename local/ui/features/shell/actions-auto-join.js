import { setAutoJoinReloadPort } from "../../shared/ports.js";
import { $ } from "../../shared/dom.js";
import { api, hasBridge } from "./actions-bridge.js";
import { draftPicks, filtered } from "../list/state-filters.js";
import { S, msg } from "./state-store.js";
import { openTerms } from "../terms/actions.js";
import { savePrefs } from "./actions-prefs.js";
import { toggleClockPop } from "../clock/view-pop.js";

/* 按规则自动加入的设置编排与事件接收。 */
import { normalizeAutoJoinSettings, applyAutoJoinState, setAutoJoinUi, dismissAutoJoinBanner } from "../plan/state-auto-join.js";
import { scoreGaps } from "../score/state.js";
import { toggleTypeValue } from "../list/state-types.js";
import { paintChips } from "../list/view-chips.js";
import { closeAutoJoinConfirmDialog, openAutoJoinConfirmDialog, paintAutoJoinSettings } from "./view-auto-join.js";
import { closeSettings, openSettings, openSettingsSection, refreshPrereqStates } from "./actions-settings.js";
import { paintFeishuRow } from "./view-feishu.js";
import { setRowOpen } from "../components/state-row.js";
import { paintOcrDownload } from "../components/view-ocr.js";
import { paintBanners } from "./view-banners.js";
import { render } from "./actions-render.js";
import { setResult } from "./view-result.js";
import { addLog } from "./view-log.js";
import { toTs } from "./state-time.js";

export function receiveAutoJoin(payload) {
  if (payload && payload.reload) return refreshPrereqStates();
  applyAutoJoinState(payload);
  paintAutoJoinSettings();
  paintBanners();
  render();
}

export function loadAutoJoinState() {
  return refreshPrereqStates();
}

async function submitAutoJoin(nextSettings, extra) {
  const payload = Object.assign({}, normalizeAutoJoinSettings(nextSettings), extra || {});
  let res = null;
  try {
    res = await api("set_auto_join", payload);
  } catch (err) {
    res = { ok: false, text: "自动加入设置没保存：" + msg(err) };
  }
  if (res && res.state) applyAutoJoinState(res.state);
  paintAutoJoinSettings();
  paintBanners();
  render();
  return res;
}

function handleSwitchClick() {
  const aj = S.autoJoin || {};
  const cfg = normalizeAutoJoinSettings(aj.settings);
  if (aj.demo || S.demo) return;
  if (!cfg.enabled) {
    if (Array.isArray(aj.missing) && aj.missing.length > 0) return;
    const next = Object.assign({}, cfg, { enabled: true });
    if (!cfg.confirmed_at) {
      openAutoJoinConfirmDialog(cfg.types);
      return;
    }
    void submitAutoJoin(next);
    return;
  }
  if (Array.isArray(aj.picked) && aj.picked.length > 0) {
    setAutoJoinUi({ askDropOpen: true });
    paintAutoJoinSettings();
    return;
  }
  void submitAutoJoin(Object.assign({}, cfg, { enabled: false }));
}

function handleMissingJump(key) {
  if (key === "ocr") {
    openSettingsSection("adv");
    setRowOpen("ocr", true);
    paintOcrDownload();
    const sec = $("#set-ocr");
    if (sec && sec.scrollIntoView) sec.scrollIntoView({ block: "start" });
  } else if (key === "credentials") {
    openSettingsSection("login");
    const btn = $("#btn-credentials-manage");
    if (btn && btn.focus) btn.focus();
  } else if (key === "clock") {
    closeSettings(false);
    if (typeof toggleClockPop === "function") toggleClockPop(false);
  } else if (key === "terms") {
    if (typeof openTerms === "function") openTerms("banner", $("#aj-switch"));
  }
}

export function wireAutoJoinSettings() {
  const sw = $("#aj-switch");
  if (sw) sw.addEventListener("click", handleSwitchClick);
  const typesEl = $("#aj-types");
  if (typesEl) {
    typesEl.addEventListener("click", (e) => {
      const btn = e.target && e.target.closest ? e.target.closest("[data-aj-type]") : null;
      if (!btn) return;
      const cfg = normalizeAutoJoinSettings((S.autoJoin || {}).settings);
      const nextTypes = toggleTypeValue(cfg.types, btn.dataset.ajType);
      void submitAutoJoin(Object.assign({}, cfg, { types: nextTypes }));
    });
  }
  const alignBtn = $("#btn-aj-align-gaps");
  if (alignBtn) {
    alignBtn.addEventListener("click", () => {
      const gaps = scoreGaps(S.score, S.prefs);
      if (!gaps.ready || !gaps.types.length) return;
      const cfg = normalizeAutoJoinSettings((S.autoJoin || {}).settings);
      void submitAutoJoin(Object.assign({}, cfg, { types: gaps.types.slice() }));
    });
  }
  const noCancel = $("#aj-skip-no-cancel");
  if (noCancel) noCancel.addEventListener("change", () => {
    const cfg = normalizeAutoJoinSettings((S.autoJoin || {}).settings);
    void submitAutoJoin(Object.assign({}, cfg, { skip_no_cancel: !!noCancel.checked }));
  });
  const limitSel = $("#aj-daily-limit");
  if (limitSel) limitSel.addEventListener("change", () => {
    const cfg = normalizeAutoJoinSettings((S.autoJoin || {}).settings);
    void submitAutoJoin(Object.assign({}, cfg, { daily_limit: Number(limitSel.value) || 0 }));
  });
  const ptsSel = $("#aj-min-points");
  if (ptsSel) ptsSel.addEventListener("change", () => {
    const cfg = normalizeAutoJoinSettings((S.autoJoin || {}).settings);
    void submitAutoJoin(Object.assign({}, cfg, { min_points: Number(ptsSel.value) || 0 }));
  });
  wireAutoJoinDialogsAndTips();
}

function wireAutoJoinDialogsAndTips() {
  const feishuGo = $("#btn-aj-feishu-go");
  if (feishuGo) feishuGo.addEventListener("click", () => {
    openSettingsSection("prog");
    S.feishuOpen = true;
    paintFeishuRow(false);
    const box = $("#feishu-detail");
    if (box && box.scrollIntoView) box.scrollIntoView({ block: "center" });
    const inp = $("#feishu-url");
    if (inp && inp.focus) inp.focus();
  });
  const missGo = $("#btn-aj-missing-go");
  if (missGo) missGo.addEventListener("click", () => handleMissingJump(missGo.dataset.missKey || ""));
  const dlgCancel = $("#btn-aj-dlg-cancel");
  if (dlgCancel) dlgCancel.addEventListener("click", () => {
    closeAutoJoinConfirmDialog();
    paintAutoJoinSettings();
  });
  const dlgConfirm = $("#btn-aj-dlg-confirm");
  if (dlgConfirm) dlgConfirm.addEventListener("click", () => {
    closeAutoJoinConfirmDialog();
    const cfg = normalizeAutoJoinSettings((S.autoJoin || {}).settings);
    void submitAutoJoin(Object.assign({}, cfg, { enabled: true }), { confirmed: true });
  });
  const dropCancel = $("#btn-aj-drop-cancel");
  if (dropCancel) dropCancel.addEventListener("click", () => {
    setAutoJoinUi({ askDropOpen: false });
    paintAutoJoinSettings();
  });
  const dropConfirm = $("#btn-aj-drop-confirm");
  if (dropConfirm) dropConfirm.addEventListener("click", () => {
    setAutoJoinUi({ askDropOpen: false });
    const cfg = normalizeAutoJoinSettings((S.autoJoin || {}).settings);
    void submitAutoJoin(Object.assign({}, cfg, { enabled: false }), { confirm_drop: true });
  });
}

/* 异步动作只在本文件里被接线调用，导出用列表写法：沙箱只认 export 声明与 export { 列表 }。 */
export { submitAutoJoin };

/* 撤掉一场规则已选：后端回来后用最新状态重画 */
export function autoJoinUnpick(activityId) {
  const id = String(activityId || "");
  if (!id || !hasBridge()) return Promise.resolve(null);
  return api("auto_join_unpick", id).then((res) => {
    if (res && res.state) receiveAutoJoin({ state: res.state });
    return res;
  }).catch(() => null);
}

/* 计划在跑时把草稿里勾选的场次一次加进去：按开放时刻先后逐个送给后端，
 * 加进去的移出草稿，没加进去的留在草稿并记住原因（决策 019 的 2026-12-05 修订）。
 * 单场追加（appendToPlan）与它的按钮不变，这里是计划栏草稿区那一次按钮。 */
export function appendManyToPlan() {
  if (!hasBridge()) return Promise.resolve(null);
  if (String((S.autoJoin || {}).appendManyPending || "")) return Promise.resolve(null);
  const items = draftPicks();
  if (!items.length) return Promise.resolve(null);
  items.sort((a, b) => (toTs(a.sign_start) || 0) - (toTs(b.sign_start) || 0));
  const ids = items.map((item) => String(item.id));
  const names = {};
  items.forEach((item) => { names[String(item.id)] = String(item.name || item.id); });
  /* 状态合并会重建自动加入对象，在途标记与跳过原因由状态层的写入函数统一兜底 */
  setAutoJoinUi({ appendManyPending: "1", appendSkipped: {} });
  render();
  return api("append_many_to_plan", ids).then((res) => {
    const out = res || {};
    setAutoJoinUi({ appendManyPending: "" });
    const added = Array.isArray(out.added) ? out.added.map(String) : [];
    const skipped = Array.isArray(out.skipped) ? out.skipped : [];
    const skippedMap = {};
    added.forEach((aid) => { S.selected.delete(aid); });
    skipped.forEach((row) => {
      const aid = String((row && row.id) || "");
      if (!aid) return;
      const text = String((row && row.text) || "没能加进计划");
      skippedMap[aid] = text;
    });
    setAutoJoinUi({ appendSkipped: skippedMap });
    if (added.length) logAppended(added, names);
    skipped.forEach((row) => {
      const aid = String((row && row.id) || "");
      addLog("「" + (names[aid] || aid) + "」" + String((row && row.text) || "没能加进计划"));
    });
    if (!added.length && skipped.length) {
      setResult({ ok: false, title: "没有加进计划", text: String(out.text || "这几场都没能加进去，原因写在草稿里。") });
    }
    render();
    return res;
  }).catch((err) => {
    setAutoJoinUi({ appendManyPending: "" });
    setResult({ ok: false, title: "没有加进计划", text: "加进计划失败：" + msg(err) });
    render();
    return null;
  });
}

/* 一次加进去的场次写一行运行记录：立刻开放与等开放分开说 */
function logAppended(added, names) {
  const now = new Map();
  (S.items || []).forEach((item) => now.set(String(item.id), item));
  const instant = [];
  const later = [];
  added.forEach((aid) => {
    const item = now.get(String(aid));
    const mode = item ? String(item.signup_mode || "") : "";
    if (mode === "instant_signup") instant.push(aid);
    else later.push(aid);
  });
  const label = (list) => list.map((aid) => "「" + (names[aid] || aid) + "」").join("");
  if (later.length) addLog("加进计划" + label(later) + "：预报名，等开放");
  if (instant.length) addLog("加进计划" + label(instant) + "：已开放，马上提交");
}

/* 计划在跑时把一场加进计划；同一时刻只发一个 */
export function appendToPlan(activityId) {
  const id = String(activityId || "");
  if (!id || !hasBridge()) return Promise.resolve(null);
  if (String((S.autoJoin || {}).appendPendingId || "")) return Promise.resolve(null);
  setAutoJoinUi({ appendPendingId: id });
  render();
  return api("append_to_plan", id).then((res) => {
    setAutoJoinUi({ appendPendingId: "" });
    if (res && res.state) applyAutoJoinState(res.state);
    if (res && res.ok === false && res.text) {
      setResult({ ok: false, title: "没有加进计划", text: String(res.text) });
    }
    render();
    return res;
  }).catch((err) => {
    setAutoJoinUi({ appendPendingId: "" });
    setResult({ ok: false, title: "没有加进计划", text: "加进计划失败：" + msg(err) });
    render();
    return null;
  });
}

/* 横幅「知道了」：只记本次运行内看过，不落盘 */
export function autoJoinDismiss(noticeId) {
  const id = String(noticeId || "");
  if (!id || !S.autoJoin) return;
  dismissAutoJoinBanner(id);
  paintBanners();
}

/* 横幅「查看」：滚到列表里这一场；被筛选藏起来时先放开筛选 */
export function autoJoinLocate(activityId) {
  const id = String(activityId || "");
  if (!id) return;
  if (!filtered().some((it) => String(it.id) === id)) {
    S.filter = Object.assign({}, S.filter, { q: "", status: "all", time: "all", checkin: "all", checkout: "all", types: [] });
    $("#q").value = "";
    paintChips();
    savePrefs({ filter: Object.assign({}, S.filter) });
  }
  S.flashId = id;
  render();
  const el = S.rowEls.get(id);
  if (el && el.row && el.row.scrollIntoView) el.row.scrollIntoView({ block: "center", behavior: "smooth" });
  clearTimeout(S.tip.flashTimer);
  S.tip.flashTimer = setTimeout(() => {
    S.flashId = "";
    const row = S.rowEls.get(id);
    if (row && row.row) row.row.classList.remove("is-flash");
  }, 2000);
}

/* 修改计划期间让后端暂停选新活动（界面进入/结束修改时各调一次） */
export function autoJoinEditing(on) {
  if (!hasBridge()) return;
  api("auto_join_editing", !!on).catch(() => {});
}

/* 条款同意后让自动加入面板重读一次：条款层不反向 import 本模块，走端口。 */
setAutoJoinReloadPort(() => { void receiveAutoJoin({ reload: true }); });
