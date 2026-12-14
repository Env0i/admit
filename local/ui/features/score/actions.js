import { $ } from "../../shared/dom.js";
import { runCloseSchedulePort } from "../../shared/ports.js";
import { api } from "../shell/actions-bridge.js";
import { S, msg } from "../shell/state-store.js";
import { savePrefs } from "../shell/actions-prefs.js";

/* 我的二课编排层：开合抽屉、发一次只读查询、就地改学校要求与我的目标并保存。
 * 查询只走 second_classroom 这一个桥接方法（后端在一次性 worker 里读学校接口），
 * 结果只放在 S.score.data 里，不写界面缓存、不进日志（决策 020）。 */
import { closeSettings } from "../shell/actions-settings.js";
import { paintAutoJoinSettings } from "../shell/view-auto-join.js";
import { render } from "../shell/actions-render.js";
import { paintScore, refreshEditState } from "./view.js";
import { draftFrom, goalsFor, goalsFromDraft, goalsPatch } from "./state.js";

function currentTerm() {
  return (S.score.data && S.score.data.term) || S.score.term || "";
}

export function wireScore() {
  const btn = $("#btn-score");
  const drawer = $("#score");
  if (!btn || !drawer) return;
  btn.addEventListener("click", () => { if (S.score.open) closeScore(true); else openScore(); });
  $("#btn-score-close").addEventListener("click", () => closeScore(true));
  /* 设置抽屉与成绩单同时只开一个：主动点设置就把成绩单收掉 */
  if ($("#btn-settings")) $("#btn-settings").addEventListener("click", () => closeScore(false));
  drawer.addEventListener("click", onClick);
  drawer.addEventListener("input", onInput);
  drawer.addEventListener("change", onChange);
  document.addEventListener("keydown", onKeydown);
  paintScore();
}

export function openScore() {
  const drawer = $("#score");
  const btn = $("#btn-score");
  if (!drawer || !btn) return;
  runCloseSchedulePort();
  closeSettings(false);
  S.score.open = true;
  drawer.hidden = false;
  btn.setAttribute("aria-expanded", "true");
  paintScore();
  const close = $("#btn-score-close");
  if (close && close.focus) close.focus();
  if (!S.score.data && !S.score.loading) void queryScore(S.score.term);
}

export function closeScore(restoreFocus) {
  const drawer = $("#score");
  const btn = $("#btn-score");
  if (!drawer || !S.score.open) return;
  S.score.open = false;
  S.score.editing = false;
  S.score.draft = null;
  drawer.hidden = true;
  if (btn) btn.setAttribute("aria-expanded", "false");
  if (restoreFocus && btn && btn.focus) btn.focus();
}

/* 一次查询：代次 seq 只让最新一次回复落地，学期下拉切换也是这样取消前一次的 */
export function queryScore(term) {
  const next = term === undefined ? (S.score.term || "") : String(term || "");
  S.score.seq = (S.score.seq || 0) + 1;
  const seq = S.score.seq;
  S.score.term = next;
  S.score.loading = true;
  S.score.data = null;
  S.score.error = "";
  S.score.errorText = "";
  S.score.queriedAt = "";
  S.score.editing = false;
  S.score.draft = null;
  paintScore();
  let request;
  try {
    request = api("second_classroom", next);
  } catch (error) {
    request = Promise.reject(error);
  }
  request.then((res) => {
    if (seq !== S.score.seq) return;
    S.score.loading = false;
    if (res && res.ok) {
      S.score.data = res;
      S.score.queriedAt = res.queried_at || "";
      if (!next && res.term) S.score.term = res.term;
    } else {
      S.score.error = (res && res.error) || "worker";
      S.score.errorText = (res && res.text) || "查询没有返回结果，稍后再试。";
    }
    paintScore();
    paintAutoJoinSettings();
    render();
  }).catch((error) => {
    if (seq !== S.score.seq) return;
    S.score.loading = false;
    S.score.error = "bridge";
    S.score.errorText = "页面与本机程序的连接断了，请重开窗口再试。" + (msg(error) ? "（" + msg(error) + "）" : "");
    paintScore();
  });
}

function onClick(event) {
  const hit = event.target && event.target.closest ? event.target.closest("[data-score-action]") : null;
  if (!hit) return;
  const action = hit.dataset.scoreAction;
  if (action === "query") void queryScore(S.score.term);
  else if (action === "tab") { S.score.tab = hit.dataset.tab === "mine" ? "mine" : "items"; paintScore(); }
  else if (action === "edit") startEdit();
  else if (action === "cancel") stopEdit();
  else if (action === "clear") clearDraft();
  else if (action === "save") saveDraft();
}

/* 进入编辑：草稿从当前学期生效的要求抄一份（含带入来的学校要求），目标不带入 */
function startEdit() {
  if (!S.score.data || !S.score.data.report) return;
  S.score.draft = draftFrom(goalsFor(S.prefs, currentTerm()));
  S.score.editing = true;
  paintScore();
  const first = $("#score .sc-in");
  if (first && first.focus) first.focus();
}

function stopEdit() {
  S.score.editing = false;
  S.score.draft = null;
  paintScore();
  paintAutoJoinSettings();
  render();
}

/* 全部清空只清草稿：学校要求与我的目标都归零，点保存才写进 ui.json */
function clearDraft() {
  const rows = (S.score.data && S.score.data.report && S.score.data.report.categories) || [];
  const draft = { total: "", target: "", cats: {} };
  rows.forEach((row) => { draft.cats[row.key] = ""; });
  S.score.draft = draft;
  paintScore();
}

/* 保存只写当前学期这一键：别的学期原样留着，学校要求与目标一起落盘 */
function saveDraft() {
  const checked = goalsFromDraft(S.score.draft);
  if (!checked.ok) { refreshEditState(); return; }
  savePrefs({ score_goals: goalsPatch(S.prefs, currentTerm(), checked.goals) });
  S.score.editing = false;
  S.score.draft = null;
  paintScore();
  paintAutoJoinSettings();
  render();
}

function onInput(event) {
  const input = event.target;
  if (!input || !input.classList || !input.classList.contains("sc-in")) return;
  const draft = S.score.draft;
  if (!draft) return;
  if (input.dataset.scoreLine !== undefined) draft.cats[input.dataset.scoreLine] = input.value;
  else if (input.dataset.scoreTarget !== undefined) draft.target = input.value;
  else if (input.dataset.scoreTotal !== undefined) draft.total = input.value;
  else return;
  refreshEditState();
}

function onChange(event) {
  const select = event.target;
  if (!select || select.id !== "score-term") return;
  void queryScore(select.value || "");
}

function onKeydown(event) {
  if (event.key !== "Escape" || !S.score.open) return;
  event.stopPropagation();
  closeScore(true);
}
