import { setRenderTickPort } from "../../shared/ports.js";
import { addLogFresh } from "./view-log.js";
import { api } from "./actions-bridge.js";
import { _monoMs, bnowS, businessNowMs, clockPopOpenNow } from "../clock/state.js";
import { leftOf, leftTextOf, stateOf } from "../list/state-labels.js";
import { S, SLEEP_GAP_MS, findItem, msg } from "./state-store.js";
import { cssEscape, durText, hm } from "./state-time.js";
import { addLog } from "./view-log.js";
import { paintList, paintRail } from "../list/view-list.js";
import { paintFreshness } from "../list/view-refresh.js";
import { canCancelNow } from "../plan/state-conflict.js";
import { isSoonCountdown } from "../list/state-timeline.js";
import { paintBanners } from "./view-banners.js";
import { paintClockPopTime } from "../clock/view-pop.js";
import { paintClockStatus } from "../clock/view.js";
import { paintCountdown, paintLed, paintRoute } from "../plan/view-led.js";
import { paintEditNote, paintRunPanel, paintSelected } from "../plan/view.js";
import { paintDock } from "../plan/view-dock.js";
import { paintLogin } from "../login/view.js";
import { runHeadKey } from "../plan/state-board.js";
import { RUNNING_STATUSES, taskDisplayDetail, taskDisplayLabel, taskModePrefix } from "../plan/state-task.js";

/* 每秒心跳：走字/增量重绘/睡眠检测 + doCheck 与错误人话。 */
let lastBeat = typeof _monoMs === "function" ? _monoMs() : Date.now();

/* 睡眠记账单独成函数：tick 里只留一行调用，窗口隐藏的判断不再把心跳函数撑过行数记录值。 */
function noteSleepGap(gap) {
  if (gap <= SLEEP_GAP_MS || S.sleepGap) return;
  S.sleepGap = gap;
  /* 记下睡眠窗口：这段时间里到点、没提交的场次在时刻表标「错过了」 */
  const nowS = bnowS();
  if (nowS !== null) S.sleepWindow = { from: nowS - gap / 1000, to: nowS };
  paintBanners();
}

function tick() {
  /* 模块图还没挂回 window（首秒心跳可能早于 main.js）：先不走字 */
  if (!window.__modulesReady) return;
  /* 心跳间隔用同源单调读数：系统墙钟跳变不得伪造/吞掉睡眠提示 */
  const monoMs = _monoMs();
  const gap = monoMs - lastBeat;
  lastBeat = monoMs;
  noteSleepGap(gap);
  if (document.hidden || S.windowHidden) return; /* 不可见时停走字；叫回由可见/焦点事件补拍 */
  paintFreshness();
  /* 顶栏时间只认业务北京时间：未知显示待校准，绝不拿系统时间顶上 */
  paintClockStatus();
  /* 详情卡每秒走字：文本与点阵同一份时间（clock-pop.js） */
  if (clockPopOpenNow()) paintClockPopTime();
  /* 胶囊每秒重画一次（自动登录中、条款门等状态随事件变化；不再显示剩余时间） */
  paintLogin();
  /* 某一行跨过边界（开放了、截止了）才整表重画；平时只改倒计时文字 */
  let dirty = false;
  S.rowStates.forEach((state, id) => {
    const item = findItem(id);
    if (item && stateOf(item) !== state) dirty = true;
  });
  /* 取消窗口开着的那一行过了报名截止：「可取消至」和按钮要收掉 */
  if (S.rowCancel) {
    S.rowCancel.forEach((open, id) => {
      const item = findItem(id);
      if (item && canCancelNow(item) !== open) dirty = true;
    });
  }
  if (dirty) {
    paintList();
  } else {
    S.rowEls.forEach((els, id) => {
      const item = findItem(id);
      if (!item) return;
      const left = leftOf(item);
      if (els.left) {
        const text = leftTextOf(item);
        if (els.left.textContent !== text) els.left.textContent = text;
        els.left.classList.toggle("is-soon", typeof isSoonCountdown === "function" ? isSoonCountdown(item, left) : (left !== null && left > 0 && left <= 600));
      }
      if (els.ago && left !== null && left <= 0 && !item.signed) els.ago.textContent = "已开放 " + durText(-left);
    });
  }
  const nowChip = document.querySelector("#rows [data-now]");
  if (nowChip) {
    /* 「现在」线只认业务北京时间：Date.now 是本机墙钟，绝不顶上（决策 012） */
    const bnForChip = businessNowMs();
    nowChip.textContent = bnForChip === null ? "待校准" : hm(bnForChip);
  }
  /* 阶段在秒与秒之间会变（开放那一刻、第一次真实提交）：变了才重画摘要，
   * 让标题与批次说法跟 LED/任务卡同步，不必每秒重建整块标题区。 */
  /* 标签在秒与秒之间也会变（离开放 5 秒变「即将开放」），一并算进重画条件 */
  const runPhase = S.busy ? runHeadKey() : null;
  if (runPhase !== S.lastRunPhase) {
    S.lastRunPhase = runPhase;
    paintSelected();
  }
  paintRail();
  /* 修改中「离最近一场开放只剩 X」要跟着走字 */
  if (S.editing) paintEditNote();
  paintCountdown();
  paintLed();
  paintRoute();
  /* 运行提醒与修改说明随时间变（离开放 100 秒那一刻）：和事件渲染调同一个 paintRunPanel，不另写一份 */
  if (S.busy) { paintRunPanel(); paintDock(); }
  /* 未终态任务行：每秒按同一份阶段解释走字。
   * 开放那一刻 preopen→preparing 时，标签与说明必须跟着改，
   * 不能初次渲染正确、下一秒又被原始 submitting 文案盖回去。 */
  if (S.plan.tasks.size) {
    const now = bnowS();   // 未校准传 null：任务卡显示等待/待确认，绝不猜已开放
    S.plan.tasks.forEach((task) => {
      if (RUNNING_STATUSES.indexOf(String(task.status)) < 0) return;
      const row = document.querySelector('.task-row[data-task-id="' + cssEscape(String(task.task_id)) + '"]');
      if (!row) return;
      const detail = row.querySelector(".task-detail");
      if (detail) detail.textContent = taskModePrefix(task) + taskDisplayDetail(task, now);
      const label = row.querySelector(".task-state");
      if (label) label.textContent = taskDisplayLabel(task);
    });
  }
}

/* GL01 又打开了一次：后端发现第二份程序启动，已把这个窗口切回前台，第二份随即退出。
 * 这里只出 note 档横幅和一条运行记录；payload.at（业务时钟秒，可为 null）界面不用——
 * 运行记录的时刻戳由 addLog 按本窗口的业务时钟自己盖。 */
function receiveSecondOpen() {
  S.secondOpen = true;
  addLogFresh("又打开了一次，已切回这个窗口");
  paintBanners();
}

function doCheck() {
  api("check").catch((err) => addLog("[X] 检查登录状态失败：" + msg(err)));
}

function stripLabel(label) { return String(label || "").replace(/^等待并抢报名[：:]\s*/, "").trim(); }

function cleanReason(reason) {
  let value = String(reason == null ? "" : reason).trim();
  for (let i = 0; i < 3; i += 1) {
    const next = value.replace(/^\[X\]\s*/, "").replace(/^没抢到[：:]\s*/, "").trim();
    if (next === value) break;
    value = next;
  }
  return value || "原因不明";
}

function grabHint(reason) {
  if (/名额|已满|满了|抢完/.test(String(reason))) return "名额被抢完了。等下一场，或换一个活动再试。";
  if (/还没|未开放|没放开|页面/.test(String(reason))) return "页面还没放开。点「刷新」确认开放时间，再试一次。";
  if (/登录|登陆|session|401|403|token/i.test(String(reason))) return "登录状态已失效。先点「登录」重新登录，再点「刷新」。";
  if (/网络|连接|超时|timeout|连不上|dns|ssl/i.test(String(reason))) return "连不上学校站点。检查校园网或代理，恢复后点「刷新」。";
  return "先点「刷新」看看列表，再重新选一次活动。";
}

function leftText(hours) { return hours >= 1 ? Math.round(hours) + " 小时" : Math.max(1, Math.round(hours * 60)) + " 分钟"; }

/* ---------------------------------------------------------------- 时间工具 */
/* 学校时间恒为 UTC+8：不跟随本机时区，也不因夏令时变化。
 * 界面上的「学校时刻」一律用这套格式化。 */

export { lastBeat, noteSleepGap, tick, receiveSecondOpen, doCheck, stripLabel, cleanReason, grabHint, leftText };

/* 渲染完补一拍心跳：渲染层不能反向 import 本模块，走端口。 */
setRenderTickPort(tick);
