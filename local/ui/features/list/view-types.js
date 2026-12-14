import { $ } from "../../shared/dom.js";
import { S } from "../shell/state-store.js";
/* 筛选胶囊条（原型 FilterBar 画板）呈现：四个胶囊的当前值与生效态、单选菜单勾选态、
 * 「全部清除」显隐、排序按钮文字，以及其中最复杂的一段——活动类型多选菜单。
 * 函数名沿用历史挂回名 paintTypeFilters（legacy-globals.js 挂回，controllers/refresh.js
 * 这类普通脚本只能经挂回名调用它）；菜单的开合状态归 actions-filters.js 管，这里不碰。 */
import { availableTypes, normalizeTypeFilter } from "./state-types.js";

const TIME_LABELS = { all: "全部", today: "今天", week: "7 天内" };
const FLAG_LABELS = { all: "全部", yes: "需要", no: "无需" };

function typeValueText(selected) {
  const list = normalizeTypeFilter(selected);
  if (!list.length) return "全部";
  return list.length === 1 ? list[0] : list[0] + " 等 " + list.length + " 类";
}

/* 胶囊生效（偏离默认）时变蓝加粗并露出 ×，可访问名称带当前值，× 只撤这一项 */
function paintCapsuleState(capsuleId, clearId, label, value, on) {
  $("#" + capsuleId).classList.toggle("on", on);
  const clear = $("#" + clearId);
  clear.hidden = !on;
  if (on) clear.setAttribute("aria-label", "去掉条件：" + label + " " + value);
}

function paintCapsules() {
  const time = TIME_LABELS[S.filter.time] || "全部";
  const checkin = FLAG_LABELS[S.filter.checkin] || "全部";
  const checkout = FLAG_LABELS[S.filter.checkout] || "全部";
  const types = typeValueText(S.filter.types);
  $("#fc-time-value").textContent = time;
  $("#fc-checkin-value").textContent = checkin;
  $("#fc-checkout-value").textContent = checkout;
  $("#fc-types-value").textContent = types;
  paintCapsuleState("fc-time", "fc-time-x", "开放时间", time, S.filter.time !== "all");
  paintCapsuleState("fc-checkin", "fc-checkin-x", "签到", checkin, S.filter.checkin !== "all");
  paintCapsuleState("fc-checkout", "fc-checkout-x", "签退", checkout, S.filter.checkout !== "all");
  paintCapsuleState("fc-types", "fc-types-x", "活动类型", types, normalizeTypeFilter(S.filter.types).length > 0);
}

function paintMenuChecks(selector, current) {
  document.querySelectorAll(selector + " [data-value]").forEach((item) => {
    item.setAttribute("aria-checked", item.dataset.value === current ? "true" : "false");
  });
}

function paintSingleMenus() {
  paintMenuChecks("#time", S.filter.time);
  paintMenuChecks("#checkin", S.filter.checkin);
  paintMenuChecks("#checkout", S.filter.checkout);
}

function paintSortButton() {
  $("#sort-label").textContent = S.filter.sort === "name" ? "按活动名" : "按开放时间";
}

/* 有任一筛选条件生效时行尾出现「全部清除」；它只重置时间、签到、签退与类型四项 */
function paintClearAll() {
  const on = S.filter.time !== "all" || S.filter.checkin !== "all" || S.filter.checkout !== "all"
    || normalizeTypeFilter(S.filter.types).length > 0;
  $("#fbar-clear").hidden = !on;
}

function makeTypeBtn(label, on) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "ck" + (on ? " on" : "");
  btn.dataset.type = label;
  btn.setAttribute("role", "menuitemcheckbox");
  /* aria-pressed 保留给按 data-type 数子项的既有契约测试；菜单语义走 aria-checked */
  btn.setAttribute("aria-pressed", on ? "true" : "false");
  btn.setAttribute("aria-checked", on ? "true" : "false");
  btn.textContent = label;
  return btn;
}

/* 类型多选菜单：选项列表 + 底部一行（左侧已选计数、右侧「清空」）。都是菜单容器的
 * 平铺子节点，且只在节点属性上动手——测试沙箱按需造桩，造出来的元素不挂子节点。
 * 只重画内容，不碰容器的 hidden：显隐归 actions-filters.js 的开合记账（原型 FilterBar
 * 也是 sc-if c.open 一台状态机管菜单），重画随手翻开会把收着的菜单弹回屏幕上。
 * 没有可选类型时胶囊照常在（原型 fChips 里类型胶囊无条件渲染），菜单里只是没有选项。 */
function paintTypesMenu() {
  const box = $("#more-types");
  if (!box) return;
  const selected = normalizeTypeFilter(S.filter && S.filter.types);
  const types = availableTypes(S.items, selected);
  while (box.firstChild) box.removeChild(box.firstChild);
  types.forEach((tp) => box.appendChild(makeTypeBtn(tp, selected.indexOf(tp) >= 0)));
  /* 底注用 p：测试沙箱按标签缓存元素桩，addLog 的日志行同用 div，两条路径
   * 共享同一个桩会把刚写进日志行的文字盖掉（worker 成功只记一条的用例踩过）。 */
  const note = document.createElement("p");
  note.className = "fm-f";
  note.textContent = selected.length ? "已选 " + selected.length + " 类，可以多选" : "可以多选";
  box.appendChild(note);
  const clear = document.createElement("button");
  clear.type = "button";
  clear.className = "fm-clear";
  clear.dataset.typeClear = "1";
  clear.textContent = "清空";
  box.appendChild(clear);
}

export function paintTypeFilters() {
  paintCapsules();
  paintSingleMenus();
  paintTypesMenu();
  paintSortButton();
  paintClearAll();
}
