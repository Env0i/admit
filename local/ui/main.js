import { backendEventsInstalled } from "./features/shell/actions-backend.js";
import { wired } from "./features/shell/actions-wire.js";
import { bootGuardInstalled } from "./features/shell/boot-guard.js";
import { $ } from "./shared/dom.js";
import { S } from "./features/shell/state-store.js";
import { api } from "./features/shell/actions-bridge.js";
import { msg } from "./features/shell/state-store.js";
import { addLog } from "./features/shell/view-log.js";
import { wireTour } from "./features/shell/actions-tour.js";
import { tick } from "./features/shell/actions-tick.js";
import { markTermsUnknown, openTerms } from "./features/terms/actions.js";
import { checkUpdate, startDownload, confirmDownload, launchInstaller, cancelDownload } from "./features/update/actions.js";
import { wireClockActions } from "./features/clock/actions.js";
import { render } from "./features/shell/actions-render.js";
import { clearSelection, wireRowActions } from "./features/list/actions-selection.js";
import { wireDescDialog } from "./features/list/actions-desc.js";
import { wireFilters } from "./features/list/actions-filters.js";
import { boot } from "./features/shell/actions-boot.js";
import { refresh } from "./features/list/actions-refresh.js";
import { startAutoRefresh } from "./features/list/actions-auto-refresh.js";
import { autoRefreshState } from "./features/list/state-refresh.js";
import { noteSignedTasks } from "./features/plan/actions-confirmed.js";
import { planConfirmedAt } from "./features/plan/state-confirmed.js";
import { planSyncContext } from "./features/plan/actions-sync.js";
import { closeStatusCards } from "./features/shell/view-status-cards.js";
/* 模块入口：全部界面脚本都已是模块。这里只做功能接线与启动顺序——
 * 后端事件对象由 actions-backend 先挂好，actions-wire 接普通按钮，boot-guard 随后
 * 包住 onBackend 排队；main.js 末尾置就绪标记、放出排队事件、启动手机面板。 */
import { loginEntry, wireRelogin } from "./features/login/actions-relogin.js";
import { startPhonePanel } from "./features/phone-access/actions-panel.js";
import { PhonePanel } from "./features/phone-access/state.js";
import { restoreEditedPlan, startPlan } from "./features/plan/actions-start.js";
import { confirmStopPlan, finishResult, modifyPlan, reselectFailed, stopPlan } from "./features/plan/actions-run.js";
import { bindPlaceToggle } from "./features/plan/actions-draft.js";
import { applyBand } from "./features/shell/view-band.js";
import { wireWindowClose } from "./features/shell/actions-window-close.js";
import { wireLogPanel } from "./features/shell/actions-log-panel.js";
import { wireHelp, wireDiagExport } from "./features/shell/actions-help.js";

import { wireSettings } from "./features/shell/actions-settings.js";
import { wireScore } from "./features/score/actions.js";
import { loadScheduleCache, wireSchedule } from "./features/schedule/actions.js";
import { loadAutoJoinState, wireAutoJoinSettings } from "./features/shell/actions-auto-join.js";
import { loadAutostartState, loadUnfinishedPlanNotice, wireAutostart } from "./features/shell/actions-autostart.js";
import { wireTourExit } from "./features/shell/actions-tour-exit.js";

wireFilters();
wireRowActions();
wireDescDialog();
wireClockActions();
/* 「检查登录」与顶栏「刷新」走同一轮（原型这只按钮接的就是 refresh）：先收起详情卡，
 * 再带新请求号发登录检查并重拉列表。不能只调一次不带请求号的后端检查：那样不进
 * 「检查中」、列表不动，点了看不出任何变化。 */
$("#btn-login-check").addEventListener("click", () => {
  closeStatusCards(false);
  refresh(false);
});
/* 条款门下的登录卡只留这一条路：先收起详情卡，再走统一的条款入口；
 * 条款框关掉后焦点回到登录胶囊（closeStatusCards 不抢焦点，交给 openTerms 的焦点归还）。 */
$("#btn-login-terms").addEventListener("click", () => {
  closeStatusCards(false);
  openTerms("banner", $("#pill"));
});
$("#btn-clear-plan").addEventListener("click", clearSelection);
wireSettings();
/* 我的二课：设置之后再接，点设置时由它的监听器先收起成绩单；两个抽屉同时只开一个。 */
wireScore();
wireSchedule();
wireAutoJoinSettings();
wireAutostart();
wireTourExit();
wireTour();
wireHelp();
wireDiagExport();
$("#btn-update-check").addEventListener("click", checkUpdate);
$("#btn-update-install").addEventListener("click", startDownload);
$("#btn-update-confirm").addEventListener("click", confirmDownload);
$("#btn-update-launch").addEventListener("click", launchInstaller);
$("#btn-update-cancel").addEventListener("click", cancelDownload);
/* 启动安装程序以后：「关闭本工具…」接到关窗对话框，由用户自己决定怎么退 */
$("#btn-update-close").addEventListener("click", () => api("ask_window_close").catch(() => {}));

/* 关闭事件可能在启动时已排队；先接好各按钮，再放出后端事件。 */
wireWindowClose();

/* 日志按钮先挂回状态入口再接线；偏好恢复仍由原有启动流程静默执行。 */
wireLogPanel();

/* 地点展开的点击绑定原来在 app.js 顶层，bindPlaceToggle 搬成模块后普通脚本阶段拿不到，
 * 原样挪到这里——先挂回再绑，宽窄档一致。 */
bindPlaceToggle();

/* 「登录 / 重新登录」先走重新登录对话框（三种情况）；对话框里保留「改用浏览器登录」。 */
$("#btn-login").addEventListener("click", loginEntry);
wireRelogin();
/* 计划栏的八个按钮：同一元素上各只有一个监听器，先后不变。 */
$("#btn-dock-start").addEventListener("click", startPlan);
$("#btn-modify").addEventListener("click", modifyPlan);
$("#btn-edit-restore").addEventListener("click", restoreEditedPlan);
$("#btn-reselect").addEventListener("click", reselectFailed);
$("#btn-finish").addEventListener("click", finishResult);
$("#btn-plan").addEventListener("click", startPlan);
$("#btn-stop").addEventListener("click", stopPlan);
$("#btn-stop-yes").addEventListener("click", confirmStopPlan);
/* 按窗口宽度分档的首次绘制（原来在 app.js 顶层，与其它顶层绑定同一批执行）。 */
applyBand();
/* 启动时要读的状态一律等桥接就绪：WebView 先注入 api 容器再注册方法，
 * 模块加载那一刻 window.pywebview 还不存在，这几处早读会静默落空、之后不再补，
 * 于是自动加入开关、自动启动行、上次没跑完的横幅都停在初始态（前面几处曾经如此）。
 * 条款没同意也照读：它们只读本机状态，不做学校动作。15 秒没等到桥接就不读，
 * 与 boot() 自己的失败口径一致。 */
function loadStartupState() {
  loadAutoJoinState();
  loadAutostartState();
  loadUnfinishedPlanNotice();
  loadScheduleCache();
}

boot().then((bridgeReady) => {
  if (!bridgeReady) return;
  loadStartupState();
}).catch((error) => {
  /* 启动链路整体失败同样没有条款依据：先按未知拦住学校动作再报错 */
  markTermsUnknown();
  addLog("[X] 界面初始化失败：" + msg(error));
  render();
});

/* 窗口从托盘叫回不一定发 visibilitychange：可见或拿到焦点都清掉后端隐藏标记并补一拍。
 * 隐藏期间不向后端轮询，自动启动因此没有新增对外通信。 */
function resumeWindow() {
  if (!S.windowHidden) return;
  S.windowHidden = false;
  tick();
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) resumeWindow(); });
window.addEventListener("focus", resumeWindow);
window.__modulesReady = true;
window.__replayBackendQueue();
/* 手机面板对象也挂在 window 上：契约与原生冒烟片段按全局名取它，模块间调用都走 import。 */
window.PhonePanel = PhonePanel;
startPhonePanel();
