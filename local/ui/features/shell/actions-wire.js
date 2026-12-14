import { verifyTask } from "../plan/actions.js";
import { autoRefreshTick } from "../list/actions-auto-refresh.js";
import { clearFilters, refresh } from "../list/actions-refresh.js";
import { ingestBootstrapPlan, planSyncContext, planSyncContextCurrent } from "../plan/actions-sync.js";
import { resyncClock } from "../clock/actions.js";
import { clockPopOpenNow } from "../clock/state.js";
import { toggleClockPop } from "../clock/view-pop.js";
import { clearSelection, handleAutoJoinBannerClick, tipGoSigned, toggleSelection } from "../list/actions-selection.js";
import { nextOpen } from "../list/state-filters.js";
import { loginEntry } from "../login/actions-relogin.js";
import { cancelTask, closeStopAsk, stopAskKey, stopAskOpen } from "../plan/actions-run.js";
import { placeTip, tipClose, tipLater, tipOpen, tipSoon, tipStay } from "../plan/view-conflict-tip.js";
import { paintChecks } from "../plan/view-draft.js";
import { api, hasBridge } from "./actions-bridge.js";
import { showHelp } from "./actions-help.js";
import { savePrefs } from "./actions-prefs.js";
import { closeSettings, openSettings, openSettingsSection } from "./actions-settings.js";
import { tick } from "./actions-tick.js";
import { tourSkip } from "./actions-tour-exit.js";
import { tourTrapTab } from "./actions-tour.js";
import { RELEASES_LATEST_URL, S, msg } from "./state-store.js";
import { applyBand, setPlanOpen } from "./view-band.js";
import { paintBanners } from "./view-banners.js";
import { helpStatus } from "./view-help.js";
import { addLog, copyLog } from "./view-log.js";
import { setResult } from "./view-result.js";
import { settingsOpen } from "./view-settings.js";
import { closeStatusCards, openStatusCard, statusCardOpen, wireStatusCards } from "./view-status-cards.js";
import { tourVisible } from "./view-tour.js";
import { acceptTerms, declineTerms, ensureLicenseText, openTerms, openTermsReader, recheckTerms, restoreTermsFocus, resumeTermsTour } from "../terms/actions.js";
import { applyTermsFooter, closeTermsIntroBox, closeTermsUpdateBox, reopenTermsBox, switchTermsDoc, termsCloseIntent } from "../terms/view.js";
import { $ } from "../../shared/dom.js";
/* 「不可加入」气泡：只有指针停在标签上（或聚焦标签）才开；扫过整行不弹，
 * 否则冲突行多时会一个接一个地冒。移开稍等收起；鼠标进了气泡就不收 */
$("#rows").addEventListener("mouseover", (event) => {
  const tag = event.target.closest(".state-clash");
  if (tag && tag.closest(".row")) tipSoon(tag.closest(".row").dataset.id);
  else tipLater();
});
$("#rows").addEventListener("mouseout", (event) => {
  if (event.target.closest(".state-clash")) tipLater();
});
$("#rows").addEventListener("mouseleave", () => tipLater());
$("#rows").addEventListener("focusin", (event) => {
  const tag = event.target.closest(".state-clash");
  const row = tag && tag.closest(".row");
  if (row) tipOpen(row.dataset.id);
});
$("#rows").addEventListener("focusout", (event) => {
  if (event.target.closest(".state-clash")) tipLater();
});
const cxTip = $("#cx-tip");
cxTip.addEventListener("mouseenter", () => tipStay());
cxTip.addEventListener("mouseleave", () => tipLater());
cxTip.addEventListener("focusin", () => tipStay());
cxTip.addEventListener("focusout", () => tipLater());
cxTip.addEventListener("click", (event) => {
  if (event.target.closest("[data-act='cx-go']")) tipGoSigned();
});
cxTip.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  event.preventDefault();
  event.stopPropagation();
  const id = S.tip.id;
  tipClose();
  const tag = id && S.rowEls.get(String(id)) && S.rowEls.get(String(id)).row.querySelector(".state-clash");
  if (tag && tag.focus) tag.focus();
});
$("#list").addEventListener("scroll", () => { if (S.tip.id) placeTip(); });
$("#btn-refresh").addEventListener("click", () => refresh(false));
/* 条款弹窗：同意 / 暂不使用 / 只读关闭 / 重新确认。TM01（decisions 014 修订）：
 * Esc 与右上角 X 只等于「关闭」（close 监听统一收口），拒绝只走「暂不使用」钮；
 * 保存中 Esc 被 cancel 明确拒绝；同意成功由 acceptTerms 自己走程序性关闭。
 * 全文阅读器只呈现全文（decisions 第 1 条）：旧的「要点⇄全文」切换钮已删，
 * 正文里的内联链接只负责切页签。 */
/* 方案 A：勾选是解锁「同意」的唯一前置；勾选态只活在这个弹窗实例里，
 * 不写 prefs、不写 ui.json——取消勾选立刻把同意按钮压回禁用。 */
$("#chk-terms-agree").addEventListener("change", () => applyTermsFooter());
  $("#tab-terms-agreement").addEventListener("click", function () { switchTermsDoc("agreement"); });
  $("#tab-terms-privacy").addEventListener("click", function () { switchTermsDoc("privacy"); });
  /* MIT 许可证：切换即懒加载（S.licenseText 已缓存/在途时是零请求） */
  $("#tab-terms-license").addEventListener("click", function () { switchTermsDoc("license"); ensureLicenseText(); });
  /* 正文/勾选行/第 3 条里的《用户协议》《隐私政策》《随包 LICENSE》内联链接：
   * 切到对应页签（全文常显）。preventDefault 同时拦下 label 把点击转成勾选翻转
   * 的默认行为——点链接不改变勾选状态，点链接外的文字照常 toggle。 */
  $("#dlg-terms").addEventListener("click", (event) => {
    const link = event.target.closest(".doc-link");
    if (!link) return;
    event.preventDefault();
    event.stopPropagation();
    const doc = link.getAttribute("data-doc");
    switchTermsDoc(doc);
    if (doc === "license") ensureLicenseText();
  });
  $("#btn-license-retry").addEventListener("click", () => ensureLicenseText(true));
$("#terms-toc").addEventListener("click", (event) => {
  const btn = event.target.closest("[data-toc]");
  if (!btn) return;
  const doc = document.querySelector(".terms-doc:not([hidden])");
  const heads = doc ? Array.from(doc.querySelectorAll(".terms-section > h3, .terms-section > h4")) : [];
  const head = heads[Number(btn.dataset.toc)];
  if (head && head.scrollIntoView) head.scrollIntoView({ block: "start" });
});
$("#btn-terms-accept").addEventListener("click", () => acceptTerms());
$("#btn-terms-decline").addEventListener("click", () => declineTerms());
/* 「设置 → 程序」里的查看条款：关闭后焦点回到这里，不把帮助弹出来 */
$("#btn-help-terms").addEventListener("click", () => openTerms("settings"));
$("#btn-terms-recheck").addEventListener("click", () => recheckTerms());
$("#btn-terms-close").addEventListener("click", () => {
  /* 只读查看的「关闭」：走原生关闭，由下面的 close 监听恢复来源焦点 */
  const dialog = $("#dlg-terms");
  if (dialog && dialog.open) dialog.close();
});
const termsDialog = $("#dlg-terms");
if (termsDialog) {
  /* 保存中的 Esc：cancel 明确拒绝（同意/暂不使用/X 已禁用）；其余按模式关闭 */
  termsDialog.addEventListener("cancel", (event) => {
    if (S.terms.saving) { event.preventDefault(); return; }
  });
  termsDialog.addEventListener("close", () => {
    /* 程序性关闭（同意成功/重新确认成功）已在各自路径处理焦点与引导 */
    if (S.terms.closeHandled) { S.terms.closeHandled = false; return; }
    /* 防御：保存中的关闭不该发生（cancel 已拦）；发生了也不记拒绝 */
    if (S.terms.saving) return;
    if (S.terms.unconfirmed) {
      /* 超时后关闭 = 离开待确认界面：不记成「同意未发生」，下次按 bootstrap 事实处理 */
      S.terms.unconfirmed = false;
      applyTermsFooter();
    }
    /* TM01（decisions 014 修订）：× 与 Esc 统一为「关闭」——未同意的关闭不再
     * 记成拒绝，拒绝只走「暂不使用」钮（declineTerms 自己落盘）。
     * FU01/TM08（decisions 第 1 条）：从小框进来的全文，×/Esc＝「回到原来的
     * 小框」（不等于拒绝）；条款流程还没结束，引导让位保持（回小框不恢复）；
     * 没有小框在等才走来源焦点恢复。 */
    if (termsCloseIntent() === "back" && reopenTermsBox()) {
      S.terms.xClose = "close";
      return;
    }
    S.terms.box = "";
    restoreTermsFocus();
    resumeTermsTour();
  });
}
/* 首次说明框（FU01）：勾选解锁「同意并继续」；「暂不使用」走 declineTerms；
 * 「现在就看」收起本框开全文（回小框由阅读器 close 监听按 xClose 收口）。 */
$("#chk-terms-intro-agree").addEventListener("change", () => applyTermsFooter());
$("#btn-terms-intro-accept").addEventListener("click", () => acceptTerms());
$("#btn-terms-intro-decline").addEventListener("click", () => declineTerms());
$("#dlg-terms-intro").addEventListener("click", (event) => {
  const more = event.target.closest("#btn-terms-intro-more");
  /* 「看详细说明」只翻 aria-expanded：按钮文字与六条显隐由 styles.css 跟着它走 */
  if (more) { more.setAttribute("aria-expanded", String(more.getAttribute("aria-expanded") !== "true")); return; }
  if (!event.target.closest("#btn-terms-intro-fulltext")) return;
  openTermsReader("intro");
});
const termsIntroDialog = $("#dlg-terms-intro");
if (termsIntroDialog) {
  /* FU01：Esc＝暂不使用（照原型键盘口径收进产品）；保存中照阅读器先拦；
   * 未确认＝离开待确认界面（不记拒绝，门禁保持），同阅读器 close 语义。 */
  termsIntroDialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    if (S.terms.saving) return;
    if (S.terms.unconfirmed) {
      S.terms.unconfirmed = false;
      applyTermsFooter();
      closeTermsIntroBox();
      S.terms.box = "";
      return;
    }
    declineTerms();
  });
}
/* 条款更新框（TM08）：无勾选门（原型 Main:881），「同意新版条款」打开即可点；
 * 「看完整条款」同首次说明框的入口——收本框、开全文、关全文回本框。 */
$("#btn-tu-accept").addEventListener("click", () => acceptTerms());
$("#btn-tu-decline").addEventListener("click", () => declineTerms());
$("#btn-tu-full").addEventListener("click", () => openTermsReader("update"));
const termsUpdateDialog = $("#dlg-terms-update");
if (termsUpdateDialog) {
  /* TM08：Esc＝暂不同意；保存中拦、未确认＝离开待确认界面，同上。 */
  termsUpdateDialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    if (S.terms.saving) return;
    if (S.terms.unconfirmed) {
      S.terms.unconfirmed = false;
      applyTermsFooter();
      closeTermsUpdateBox();
      S.terms.box = "";
      return;
    }
    declineTerms();
  });
}
/* 顶栏三张详情卡（时间 / 登录 / 手机）：悬停预览、点击固定、Esc 关闭 */
wireStatusCards();
$("#btn-settings").addEventListener("click", () => {
  /* 设置抽屉（views/settings.js）；没有抽屉的旧资源回退到帮助，不让按钮点了没反应 */
  if (typeof openSettings === "function") openSettings();
  else showHelp();
});
/* 中、窄档：计划条的「查看计划」打开计划栏，「返回列表」收起；「开始」与计划栏主按钮同一路径 */
$("#btn-dock-open").addEventListener("click", () => setPlanOpen(true));
$("#btn-plan-back").addEventListener("click", () => setPlanOpen(false));
$("#btn-policy").addEventListener("click", () => {
  const box = $("#policy-edit");
  const open = !!box.hidden;
  box.hidden = !open;
  $("#btn-policy").setAttribute("aria-expanded", open ? "true" : "false");
  $("#btn-policy").textContent = open ? "收起" : "修改";   /* 原型 policyBtn */
});
window.addEventListener("resize", () => { applyBand(); if (S.tip.id) placeTip(); });
/* 计划栏里的就地动作：移除一场、开始前提醒的「去保存 / 去安装」、「还差一步」和运行中提醒的按钮 */
$("#plan-tickets").addEventListener("click", (event) => {
  const btn = event.target.closest("[data-remove]");
  if (btn) toggleSelection(btn.dataset.remove, false);
});
$("#board").addEventListener("click", (event) => {
  const btn = event.target.closest("#plan-prewarn [data-act], #plan-why [data-act], #run-warn [data-act]");
  if (!btn) return;
  const act = btn.dataset.act;
  if (act === "go-cred") openSettingsSection("login");
  else if (act === "go-ocr") openSettingsSection("adv");
  else if (act === "login") loginEntry();
  else if (act === "refresh") refresh(false);
  else if (act === "clock-open") openStatusCard("clock", true);
  /* 「还差一步：北京时间还没校准」的「重新校准」直接触发校准（原型 blockers 的 syncClock） */
  else if (act === "clock-sync") resyncClock();
  else if (act === "terms-open") openTerms("banner", btn);
});
$("#btn-log-folder").addEventListener("click", () => api("open_data")
  .then((res) => addLog("数据目录：" + ((res && res.path) || "已打开")))
  .catch((err) => addLog("[X] 打不开数据目录：" + msg(err))));
$("#btn-log-copy").addEventListener("click", () => copyLog());
/* 计划栏的快捷「登录」已删：没登录时由「还差一步：还没有登录」的「去登录」打开登录对话框 */
$("#btn-board-pick").addEventListener("click", () => {
  const id = nextOpen().bestId;
  if (id) toggleSelection(id, true);
});
/* 大屏「时间待校准」的唯一恢复入口：打开现有时间详情，不新增第二个校准入口 */
$("#board-text").addEventListener("click", (event) => {
  const target = event.target;
  if (target && target.closest && target.closest("[data-open-clock]")) toggleClockPop();
});
/* 停止确认弹层（整窗遮罩）：只有「停止计划」才真正停止；Esc/继续计划只关弹层 */
$("#btn-stop-keep").addEventListener("click", () => closeStopAsk(true));
$("#plan-tasks").addEventListener("click", (event) => {
  const button = event.target.closest(".task-cancel");
  if (button) cancelTask(button.dataset.taskId);
  const verify = event.target.closest(".task-verify");
  if (verify) verifyTask(verify.dataset.taskId);
});
$("#banners").addEventListener("click", (event) => {
  if (handleAutoJoinBannerClick(event)) return;   /* 自动加入通知的按钮交给模块 */
  if (event.target.closest('[data-act="sleep-ok"]')) {
    S.sleepGap = 0;
    paintBanners();
  }
  if (event.target.closest('[data-act="second-ok"]')) {
    S.secondOpen = false;
    paintBanners();
  }
  if (event.target.closest('[data-act="migrated-ok"]')) {
    /* MG01「知道了」：只收本次运行内的横幅，不落盘（S 只存内存） */
    S.migrationDismissed = true;
    paintBanners();
  }
  if (event.target.closest('[data-act="runtime-refresh"]')) {
    /* 横幅上的「重新检查」= 一次完整刷新：check 事件带回组件结论，恢复即撤横幅 */
    refresh(false);
  }
  if (event.target.closest('[data-act="net-recheck"]')) {
    /* 断网横幅的「重新检测」：重读 navigator.onLine（原型 Main.dc.html:1702 的
     * netRecheck 只改网络状态并写运行记录，不自动刷新 —— 刷新由用户自己点）。 */
    if (navigator.onLine) {
      S.online = true;
      addLog("[OK] 网络已恢复");
      paintBanners();
      paintChecks();
    }
  }
  if (event.target.closest('[data-act="login"]')) loginEntry();
  if (event.target.closest('[data-act="clock-open"]')) openStatusCard("clock", true);
  const termsBtn = event.target.closest('[data-act="terms-open"]');
  if (termsBtn) {
    /* 条款横幅的「查看条款」：拒绝后的再同意入口，也是唯一入口；记住被点
     * 的按钮，关闭后焦点回到它（入口被重画消失就落回 #btn-help） */
    openTerms("banner", termsBtn);
  }
});
$("#headed").addEventListener("change", (event) => savePrefs({ headed: event.target.checked }));
/* 计划级重试策略：改完即存偏好，下一个计划生效（运行中的计划不受影响） */
function setRetryPolicy(patch) {
  Object.assign(S.retryPolicy, patch);
  savePrefs({ retry_policy: Object.assign({}, S.retryPolicy) });
}
$("#retry-for").addEventListener("change", (event) => {
  /* 选项表以 S.retryOptions.choices 为唯一口径（store.js 的注释已写明不各自维护
   * 第二套清单）：之前这里硬编码 ["120","600","1800","3600","0"]，漏了 -1 自动延长，
   * 选中会被当成非法值回滚成原值。 */
  const choices = (S.retryOptions && S.retryOptions.choices) || [];
  const picked = choices.filter((c) => String(c.value) === event.target.value)[0];
  if (picked) {
    setRetryPolicy({ retry_for_s: picked.value });
  } else {
    event.target.value = String(S.retryPolicy.retry_for_s);
  }
});
$("#max-attempts").addEventListener("change", (event) => {
  const value = Math.floor(Number(event.target.value));
  if (Number.isFinite(value) && value >= 0 && String(value).length <= 4) {
    setRetryPolicy({ max_attempts: value });
  } else {
    event.target.value = String(S.retryPolicy.max_attempts);
  }
});
$("#btn-log-clear").addEventListener("click", () => { $("#log").textContent = ""; $("#log-last").textContent = "还没有记录"; });
/* 五步引导：跳过/上一步/下一步；说明页重播入口；GitHub 最新版本外链（点击才打开） */
$("#btn-help-latest").addEventListener("click", () => {
  /* 用户点击才打开外链：后端用系统默认浏览器打开固定的 releases/latest 地址；
   * 打不开时把地址摆成可选文本（局部反馈），不在 WebView 里跳转 */
  helpStatus("");
  api("open_latest_release").then((res) => {
    if (!res || res.ok === false) {
      helpStatus("发布页没能打开（系统浏览器可能被拦）。地址：" + RELEASES_LATEST_URL, "warn");
    }
  }).catch((err) => {
    helpStatus("发布页没能打开：" + msg(err) + "。地址：" + RELEASES_LATEST_URL, "warn");
  });
});
$("#btn-help-data").addEventListener("click", () => {
  helpStatus("");
  api("open_data")
    .then((res) => {
      /* 成功时**不进 help-status**：那块是错误/警告位，塞成功信息会把「出错」的
         语义冲淡（既有契约也明确要求成功时保持隐藏）。路径写回说明正文里，
         用户既能看见又能选中复制，下次也不用再点一遍。 */
      const line = $("#help-data-path");
      if (line && res && res.path) line.textContent = "数据目录：" + res.path;
    })
    .catch((err) => {
      helpStatus("打不开数据目录：" + msg(err) + "。可以先再试一次，或在系统里手动打开本机数据目录。", "bad");
    });
});
$("#empty-action").addEventListener("click", () => {
  /* 只按 paintEmpty 写下的动作意图分派：
   * 「有缓存 + 列表失败」的空态写的是 refresh，不能被 items.length 猜成清筛选。 */
  const intent = $("#empty-action").dataset.action;
  if (intent === "clear-filters") clearFilters();
  else if (intent === "terms-open") openTerms("banner", true);
  else refresh(false);
});

/* 依次：关引导 → 关浮层 → 退输入 → 收起结论 → 清空选择；弹窗由浏览器自己收 */
function escapeChain(event, typing) {
  if (tourVisible()) { tourSkip(); return; }
  /* 原因气泡开着时 Esc 先收它（鼠标悬停打开的气泡焦点不在标签上） */
  if (S.tip.id) { tipClose(); return; }
  /* 逐层关闭：详情卡 → 对话框（浏览器自己收）→ 设置抽屉 */
  if (statusCardOpen() || clockPopOpenNow()) { closeStatusCards(true); return; }
  if (typeof settingsOpen === "function" && settingsOpen()) { closeSettings(true); return; }
  /* 「我的二课」抽屉与课表页的 Esc 由各自编排层自己收；这里先执行，不能顺手清空勾选 */
  if (S.score.open) return;
  if (S.schedule.open) return;
  if (typing) { event.target.blur(); return; }
  if (!$("#result").hidden) { setResult(null); return; }
  if (S.selected.size && !S.busy) clearSelection();
}

document.addEventListener("keydown", (event) => {
  /* 打开的条款弹窗独占键盘——第一道判断，在引导/搜索处理之前：Enter/Esc/
   * Ctrl+F/`/` 不穿透到背景业务（不开始计划、不清选择、不抢搜索框），Tab、
   * 按钮激活与正常重载交给浏览器原生；保存中的 Esc 由 dialog 的 cancel 拦。
   * FU01/TM08（UI_SPEC §5.13 第 2 条）：两个条款小框同样独占键盘——Esc 的
   * 拒绝语义由各自 dialog 的 cancel 监听处理（原生 Esc→cancel），这里只负责
   * 不让背景快捷键（F5/Ctrl+F//）穿透到模态背后的业务。 */
  const termsDlg = $("#dlg-terms");
  if (termsDlg && termsDlg.open) return;
  if (["#dlg-terms-intro", "#dlg-terms-update"].some((sel) => {
    const box = $(sel); return !!box && box.open;
  })) return;
  if (event.key === "F5") { event.preventDefault(); refresh(false); return; }
  const typing = event.target.closest && event.target.closest("input, select, textarea");
  /* 引导可见时键盘约束在卡片内：Esc=跳过、Tab 在卡片按钮间循环，
   * 背景 Ctrl+F / `/` / Enter 不移焦点、不触发开始计划；
   * 计划运行把引导暂停（tourVisible=false）时全部放行——停止操作不受影响。 */
  if (tourVisible()) {
    if (event.key === "Escape") { event.preventDefault(); tourSkip(); return; }
    if (event.key === "Tab") { tourTrapTab(event); return; }
    if ((event.ctrlKey && (event.key === "f" || event.key === "F")) ||
        (event.key === "/" && !typing)) { event.preventDefault(); return; }
    if (event.key === "Enter" && !typing) {
      const inCard = event.target.closest && event.target.closest("#tour-card");
      if (!inCard) { event.preventDefault(); return; }   /* 背景回车不开始计划 */
      return;   /* 卡片内回车：交给按钮原生激活（click 监听照常触发） */
    }
  }
  /* 停止确认弹层打开时键盘只属于它：Esc 关弹层，Tab 在两个按钮间循环，
   * 其余（Enter、Ctrl+F、/）不穿透到背景；Esc/「继续计划」=不停止 */
  if (stopAskOpen()) { stopAskKey(event); return; }
  /* 帮助弹窗独占 Enter/Esc，避免误触背景。 */ if ((event.key === "Enter" || event.key === "Escape") &&
      ["#help"].some((sel) => { const d = $(sel); return !!d && d.open; })) {
    return;
  }
  /* Ctrl+F 或 / 跳到搜索框；课表页开着时不把焦点跳到背后的 #q。 */
  if ((event.ctrlKey && (event.key === "f" || event.key === "F")) || (event.key === "/" && !typing)) {
    event.preventDefault();
    if (S.schedule.open) return;
    $("#q").focus();
    $("#q").select();
    return;
  }
  /* Enter 不再开始计划（决策 014 的 2026-12-13 修订）：只能点「开始报名计划」，免得焦点落在空白处时误触 */
  if (event.key === "Escape") escapeChain(event, typing);
});

window.addEventListener("online", () => { S.online = true; paintBanners(); paintChecks(); });
window.addEventListener("offline", () => { S.online = false; paintBanners(); paintChecks(); });

document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  tick();
  if (!hasBridge()) return;
  /* 回复前事件可能已推进新计划：用发出时的归属上下文决定是否同步空闲忙态 */
  const windowSync = planSyncContext();
  api("bootstrap").then((info) => {
    if (info) {
      ingestBootstrapPlan(info, planSyncContextCurrent(windowSync));
    }
    /* 窗口变为可见：隐藏期间错过的那次自动刷新在这里由 autoRefreshTick 补上，不再无条件重复发起 */
    autoRefreshTick().catch(() => {});
  }).catch(() => { autoRefreshTick().catch(() => {}); });
});

setInterval(() => tick(), 1000);

export const wired = true;
