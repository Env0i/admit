import { $ } from "../../shared/dom.js";
import { S } from "./state-store.js";
/* 设置里的「自动加入」组与首次开启确认框（纯 DOM 呈现，不发请求）。 */
import { autoJoinConfirmTypesText, autoJoinPrereqBanner, autoJoinPrereqRows, autoJoinStatusView, autoJoinTypeChoices, normalizeAutoJoinSettings } from "../plan/state-auto-join.js";
import { scoreGaps } from "../score/state.js";

function sameTypeSet(a, b) {
  const x = Array.isArray(a) ? a : [];
  const y = Array.isArray(b) ? b : [];
  return x.length === y.length && x.every((item) => y.indexOf(item) >= 0);
}

function paintAutoJoinGapAction(cfg, isDemo) {
  const btn = $("#btn-aj-align-gaps");
  const note = $("#aj-gap-note");
  if (!btn && !note) return;
  const gaps = scoreGaps(S.score, S.prefs);
  if (!gaps.ready) {
    if (btn) btn.hidden = true;
    if (note) { note.hidden = true; note.textContent = ""; }
    return;
  }
  if (!gaps.types.length) {
    if (btn) btn.hidden = true;
    if (note) { note.hidden = false; note.textContent = "我的二课四类可报名活动均已达标。"; }
    return;
  }
  const aligned = sameTypeSet(cfg.types, gaps.types);
  if (btn) {
    btn.hidden = false;
    btn.disabled = !!isDemo || aligned;
    btn.title = isDemo ? "演示模式不保存自动加入设置" : "";
    btn.textContent = aligned ? "已按缺口勾选" : "按当前缺口勾选";
  }
  if (note) {
    note.hidden = false;
    const allUnlined = gaps.types.every((t) => !(gaps.byType[t].need > 0));
    const list = gaps.types.map((t) => gaps.byType[t].detail).join("、");
    note.textContent = allUnlined
      ? "来自“我的二课”：" + list + "还没达标"
      : "来自“我的二课”：" + list;
  }
}

function paintAutoJoinTypes(cfg) {
  const box = $("#aj-types");
  if (!box) return;
  const chosen = new Set(cfg.types || []);
  const types = autoJoinTypeChoices(S.items, cfg.types);
  box.innerHTML = "";
  types.forEach((t) => {
    const btn = document.createElement("button");
    btn.type = "button";
    const on = chosen.has(t);
    btn.className = "tchip" + (on ? " on" : "");
    btn.dataset.ajType = t;
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    btn.textContent = t;
    box.appendChild(btn);
  });
}

function paintAutoJoinPrereqs(aj) {
  const wrap = $("#aj-prereqs");
  if (wrap) {
    wrap.innerHTML = "";
    autoJoinPrereqRows(aj.missing).forEach((row) => {
      /* 完成的写绿色 ✓；没完成的是空心圆加文字的按钮，点了直达对应设置 */
      const el = document.createElement(row.ok ? "span" : "button");
      if (row.ok) el.className = "ok";
      else { el.type = "button"; el.dataset.missKey = row.key; }
      el.textContent = (row.ok ? "✓ " : "○ ") + row.label;
      wrap.appendChild(el);
    });
  }
  const feishuTip = $("#aj-feishu-tip");
  if (feishuTip) feishuTip.hidden = !!aj.feishu;
  const miss = autoJoinPrereqBanner(aj.missing);
  const missTip = $("#aj-missing-tip");
  if (missTip) {
    missTip.hidden = !miss;
    if (miss) {
      const txt = $("#aj-missing-text");
      const btn = $("#btn-aj-missing-go");
      if (txt) txt.textContent = miss.text;
      if (btn) {
        btn.textContent = miss.actionLabel;
        btn.dataset.missKey = miss.key;
      }
    }
  }
}

export function paintAutoJoinSettings() {
  const aj = S.autoJoin || {};
  const cfg = normalizeAutoJoinSettings(aj.settings);
  const isDemo = !!(aj.demo || S.demo);
  const sw = $("#aj-switch");
  if (sw) {
    if (sw.classList) sw.classList.toggle("off", !cfg.enabled);
    sw.setAttribute("aria-checked", cfg.enabled ? "true" : "false");
    sw.disabled = isDemo || (!cfg.enabled && Array.isArray(aj.missing) && aj.missing.length > 0);
  }
  const statusEl = $("#aj-status");
  if (statusEl) {
    const status = autoJoinStatusView(aj);
    statusEl.className = "adv-s " + status.tone;
    const txtEl = $("#aj-status-text");
    if (txtEl) txtEl.textContent = status.text;
  }
  paintAutoJoinTypes(cfg);
  paintAutoJoinGapAction(cfg, isDemo);
  const noCancel = $("#aj-skip-no-cancel");
  if (noCancel) noCancel.checked = !!cfg.skip_no_cancel;
  const limitSel = $("#aj-daily-limit");
  if (limitSel) limitSel.value = String(cfg.daily_limit || 0);
  const ptsSel = $("#aj-min-points");
  if (ptsSel) ptsSel.value = String(cfg.min_points || 0);
  paintAutoJoinPrereqs(aj);
  const dropBox = $("#aj-drop-confirm");
  if (dropBox) {
    const pickedLen = Array.isArray(aj.picked) ? aj.picked.length : 0;
    dropBox.hidden = !(aj.askDropOpen && cfg.enabled && pickedLen > 0);
    const dropTxt = $("#aj-drop-text");
    if (dropTxt) dropTxt.textContent = "还有 " + pickedLen + " 场规则已选的活动没进计划，关掉后不会再自动报它。";
  }
}

export function openAutoJoinConfirmDialog(types) {
  const dlg = $("#dlg-auto-join");
  if (!dlg) return;
  const typesEl = $("#dlg-aj-types");
  if (typesEl) typesEl.textContent = autoJoinConfirmTypesText(types);
  if (typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
  else dlg.setAttribute("open", "");
}

export function closeAutoJoinConfirmDialog() {
  const dlg = $("#dlg-auto-join");
  if (!dlg) return;
  if (typeof dlg.close === "function" && dlg.open) dlg.close();
  else dlg.removeAttribute("open");
}
