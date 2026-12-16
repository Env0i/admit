import { $ } from "../../shared/dom.js";
import { runOpenSchedulePort } from "../../shared/ports.js";
import { filtered, isEligibleForPlan, selectedItems } from "./state-filters.js";
import { activityTimeText } from "./state-labels.js";
import { S, findItem } from "../shell/state-store.js";
import { toTs } from "../shell/state-time.js";
import { setResult } from "../shell/view-result.js";
import { savePrefs } from "../shell/actions-prefs.js";
import { tipClose, tipKey, tipPair } from "../plan/view-conflict-tip.js";
import { cancelAsk, cancelAskDismiss, cancelConfirm } from "./actions-cancel.js";
import { openDescDialog } from "./actions-desc.js";
import { togglePlace } from "../plan/view-draft.js";
import { render } from "../shell/actions-render.js";
import { termsLocked } from "../terms/state.js";
import { paintChips } from "./view-chips.js";
import { autoJoinDismiss, autoJoinLocate, autoJoinUnpick, appendManyToPlan, appendToPlan } from "../shell/actions-auto-join.js";
import { setPlanOpen } from "../shell/view-band.js";
import { clashWithPicked, setAutoJoinUi, clearRuleReplaced } from "../plan/state-auto-join.js";

export function toggleSelection(id, checked) {
  if (S.busy || S.starting) return;
  if (checked) {
    /* 条款门与资格门只在勾选时生效；取消勾选（含已报名、已截止、已消失场次点 ×）总能移掉。 */
    if (termsLocked()) return;
    const item = findItem(id);
    /* 已报名和已截止都不能进选择集合（含整行点击路径，复选框已禁用） */
    if (!item || !isEligibleForPlan(item)) return;
    const existing = selectedItems();
    const candidateStart = toTs(item.act_start);
    const candidateEnd = toTs(item.act_end);
    /* 已报名活动先挡：它是学校确认的外部占用，不是本次选择内部冲突 */
    const signedClash = S.items.find((other) => {
      if (!other.signed || String(other.id) === String(id)) return false;
      const start = toTs(other.act_start);
      const end = toTs(other.act_end);
      return candidateStart && candidateEnd && start && end
        && candidateStart < end && start < candidateEnd;
    });
    if (signedClash) {
      S.selectionNotice = "与已报名活动「" + signedClash.name + "」的举办时间重叠（"
        + activityTimeText(signedClash) + "），不能再加入计划。";
      render();
      return;
    }
    /* 和规则已选撞时间：先问报哪个，不直接勾上（决策 019 第 6 条） */
    if (clashWithPicked(item, S.autoJoin)) {
      setAutoJoinUi({ clashAskId: String(id) });
      render();
      return;
    }
    const conflict = existing.find((other) => {
      const start = toTs(other.act_start);
      const end = toTs(other.act_end);
      return candidateStart && candidateEnd && start && end && candidateStart < end && start < candidateEnd;
    });
    if (conflict) {
      S.selectionNotice = "与「" + conflict.name + "」的活动时间重叠，同一计划只能选择其中一场。已保留原选择。";
      render();
      return;
    }
    S.selected.add(String(id));
    /* 重新勾上就清掉「已按规则报」的旧记录，之后照常按时间重叠规则处理 */
    clearRuleReplaced(id);
    S.selectionNotice = "";
  } else {
    S.selected.delete(String(id));
    S.selectionNotice = "";
  }
  setResult(null);
  render();
}

/* 计划在跑时草稿里的 ×：toggleSelection 在运行中直接返回（防止动到已进计划的勾选），
 * 草稿里只剩还没进计划的场次，单独放行「取消勾选」这一个动作。 */
function dropDraftPick(id) {
  if (String((S.autoJoin || {}).appendManyPending || "")) return;
  S.selected.delete(String(id));
  S.selectionNotice = "";
  setResult(null);
  render();
}

export function clearSelection() {
  if (S.busy || S.starting) return;
  S.selected.clear();
  S.selectionNotice = "";
  S.plan = { id: null, status: "idle", tasks: new Map() };
  S.editing = null;
  setResult(null);
  render();
}

/* 「去已报名那场」：滚到那一行并短暂高亮；列表被筛选藏起来时先放开筛选（排序保持不变） */
export function tipGoSigned() {
  const pair = tipPair();
  if (!pair) { tipClose(); return; }
  const id = String(pair.sg.id);
  tipClose();
  if (!filtered().some((it) => String(it.id) === id)) {
    S.filter = Object.assign({}, S.filter, { q: "", status: "all", time: "all", checkin: "all", checkout: "all", types: [] });
    $("#q").value = "";
    paintChips();
    savePrefs({ filter: Object.assign({}, S.filter) });
  }
  S.flashId = id;
  render();
  const row = S.rowEls.get(id);
  if (row && row.row && row.row.scrollIntoView) row.row.scrollIntoView({ block: "center", behavior: "smooth" });
  clearTimeout(S.tip.flashTimer);
  S.tip.flashTimer = setTimeout(() => {
    S.flashId = "";
    const el = S.rowEls.get(id);
    if (el && el.row) el.row.classList.remove("is-flash");
  }, 2000);
}

/* 与规则已选撞时间的二选一：报这场就撤掉规则那场，报规则那场就不勾这场 */
async function chooseClashSide(btn) {
  const id = String(btn.dataset.id || "");
  const ruleId = String(btn.dataset.ruleId || "");
  if (btn.dataset.ajClash === "rule") {
    if (S.selected.has(id)) {
      S.selected.delete(id);
      S.selectionNotice = "";
      setResult(null);
    }
    setAutoJoinUi({ clashAskId: "" });
    render();
    return;
  }
  const wasSelected = S.selected.has(id);
  if (ruleId) await autoJoinUnpick(ruleId);
  setAutoJoinUi({ clashAskId: "" });
  if (!wasSelected) toggleSelection(id, true);
  else render();
}

/* 顶栏自动加入通知的按钮：app.js 的横幅监听先交给这里，命中就返回 true */
export function handleAutoJoinBannerClick(event) {
  const btn = event.target.closest('[data-act="aj-unpick"], [data-act="aj-dismiss"], [data-act="aj-locate"], [data-act="aj-join"]');
  if (!btn) return false;
  const act = btn.dataset.act;
  if (act === "aj-unpick") void autoJoinUnpick(btn.dataset.id);
  else if (act === "aj-dismiss") autoJoinDismiss(btn.dataset.id);
  else if (act === "aj-locate") autoJoinLocate(btn.dataset.id);
  else if (act === "aj-join") {
    if (S.busy && S.plan.id) void appendToPlan(btn.dataset.id);
    else {
      toggleSelection(btn.dataset.id, true);
      if (window.innerWidth < 1280 && typeof setPlanOpen === "function") setPlanOpen(true);
    }
  }
  return true;
}

export function wireRowActions() {
  /* 计划在跑时的草稿区：点「把勾选的 N 场加进计划」一次加完，票上的 × 只取消勾选 */
  const runDraft = $("#run-draft");
  if (runDraft) {
    runDraft.addEventListener("click", (event) => {
      if (event.target.closest("[data-append-many]")) { void appendManyToPlan(); return; }
      const remove = event.target.closest("[data-remove]");
      if (remove) dropDraftPick(remove.dataset.remove);
    });
  }
  $("#rows").addEventListener("change", (event) => {
    const check = event.target.closest(".row-check");
    if (check) toggleSelection(check.dataset.id, check.checked);
  });
  $("#rows").addEventListener("click", (event) => {
    /* 取消报名：按钮只展开确认块；确认块里「不取消」不调接口，只有「确认取消报名」才调（features/list/actions-cancel.js） */
    const cancelBtn = event.target.closest("[data-cancel]");
    if (cancelBtn) { cancelAsk(cancelBtn.dataset.cancel); return; }
    const cancelNo = event.target.closest("[data-cancel-no]");
    if (cancelNo) { cancelAskDismiss(); return; }
    const cancelYes = event.target.closest("[data-cancel-yes]");
    if (cancelYes) { cancelConfirm(cancelYes.dataset.cancelYes); return; }
    if (event.target.closest(".rx")) return;
    const unpickBtn = event.target.closest('[data-act="aj-unpick"]');
    if (unpickBtn) { void autoJoinUnpick(unpickBtn.dataset.id); return; }
    const appendBtn = event.target.closest("[data-append-plan]");
    if (appendBtn) { void appendToPlan(appendBtn.dataset.appendPlan); return; }
    const clashBtn = event.target.closest("[data-aj-clash]");
    if (clashBtn) { void chooseClashSide(clashBtn); return; }
    const descBtn = event.target.closest(".desc-btn");
    if (descBtn) { event.stopPropagation(); openDescDialog(descBtn.dataset.desc, descBtn); return; }
    const schedBtn = event.target.closest("[data-sched-open]");
    if (schedBtn) {
      const wk = Number(schedBtn.dataset.schedWeek);
      runOpenSchedulePort(Number.isInteger(wk) && wk >= 1 && wk <= 22 ? wk : null, schedBtn.dataset.schedDay || "");
      return;
    }
    if (event.target.closest(".row-check")) return;
    /* 地点是独立可聚焦控件：点它只展开/收起完整文本，不改变选择 */
    const place = event.target.closest(".c-place");
    if (place) { togglePlace(place); return; }
    const row = event.target.closest(".row");
    if (!row) return;
    const check = row.querySelector(".row-check");
    if (check && !check.disabled) { check.checked = !check.checked; toggleSelection(check.dataset.id, check.checked); }
  });
  /* 键盘展开地点：Enter / Space 只翻转 aria-expanded，不触发开始计划或勾选 */
  $("#rows").addEventListener("keydown", (event) => {
    /* 「不可加入」标签上的键盘：Esc 收气泡，Enter / 空格把焦点移进气泡里的链接 */
    if (event.target.closest && event.target.closest(".state-clash")) { tipKey(event); return; }
    const place = event.target.closest(".c-place");
    if (!place) return;
    if (event.key !== "Enter" && event.key !== " " && event.key !== "Spacebar") return;
    event.preventDefault();
    togglePlace(place);
  });
}
