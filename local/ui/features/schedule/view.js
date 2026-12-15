import { $ } from "../../shared/dom.js";
import { S, findItem } from "../shell/state-store.js";
import { esc } from "../shell/state-time.js";
import { SCHED_SPAN_MIN, activityScheduleKind, cardScheduleHint, findScheduleClashes, schedActivityLabel, schedChartModel, schedLabelAtEnd, schedLabelKey, schedMinClock, schedPeriodText, schedResolveWeek, schedUpdateLabel, schedValidWeek, schedWeekMonday, weekPickerCells } from "./state.js";

/* 课表视图层：卡片第四行 HTML、整页头部与运行图、选周弹层、票签与课块小卡、七种状态画面。
 * 只读 S 与状态层推导、写 DOM；不发桥接请求、不引 actions 层。
 * @author Env0i
 */

const SCHED_CHECK_SVG = '<svg class="sched-ok" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
const SCHED_WARN_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 8v5M12 16.5v.5"/><circle cx="12" cy="12" r="9"/></svg>';
const SCHED_CAL_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16"/></svg>';

const SCHED_AXIS_HOURS = [
  [0, "08"], [60, "09"], [120, "10"], [180, "11"], [240, "12"], [300, "13"], [360, "14"],
  [420, "15"], [480, "16"], [540, "17"], [600, "18"], [660, "19"], [720, "20"], [780, "21"],
];
const SCHED_AXIS_PERIODS = [
  [20, 65, "1"], [75, 120, "2"], [140, 185, "3"], [195, 240, "4"],
  [360, 405, "5"], [415, 460, "6"], [480, 525, "7"], [535, 580, "8"],
  [630, 675, "9"], [685, 730, "10"],
];

/* 卡片第四行（U5）：只对已勾选、计划里、已报名的活动出撞课或未查提示。 */
export function cardScheduleHtml(item) {
  const hint = cardScheduleHint(item, S.schedule);
  if (!hint) return "";
  const icon = hint.kind === "hit" ? SCHED_WARN_SVG : SCHED_CAL_SVG;
  const wkAttr = hint.week ? ' data-sched-week="' + hint.week + '"' : "";
  const dayAttr = hint.day ? ' data-sched-day="' + esc(hint.day) + '"' : "";
  return '<div class="sched-c4 ' + hint.kind + '">' + icon + "<span>" + esc(hint.text) + "</span>"
    + '<button class="sched-c4-btn" type="button" data-sched-open="1"' + wkAttr + dayAttr + ">"
    + esc(hint.action) + "</button></div>";
}

function schedPaintLed(week, dim) {
  const host = $("#sched-led");
  const sr = $("#sched-wk-sr");
  const text = week ? String(week) : "—";
  if (sr) sr.textContent = text;
  if (!host) return;
  if (window.LED_UI && typeof window.LED_UI.renderLed === "function") {
    window.LED_UI.renderLed(host, week ? String(week) : "--", dim ? "dim" : "amber");
  } else {
    host.textContent = text;
  }
}

function schedRangeText(week, data, isCurrent) {
  const mon = schedWeekMonday(week, data);
  if (!mon) return isCurrent ? "本周" : "";
  const m = mon.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return "";
  const sunMs = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) + 6 * 86400000;
  const sun = new Date(sunMs);
  const sunStr = String(sun.getUTCMonth() + 1).padStart(2, "0") + "-" + String(sun.getUTCDate()).padStart(2, "0");
  return "<b>" + esc(mon.slice(5)) + "</b> 至 <b>" + esc(sunStr) + "</b>" + (isCurrent ? "，本周" : "");
}

function schedSummaryHtml(model) {
  if (!model) return { html: "", dim: true, chipsHtml: "" };
  const head = model.isCurrentWeek ? "本周" : "第 " + model.week + " 周";
  if (model.courseCount === 0) {
    const range = model.monday.slice(5) + " 至 " + model.sunday.slice(5) + "，";
    return { html: esc(range) + "这一周没课。", dim: true, chipsHtml: "" };
  }
  const base = head + " <b>" + model.courseCount + "</b> 次课，共 <b>" + model.periodCount + "</b> 节。";
  if (!model.weekClashes.length) return { html: base, dim: false, chipsHtml: "" };
  if (model.weekClashes.length === 1) {
    const one = model.weekClashes[0];
    const first = one.clashes[0];
    const kindWord = one.kind === "got" ? "已报名的" : (one.kind === "plan" ? "计划里的" : "勾选的");
    const more = one.clashes.length > 1 ? "等 " + one.clashes.length + " 门课" : "";
    return {
      html: base + '<span class="sched-clash">' + esc(kindWord) + "「" + esc(one.item.name) + "」和"
        + esc(first.weekday + first.periodText) + "「" + esc(first.name) + "」" + esc(more)
        + "重叠 " + first.minutes + " 分钟。</span>",
      dim: false, chipsHtml: "",
    };
  }
  const chips = model.weekClashes.map((entry) => {
    const first = entry.clashes[0];
    return '<button class="sched-chip" type="button" data-sched-jump-day="' + esc(first.date) + '">'
      + esc(first.weekday + " " + entry.item.name + "，" + first.minutes + " 分钟") + "</button>";
  }).join("");
  return {
    html: head + " <b>" + model.courseCount + '</b> 次课。<span class="sched-clash">有 <b>'
      + model.weekClashes.length + "</b> 场活动撞课，点一下跳到那一天：</span>",
    dim: false, chipsHtml: chips,
  };
}

function schedPaintHead(state, week, model) {
  const data = state.data || {};
  const curWeek = schedValidWeek(data.current_week);
  const isCurrent = !!(week && curWeek && week === curWeek);
  const prev = $("#btn-sched-prev");
  const next = $("#btn-sched-next");
  const back = $("#btn-sched-today");
  const range = $("#sched-range");
  const updated = $("#sched-updated");
  const queryBtn = $("#btn-sched-query");
  if (prev) prev.disabled = !!state.loading || !week || week <= 1;
  if (next) next.disabled = !!state.loading || !week || week >= 22;
  if (back) back.hidden = !(curWeek && week && week !== curWeek);
  if (range) range.innerHTML = schedRangeText(week, data, isCurrent);
  if (updated) {
    updated.textContent = state.loading ? "正在查…"
      : (model ? schedUpdateLabel(model.fetchedAt, data.today) : "");
  }
  if (queryBtn) {
    queryBtn.disabled = !!state.loading;
    queryBtn.hidden = state.error === "unconfigured" || data.configured === false || state.error === "no_student";
  }
  schedPaintLed(week, !!state.loading || !week);
  const sum = $("#sched-sum");
  const chips = $("#sched-chips");
  const info = schedSummaryHtml(model);
  if (sum) {
    sum.innerHTML = info.html;
    sum.classList.toggle("dim", !!info.dim);
    sum.hidden = !info.html;
  }
  if (chips) {
    chips.innerHTML = info.chipsHtml;
    chips.hidden = !info.chipsHtml;
  }
}

function schedAxisHtml() {
  const hours = SCHED_AXIS_HOURS.map((pair) => '<span class="sched-h' + (pair[0] === 780 ? " last" : "")
    + '" style="--a:' + pair[0] + '">' + pair[1] + "</span>").join("");
  const periods = SCHED_AXIS_PERIODS.map((p) => '<span class="sched-p" style="--a:' + p[0] + ";--b:" + p[1] + '">' + p[2] + "</span>").join("");
  return '<div class="sched-axis"><span class="sched-dl-sp"></span><div class="sched-ax" aria-hidden="true">'
    + hours + periods
    + '<span class="sched-brk" style="--a:240;--b:360">午休</span>'
    + '<span class="sched-brk" style="--a:580;--b:630">晚饭</span>'
    + "</div></div>";
}

function schedCourseHtml(lane, entry) {
  const cls = entry.cls;
  const spans = entry.spans;
  if (!spans.length) return "";
  const parts = [];
  const topPx = 6 + entry.row * 42;
  for (let i = 0; i < spans.length; i += 1) {
    const a = Math.max(0, spans[i][0] - 480);
    const b = Math.min(780, spans[i][1] - 480);
    const isCont = i > 0;
    const hot = entry.hot;
    const title = String(cls.name || "") + (isCont ? "（续）" : "");
    const timeStr = schedMinClock(spans[i][0]) + "–" + schedMinClock(spans[i][1]);
    const roomHtml = cls.room ? '<span class="sched-room">' + esc(cls.room) + "</span>" : "";
    if (i > 0) {
      const prevEnd = Math.min(780, spans[i - 1][1] - 480);
      if (a > prevEnd) parts.push('<span class="sched-lnk" style="--a:' + prevEnd + ";--b:" + a + ";top:" + (topPx + 18) + 'px" aria-hidden="true"></span>');
    }
    parts.push('<button class="sched-blk' + (hot ? " hot" : "") + '" type="button" data-sched-course="1" data-sched-date="'
      + esc(lane.date) + '" data-sched-cidx="' + entry.idx + '" style="--a:' + a + ";--b:" + b + ";top:" + topPx + 'px">'
      + "<b>" + esc(title) + "</b><small><span>" + esc(timeStr) + "</span>" + roomHtml + "</small>"
      + (hot ? '<i class="sched-tag">撞课</i>' : "") + "</button>");
  }
  return parts.join("");
}

function schedActHtml(lane, act) {
  const sl = act.slice;
  const cls = ["sched-act"];
  if (act.hit) cls.push("hit");
  if (sl.cutL) cls.push("cut-l");
  if (sl.cutR) cls.push("cut-r");
  const endAlign = schedLabelAtEnd(sl.a) ? " end" : "";
  const edge = sl.cutL ? '<span class="sched-edge">‹</span>' : (sl.cutR ? '<span class="sched-edge">›</span>' : "");
  const okSvg = act.kind === "got" ? SCHED_CHECK_SVG : "";
  const prefix = act.hit ? "撞课：" : "";
  const tnCls = "sched-tn " + (act.hit ? "hit" : act.kind) + endAlign;
  return '<button class="' + cls.join(" ") + '" type="button" data-sched-act="' + esc(String(act.item.id))
    + '" data-sched-date="' + esc(lane.date) + '" style="--a:' + act.a + ";--b:" + act.b + ";--r:" + act.row + '">'
    + '<span class="sched-tk ' + act.kind + '" aria-hidden="true"></span>'
    + '<span class="' + tnCls + '">' + edge + okSvg + esc(prefix + act.item.name)
    + "<em>" + esc(sl.startText + "–" + sl.endText + " " + schedActivityLabel(act.kind)) + "</em></span></button>";
}

function schedLaneSrSummary(lane) {
  if (!lane.courses.length && !lane.acts.length) return lane.weekday + "，没课，也没有活动";
  const parts = [lane.weekday];
  parts.push(lane.courses.length ? lane.courses.length + " 门课" : "没课");
  if (lane.clashActCount) parts.push("撞课 " + lane.clashActCount + " 场");
  else if (lane.acts.length) parts.push(lane.acts.length + " 场活动");
  return parts.join("，");
}

function schedLaneHtml(lane) {
  const cls = "sched-lane" + (lane.isToday ? " today" : "") + (lane.thin ? " thin" : "");
  const dl = '<div class="sched-dl"><b>' + esc(lane.weekday) + "</b><small>" + esc(lane.mmdd + (lane.isToday ? " 今天" : "")) + "</small></div>";
  const sr = '<span class="sr-only">' + esc(schedLaneSrSummary(lane)) + "</span>";
  if (lane.thin) {
    return '<div class="' + cls + '" data-sched-lane="' + esc(lane.date) + '">' + dl + sr
      + '<div class="sched-tr">没课，也没有活动</div></div>';
  }
  const t0 = lane.courseRows ? (10 + lane.courseRows * 42) : 10;
  const rows = Math.max(1, lane.actRows);
  const bands = '<span class="sched-band" style="--a:20;--b:240" aria-hidden="true"></span>'
    + '<span class="sched-band" style="--a:360;--b:580" aria-hidden="true"></span>'
    + '<span class="sched-band" style="--a:630;--b:730" aria-hidden="true"></span>';
  const courses = lane.courses.map((e) => schedCourseHtml(lane, e)).join("");
  const overlays = lane.overlays.map((o) => '<span class="sched-ovl" style="--a:' + o.a + ";--b:" + o.b + '" aria-hidden="true"></span>').join("");
  const acts = lane.acts.map((a) => schedActHtml(lane, a)).join("");
  const nowHtml = lane.nowMark ? '<span class="sched-now' + (lane.nowMark.rightSide ? " r" : "")
    + '" style="--a:' + lane.nowMark.a + '" aria-hidden="true"><span>现在 ' + esc(lane.nowMark.text) + "</span></span>" : "";
  return '<div class="' + cls + '" data-sched-lane="' + esc(lane.date) + '">' + dl + sr
    + '<div class="sched-tr" style="--t0:' + t0 + "px;--R:" + rows + '">' + bands + courses + overlays + acts + nowHtml + "</div></div>";
}

function schedChartHtml(model) {
  return '<div class="sched-chart" id="sched-chart"><div class="sched-grid">'
    + schedAxisHtml()
    + '<div class="sched-lanes">' + model.lanes.map(schedLaneHtml).join("") + "</div>"
    + "</div></div>";
}

function schedGhostHtml() {
  return '<div class="sched-ghost" role="status"><p class="sched-ghost-t">正在查课表…</p>'
    + '<div class="sched-ln" style="width:92%"></div><div class="sched-ln" style="width:70%"></div>'
    + '<div class="sched-ln" style="width:84%"></div></div>';
}

function schedMsgHtml(title, body, btnText, action, solid) {
  const btn = btnText ? '<button class="btn ' + (solid ? "btn-solid" : "btn-line")
    + '" type="button" data-sched-action="' + esc(action) + '">' + esc(btnText) + "</button>" : "";
  return '<div class="sched-msg" role="status"><span>' + (title ? "<b>" + esc(title) + "</b>" : "")
    + esc(body || "") + "</span>" + btn + "</div>";
}

function schedBarHtml(title, body, withRetry) {
  const btn = withRetry ? '<button class="btn btn-line sched-hbl" type="button" data-sched-action="query">重新查询</button>' : "";
  return "<span><b>" + esc(title) + "</b>" + (body ? "<br>" + esc(body) : "") + "</span>" + btn;
}

/* 根据错误码、加载态与本机缓存决定提示条与正文内容（U7）。 */
function schedViewState(state, week, model) {
  const data = state.data || {};
  const err = String(state.error || (data && data.ok === false ? data.error : "") || "");
  const errText = String(state.errorText || (data && data.text) || "");
  if (err === "unconfigured" || data.configured === false) {
    return { bar: "", body: schedMsgHtml("这个版本没带学校课表的地址", "课表和撞课提示都用不了，报名不受影响；等下个版本。", "", "", false), showKey: false };
  }
  if (err === "no_student") {
    return { bar: "", body: schedMsgHtml("还不知道你的学号", "课表按学号查。先在顶栏登录一次，或在设置里保存账号。", "登录", "login", true), showKey: false };
  }
  if (state.loading && !model) {
    return { bar: "", body: schedGhostHtml(), showKey: false };
  }
  if (err === "network") {
    if (model) {
      const when = model.fetchedAt ? "上次查询：" + model.fetchedAt + "，之后的调课可能没跟上。" : "";
      return { bar: schedBarHtml("学校课表这会儿连不上，下面是上次查到的", when, true), body: schedChartHtml(model), showKey: true };
    }
    const title = week ? "第 " + week + " 周的课表还没查到" : "课表还没查到";
    return { bar: "", body: schedMsgHtml(title, "学校这会儿连不上，这台电脑上也没存过这一周。", "重新查询", "query", false), showKey: false };
  }
  if (err === "plan_soon") {
    if (model) {
      return { bar: schedBarHtml("快开抢了，先不查，下面是上次查到的", "计划里有场次离开放不到 5 分钟，这一批报完再查。", false), body: schedChartHtml(model), showKey: true };
    }
    return { bar: "", body: schedMsgHtml("快开抢了，先不查", "计划里有场次离开放不到 5 分钟，这一批报完再查。", "", "", false), showKey: false };
  }
  if (err) {
    const text = errText || "课表查询没有完成，稍后再试。";
    const retry = err !== "closing" && err !== "terms_required";
    if (model) return { bar: schedBarHtml(text, "", retry), body: schedChartHtml(model), showKey: true };
    return { bar: "", body: schedMsgHtml("", text, retry ? "重新查询" : "", "query", false), showKey: false };
  }
  if (model) {
    const hasActs = model.lanes.some((l) => l.acts.length > 0);
    if (model.courseCount === 0 && !hasActs) {
      return { bar: "", body: schedMsgHtml("这一周没课", "这一周没课，也没有勾选、计划里或报了名的活动。", "", "", false), showKey: false };
    }
    return { bar: "", body: schedChartHtml(model), showKey: true };
  }
  const waitTitle = week ? "第 " + week + " 周的课表还没查过" : "还没查过课表";
  return { bar: "", body: schedMsgHtml(waitTitle, "点「重新查询」读一次你的周课表。", "重新查询", "query", false), showKey: false };
}

export function paintSchedPicker() {
  const box = $("#sched-picker");
  if (!box) return;
  const week = schedResolveWeek(S.schedule);
  const cells = weekPickerCells(S.schedule.data, week);
  const btns = cells.map((c) => {
    const cls = ["sched-pk"];
    if (c.has) cls.push("has");
    if (c.cur) cls.push("cur");
    if (c.view) cls.push("view");
    return '<button class="' + cls.join(" ") + '" type="button" data-sched-week="' + c.week + '"'
      + (c.view ? ' aria-current="true"' : "") + ">" + c.week + "</button>";
  }).join("");
  box.innerHTML = btns + '<div class="sched-pk-lg"><span>亮框：这台电脑上存过</span><span>下面带点：本周</span><span>琥珀底：正在看</span></div>';
}

export function schedTogglePicker(open) {
  const box = $("#sched-picker");
  const btn = $("#btn-sched-pick");
  if (!box) return;
  const next = open === undefined ? box.hidden : !!open;
  if (next) paintSchedPicker();
  box.hidden = !next;
  if (btn) btn.setAttribute("aria-expanded", next ? "true" : "false");
}

export function closeSchedPop() {
  const pop = $("#sched-pop");
  if (pop) { pop.hidden = true; pop.innerHTML = ""; }
}

export function paintSchedPopActivity(activityId, dateStr) {
  const pop = $("#sched-pop");
  const item = findItem(activityId);
  if (!pop || !item) { closeSchedPop(); return; }
  const kind = activityScheduleKind(item);
  const stateCopy = kind === "got" ? "已报名" : (kind === "plan" ? "已在报名计划里" : "已勾选，还没进计划");
  const clashes = findScheduleClashes(item, S.schedule.data);
  const timeText = (item.act_start || "").slice(5, 16) + "–" + (item.act_end || "").slice(11, 16);
  const clashDd = clashes.length ? "<dt>撞课</dt><dd class=\"bad\">" + clashes.map((c) => esc(c.weekday + c.periodText + "「" + c.name + "」" + c.start + "–" + c.end + "，重叠 " + c.minutes + " 分钟")).join("<br>") + "</dd>" : "";
  const inList = !!(S.byId && S.byId.has(String(item.id)));
  const btnHtml = inList
    ? '<button class="btn btn-line" type="button" data-sched-locate="' + esc(String(item.id)) + '">在列表里找到它</button>'
    : '<button class="btn btn-line" type="button" disabled>列表里已没有这场</button>';
  pop.innerHTML = "<b>" + esc(item.name) + "</b><dl><dt>时间</dt><dd>" + esc(timeText || dateStr || "")
    + "</dd><dt>状态</dt><dd>" + esc(stateCopy) + "</dd>" + clashDd + "</dl>" + btnHtml;
  pop.hidden = false;
}

export function paintSchedPopCourse(dateStr, cidx) {
  const pop = $("#sched-pop");
  const week = schedResolveWeek(S.schedule);
  const days = S.schedule.data && S.schedule.data.weeks && S.schedule.data.weeks[String(week)]
    && S.schedule.data.weeks[String(week)].days;
  const list = days && days[dateStr];
  const cls = Array.isArray(list) ? list[Number(cidx)] : null;
  if (!pop || !cls) { closeSchedPop(); return; }
  const timeText = (cls.start || "") + "–" + (cls.end || "") + "（" + schedPeriodText(cls.first, cls.last) + "）";
  const roomRow = cls.room ? "<dt>教室</dt><dd>" + esc(cls.room) + "</dd>" : "";
  const teacherRow = cls.teacher ? "<dt>教师</dt><dd>" + esc(cls.teacher) + "</dd>" : "";
  pop.innerHTML = "<b>" + esc(cls.name) + "</b><dl><dt>时间</dt><dd>" + esc(timeText) + "</dd>"
    + roomRow + teacherRow + "</dl>";
  pop.hidden = false;
}

/* 活动名实际占的宽度，按「活动@日期」记成时间区的分钟数；画完量一次，变了就按新宽度重排一遍 */
let schedLabelMin = {};

function schedMeasureLabels(body) {
  if (!body.querySelectorAll) return false;
  const next = {};
  let changed = false;
  body.querySelectorAll(".sched-act").forEach((btn) => {
    const tn = btn.querySelector && btn.querySelector(".sched-tn");
    const trackPx = btn.offsetParent ? btn.offsetParent.clientWidth : 0;
    if (!tn || !trackPx) return;
    const key = schedLabelKey(btn.getAttribute("data-sched-act"), btn.getAttribute("data-sched-date"));
    next[key] = Math.ceil(tn.offsetWidth / trackPx * SCHED_SPAN_MIN);
    if (next[key] !== schedLabelMin[key]) changed = true;
  });
  if (changed) schedLabelMin = Object.assign({}, schedLabelMin, next);
  return changed;
}

export function paintSchedule() {
  schedPaintPass(true);
}

function schedPaintPass(measure) {
  const sheet = $("#schedule");
  if (!sheet) return;
  const state = S.schedule;
  const week = schedResolveWeek(state);
  const model = schedChartModel(week, state.data, schedLabelMin);
  schedPaintHead(state, week, model);
  const view = schedViewState(state, week, model);
  const bar = $("#sched-bar");
  const body = $("#sched-body");
  const key = $("#sched-key");
  if (bar) { bar.innerHTML = view.bar; bar.hidden = !view.bar; }
  if (body) body.innerHTML = view.body;
  if (body && measure && !sheet.hidden && schedMeasureLabels(body)) { schedPaintPass(false); return; }
  if (key) key.hidden = !view.showKey;
  const picker = $("#sched-picker");
  if (picker && !picker.hidden) paintSchedPicker();
}
