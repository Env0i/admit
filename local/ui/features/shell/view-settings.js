import { $ } from "../../shared/dom.js";
import { S } from "./state-store.js";
import { termsAccepted } from "../terms/state.js";

/* 设置抽屉（决策 011 修订、014）：右侧抽屉，顶部分组跳转（高级功能 / 登录 / 程序）。
 * 需要动手的恢复动作都在这里：手机访问、验证码识别、保存的账号与自动登录、关闭窗口方式、
 * 版本与更新、本机数据、条款与隐私（含撤回同意）。帮助只做解释。
 * 这里只读后端快照（PhonePanel.state.advanced / bootstrap），不自己推断组件或条款状态。 */
function settingsOpen() {
  /* 以自己记的开合为准：Esc 逐层关闭时不能把「没打开」误判成打开、去抢别人的焦点 */
  return !!S.settingsOpen;
}

/* 关闭窗口时：每次询问 / 最小化 / 隐藏到后台 / 直接退出（写 ui.json 的 window.close_action） */
function paintClosePref() {
  const select = $("#close-pref");
  if (!select) return;
  const action = String(((S.prefs || {}).window || {}).close_action || "");
  select.value = ["minimize", "hide", "exit"].indexOf(action) >= 0 ? action : "ask";
}

/* 条款与隐私：同意了哪一版、什么时候；没同意时写清停用了什么。计划运行中不能撤回。
 * 已同意句照原型（TM10，Main:3110）：有同意时间写「已在 MM-DD HH:mm 同意 <版本> 版。」，
 * 没有时间写「已同意 <版本> 版。」；句尾跟句内链接钮「撤回同意」（TM10，Main:2492）。 */
/* 确认条开合的唯一位：点「撤回同意」置真、点「先不撤回」/「确认撤回」/关抽屉置假。
 * paintTermsRow 只读它——展开时藏句内链接钮（TM10，原型 canWithdraw 含 !termsWAsk，Main:2491），
 * 避免句子还挂着「撤回同意」、下面却已展开确认条的两处状态打架。 */
let termsWithdrawAskOpen = false;

/* 唯一的写入口：跨模块写本文件的模块级状态必须走函数，不能给 import 绑定赋值
 * （ESM 导入是只读绑定，直接赋值会抛 Assignment to constant variable）。 */
function setTermsWithdrawAsk(open) {
  termsWithdrawAskOpen = !!open;
}

/* 同意时间拼「MM-DD HH:mm」（TM10，格式同 views/update.js 的 formatCheckedAt，UP03 定的连字符）。
 * 后端存的是「YYYY-MM-DD HH:MM:SS」文本（ui.json terms_accepted_at），直接截取月日时分，
 * 不 new Date 解析；格式对不上按没有时间处理，句子写「已同意 <版本> 版。」。 */
function formatAcceptedAt(stamp) {
  const s = String(stamp || "");
  return /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(s) ? s.slice(5, 16) : "";
}

function paintTermsRow() {
  const line = $("#settings-terms-state");
  const withdraw = $("#btn-terms-withdraw");
  if (!line || !withdraw) return;
  const terms = S.terms || {};
  const accepted = typeof termsAccepted === "function" ? termsAccepted() : false;
  const sumRow = $("#terms-summary-row");
  if (sumRow) sumRow.className = accepted ? "adv-s green" : "adv-s amber";
  const sumText = $("#terms-summary-text");
  if (sumText) sumText.textContent = accepted ? "已同意当前条款" : "还没有同意当前条款";
  line.textContent = accepted
    ? (formatAcceptedAt(terms.acceptedAt)
      ? "已在 " + formatAcceptedAt(terms.acceptedAt) + " 同意 " + terms.version + " 版。"
      : "已同意 " + terms.version + " 版。")
    : "还没有同意这一版：登录、登录检查、自动登录、刷新活动和开始计划都已停用。";
  withdraw.hidden = !accepted || termsWithdrawAskOpen;
  withdraw.disabled = !!S.busy;
  withdraw.title = S.busy ? "计划运行中不能撤回，先停止计划" : "撤回同意（保存的账号和登录信息不会删除）";
  /* 原因也写在句子下方（TM11，原型 Main:2490 withdrawBlocked 注）：悬停提示在触控板和键盘操作里看不到。 */
  const why = $("#terms-withdraw-why");
  if (why) why.hidden = !(accepted && S.busy);
}

/* 分段导航标出当前所在段（2026-12-14）：取最后一个标题已滚到抽屉顶部的分组；滚到底算最后一段。
 * 点分组按钮跳过去时传入该段并记下滚动位置——短段跳不到顶，不能让位置推算把它标成别的段；之后用户一滚动就回到推算。 */
let pinnedSection = null;

function markSettingsSection(prefer) {
  const body = $("#settings-body");
  const nav = document.querySelector(".set-nav");
  if (!body || !nav || !body.getBoundingClientRect || !nav.querySelectorAll || !settingsOpen()) return;
  const box = body.getBoundingClientRect();
  if (!(box.height > 0)) return;
  const btns = Array.from(nav.querySelectorAll("[data-sec]"));
  if (!btns.length) return;
  if (typeof prefer === "string" && prefer) pinnedSection = { sec: prefer, top: body.scrollTop };
  else if (pinnedSection && Math.abs(body.scrollTop - pinnedSection.top) > 1) pinnedSection = null;
  let cur = btns[0].dataset.sec;
  if (pinnedSection) cur = pinnedSection.sec;
  else if (body.scrollTop > 0 && body.scrollTop + body.clientHeight >= body.scrollHeight - 2) cur = btns[btns.length - 1].dataset.sec;
  else {
    const line = box.top + 48;
    btns.forEach((btn) => {
      const head = $("#set-" + btn.dataset.sec);
      if (head && head.getBoundingClientRect && head.getBoundingClientRect().top <= line) cur = btn.dataset.sec;
    });
  }
  btns.forEach((btn) => {
    if (btn.dataset.sec === cur) btn.setAttribute("aria-current", "true");
    else if (btn.removeAttribute) btn.removeAttribute("aria-current");
  });
}

export { settingsOpen, paintClosePref, termsWithdrawAskOpen, setTermsWithdrawAsk, formatAcceptedAt, paintTermsRow, markSettingsSection };
