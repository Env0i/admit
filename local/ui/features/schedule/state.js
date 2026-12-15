import { bnowS } from "../clock/state.js";
import { inPlanActivity } from "../list/state-filters.js";
import { stateOf } from "../list/state-labels.js";
import { S } from "../shell/state-store.js";
import { schoolParts, toTs } from "../shell/state-time.js";

/* 课表状态层：周次日期换算、活动按学校日切片、撞课计算、卡片第四行与运行图数据推导。
 * 只读 S 或入参，不碰 DOM、不发桥接请求，不另抄作息表（节次起止直接读后端 first–last 与 spans）。
 * @author Env0i
 */

export const SCHED_DAY_NAMES = ["", "周一", "周二", "周三", "周四", "周五", "周六", "周日"];
const SCHED_START_MIN = 480;   /* 08:00 */
const SCHED_END_MIN = 1260;    /* 21:00 */
export const SCHED_SPAN_MIN = 780;
const SCHED_DAY_MS = 86400000;

function schedParseIsoUtc(str) {
  const m = String(str || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return null;
  const y = Number(m[1]);
  const mo = Number(m[2]);
  const d = Number(m[3]);
  const ms = Date.UTC(y, mo - 1, d);
  const dt = new Date(ms);
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
  return ms;
}

function schedFmtIsoUtc(ms) {
  const dt = new Date(ms);
  const p = (n) => String(n).padStart(2, "0");
  return dt.getUTCFullYear() + "-" + p(dt.getUTCMonth() + 1) + "-" + p(dt.getUTCDate());
}

function schedMondayUtc(utcMs) {
  const wd = new Date(utcMs).getUTCDay();
  return utcMs - (wd === 0 ? 6 : wd - 1) * SCHED_DAY_MS;
}

function schedWeekdayNum(utcMs) {
  const wd = new Date(utcMs).getUTCDay();
  return wd === 0 ? 7 : wd;
}

export function schedMinClock(minutes) {
  const m = Math.max(0, Math.round(Number(minutes) || 0));
  if (m >= 1440) return "24:00";
  return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
}

export function schedPeriodText(first, last) {
  const f = Number(first);
  const l = Number(last);
  if (!Number.isFinite(f) || !Number.isFinite(l)) return "";
  return f === l ? "第 " + f + " 节" : "第 " + f + "–" + l + " 节";
}

export function schedValidWeek(w) {
  const n = Number(w);
  return Number.isInteger(n) && n >= 1 && n <= 22 ? n : null;
}

export function hasStoredWeeks(data) {
  return !!(data && data.weeks && typeof data.weeks === "object" && Object.keys(data.weeks).length > 0);
}

/* 从本机记录里找一个锚点（第 N 周 = 某周一），用来推任意日期所在周次与任意周的周一。 */
function schedAnchor(data) {
  if (!data || typeof data !== "object") return null;
  const weeks = data.weeks && typeof data.weeks === "object" ? data.weeks : null;
  if (weeks) {
    const keys = Object.keys(weeks);
    for (let i = 0; i < keys.length; i += 1) {
      const wk = schedValidWeek(keys[i]);
      const mon = wk ? schedParseIsoUtc(weeks[keys[i]] && weeks[keys[i]].monday) : null;
      if (wk && mon !== null) return { week: wk, mondayMs: schedMondayUtc(mon) };
    }
  }
  const cw = schedValidWeek(data.current_week);
  const todayMs = cw ? schedParseIsoUtc(data.today) : null;
  if (cw && todayMs !== null) return { week: cw, mondayMs: schedMondayUtc(todayMs) };
  return null;
}

export function dateToWeek(dateStr, data) {
  const anchor = schedAnchor(data);
  const dMs = schedParseIsoUtc(dateStr);
  if (!anchor || dMs === null) return null;
  const wk = anchor.week + Math.round((schedMondayUtc(dMs) - anchor.mondayMs) / (7 * SCHED_DAY_MS));
  return schedValidWeek(wk);
}

export function schedWeekMonday(week, data) {
  const wk = schedValidWeek(week);
  if (!wk) return "";
  const hit = data && data.weeks && data.weeks[String(wk)];
  if (hit && typeof hit.monday === "string" && schedParseIsoUtc(hit.monday) !== null) return hit.monday;
  const anchor = schedAnchor(data);
  if (!anchor) return "";
  return schedFmtIsoUtc(anchor.mondayMs + (wk - anchor.week) * 7 * SCHED_DAY_MS);
}

export function schedResolveWeek(schedState) {
  const st = schedState || S.schedule;
  const explicit = schedValidWeek(st && st.week);
  if (explicit) return explicit;
  return schedValidWeek(st && st.data && st.data.current_week);
}

/* 活动按学校日切成每天一段 [startMin, endMin)，并算出在 08:00–21:00 轨道里的定位与截断标记。 */
export function activityDaySlices(item) {
  const startTs = toTs(item && item.act_start);
  const endTs = toTs(item && item.act_end);
  if (startTs === null || endTs === null || endTs <= startTs) return [];
  const sp = schoolParts(startTs * 1000);
  let dayUtc = Date.UTC(sp.y, sp.mo - 1, sp.d);
  const out = [];
  for (let guard = 0; guard < 31; guard += 1) {
    const dayStartTs = dayUtc / 1000 - 8 * 3600;
    const dayEndTs = dayStartTs + 86400;
    if (dayStartTs >= endTs) break;
    const segS = Math.max(startTs, dayStartTs);
    const segE = Math.min(endTs, dayEndTs);
    if (segE > segS) {
      const startMin = Math.floor((segS - dayStartTs) / 60);
      const endMin = Math.ceil((segE - dayStartTs) / 60);
      const cutL = startMin < SCHED_START_MIN;
      const cutR = endMin > SCHED_END_MIN;
      let a = Math.max(0, Math.min(SCHED_SPAN_MIN, startMin - SCHED_START_MIN));
      let b = Math.max(0, Math.min(SCHED_SPAN_MIN, endMin - SCHED_START_MIN));
      if (endMin <= SCHED_START_MIN) { a = 0; b = 18; }
      else if (startMin >= SCHED_END_MIN) { a = SCHED_SPAN_MIN - 18; b = SCHED_SPAN_MIN; }
      else if (b - a < 8) { b = Math.min(SCHED_SPAN_MIN, a + 8); }
      const day = schedWeekdayNum(dayUtc);
      out.push({
        date: schedFmtIsoUtc(dayUtc), day, weekday: SCHED_DAY_NAMES[day],
        startMin, endMin, startText: schedMinClock(startMin), endText: schedMinClock(Math.floor((segE - dayStartTs) / 60)),
        a, b, cutL, cutR,
      });
    }
    dayUtc += SCHED_DAY_MS;
  }
  return out;
}

function schedSpanOverlap(spans, startMin, endMin) {
  if (!Array.isArray(spans)) return { minutes: 0, segments: [] };
  let total = 0;
  const segments = [];
  for (let i = 0; i < spans.length; i += 1) {
    const sp = spans[i];
    if (!Array.isArray(sp) || sp.length < 2) continue;
    const s = Math.max(startMin, Number(sp[0]));
    const e = Math.min(endMin, Number(sp[1]));
    if (e > s) {
      total += e - s;
      segments.push([s, e]);
    }
  }
  return { minutes: Math.round(total), segments };
}

function schedDateIndex(data) {
  const map = new Map();
  const weeks = data && data.weeks && typeof data.weeks === "object" ? data.weeks : null;
  if (!weeks) return map;
  Object.keys(weeks).forEach((wkKey) => {
    const wk = schedValidWeek(wkKey);
    const days = weeks[wkKey] && weeks[wkKey].days;
    if (!wk || !days || typeof days !== "object") return;
    Object.keys(days).forEach((dateStr) => {
      if (Array.isArray(days[dateStr])) map.set(dateStr, { week: wk, courses: days[dateStr] });
    });
  });
  return map;
}

/* 撞课计算纯函数：按日期再按上课开始时间排序返回全部重叠课程。 */
export function findScheduleClashes(item, data) {
  const slices = activityDaySlices(item);
  if (!slices.length || !data || !data.weeks || typeof data.weeks !== "object") return [];
  const byDate = schedDateIndex(data);
  const hits = [];
  slices.forEach((sl) => {
    const entry = byDate.get(sl.date);
    if (!entry) return;
    entry.courses.forEach((cls) => {
      const ov = schedSpanOverlap(cls && cls.spans, sl.startMin, sl.endMin);
      if (ov.minutes <= 0) return;
      const day = Number(cls.day) || sl.day;
      const firstSpan = Array.isArray(cls.spans) && cls.spans[0] ? Number(cls.spans[0][0]) : 0;
      hits.push({
        name: String(cls.name || ""), date: sl.date, day,
        weekday: SCHED_DAY_NAMES[day] || sl.weekday,
        first: Number(cls.first), last: Number(cls.last),
        periodText: schedPeriodText(cls.first, cls.last),
        minutes: ov.minutes, segments: ov.segments,
        start: String(cls.start || ""), end: String(cls.end || ""),
        room: String(cls.room || ""), teacher: String(cls.teacher || ""),
        week: entry.week, courseStartMin: firstSpan,
      });
    });
  });
  hits.sort((x, y) => x.date.localeCompare(y.date) || x.courseStartMin - y.courseStartMin
    || x.first - y.first || x.name.localeCompare(y.name, "zh"));
  return hits;
}

/* 只看已勾选、计划里、已报名三种活动（课表页与卡片第四行共用同一判定）。 */
export function activityScheduleKind(item) {
  if (!item) return null;
  if (stateOf(item) === "signed") return "got";
  if (inPlanActivity(item.id)) return "plan";
  if (S.selected && S.selected.has(String(item.id))) return "sel";
  return null;
}

export function schedActivityLabel(kind) {
  if (kind === "got") return "已报名";
  if (kind === "plan") return "计划里";
  if (kind === "sel") return "已勾选";
  return "";
}

/* 卡片第四行要画什么：撞课（黄条 + 看课表）、那周没查过（灰条 + 查课表）、或不显示（null）。 */
export function cardScheduleHint(item, schedState) {
  if (!activityScheduleKind(item)) return null;
  const st = schedState || S.schedule;
  const data = st && st.data;
  if (!data || data.configured !== true) return null;
  const err = String((st && st.error) || data.error || "");
  if (err === "terms_required" || err === "unconfigured") return null;
  const slices = activityDaySlices(item);
  if (!slices.length) return null;
  const clashes = findScheduleClashes(item, data);
  if (clashes.length) {
    const first = clashes[0];
    const tail = clashes.length > 1 ? "，等 " + clashes.length + " 门" : "";
    return {
      kind: "hit", week: first.week, day: first.date, action: "看课表", clashes,
      text: "和" + first.weekday + first.periodText + "「" + first.name + "」重叠 " + first.minutes + " 分钟" + tail,
    };
  }
  const weeks = data.weeks && typeof data.weeks === "object" ? data.weeks : {};
  for (let i = 0; i < slices.length; i += 1) {
    const wk = dateToWeek(slices[i].date, data);
    if (!wk || !Object.prototype.hasOwnProperty.call(weeks, String(wk))) {
      return {
        kind: "unk", week: wk, day: slices[i].date, action: "查课表", clashes: [],
        text: wk ? "第 " + wk + " 周的课表还没查过" : "这周的课表还没查过",
      };
    }
  }
  return null;
}

export function schedUpdateLabel(fetchedAt, today) {
  const raw = String(fetchedAt || "").trim();
  if (!raw) return "";
  if (raw === "演示数据") return raw;
  const td = String(today || "").trim();
  if (td.length >= 10 && raw.indexOf(td.slice(5, 10) + " ") === 0) {
    return "今天 " + raw.slice(6) + " 更新";
  }
  return raw + " 更新";
}

export function weekPickerCells(data, viewingWeek) {
  const weeks = data && data.weeks && typeof data.weeks === "object" ? data.weeks : {};
  const cur = schedValidWeek(data && data.current_week);
  const view = schedValidWeek(viewingWeek);
  const cells = [];
  for (let w = 1; w <= 22; w += 1) {
    cells.push({
      week: w,
      has: Object.prototype.hasOwnProperty.call(weeks, String(w)),
      cur: cur === w,
      view: view === w,
    });
  }
  return cells;
}

/* 轨道内堆叠：占位区间（课块是上课时段，票签连同名字）有重叠的顺次排到下一行，返回行号与总行数。 */
function schedAssignRows(entries, spanFn) {
  const rowEnds = [];
  entries.forEach((entry) => { [entry.lo, entry.hi] = spanFn(entry); });
  entries.sort((x, y) => x.lo - y.lo || x.hi - y.hi);
  entries.forEach((entry) => {
    let placed = rowEnds.findIndex((end) => end <= entry.lo);
    if (placed < 0) { placed = rowEnds.length; rowEnds.push(entry.hi); } else rowEnds[placed] = entry.hi;
    entry.row = placed;
  });
  return Math.max(1, rowEnds.length);
}

/* 16:20 以后开始的票签，名字从票签右端往左写，免得伸出 21:00 */
export function schedLabelAtEnd(a) { return a > 500; }

export function schedLabelKey(itemId, dateStr) { return String(itemId) + "@" + dateStr; }

/* 票签连同名字的占位区间：名字宽度用界面画完后实际量到的分钟数（labelMin，按 schedLabelKey 记），
 * 还没量过的只占票签本身 */
function schedActSpan(act, labelMin) {
  const lm = Number(labelMin && labelMin[schedLabelKey(act.item.id, act.slice.date)]) || 0;
  return schedLabelAtEnd(act.a) ? [Math.min(act.a, act.b - lm), act.b] : [act.a, Math.max(act.b, act.a + lm)];
}

function schedNowMin(todayStr) {
  const bn = bnowS();
  if (bn === null) return null;
  const p = schoolParts(bn * 1000);
  const dateStr = p.y + "-" + String(p.mo).padStart(2, "0") + "-" + String(p.d).padStart(2, "0");
  if (todayStr && dateStr !== todayStr) return null;
  const min = p.h * 60 + p.mi;
  if (min < SCHED_START_MIN || min > SCHED_END_MIN) return null;
  return { a: min - SCHED_START_MIN, text: schedMinClock(min), rightSide: min >= 19 * 60 + 30 };
}

function schedCollectWeekActivities(datesSet, data) {
  const byDate = new Map();
  const weekClashes = [];
  (S.items || []).forEach((item) => {
    const kind = activityScheduleKind(item);
    if (!kind) return;
    const slices = activityDaySlices(item);
    const clashes = findScheduleClashes(item, data);
    const clashDates = new Set(clashes.map((c) => c.date));
    let matchedWeek = false;
    slices.forEach((sl) => {
      if (!datesSet.has(sl.date)) return;
      matchedWeek = true;
      const dayClashes = clashes.filter((c) => c.date === sl.date);
      if (!byDate.has(sl.date)) byDate.set(sl.date, []);
      byDate.get(sl.date).push({
        item, kind, slice: sl, clashes: dayClashes, hit: clashDates.has(sl.date),
        a: sl.a, b: sl.b, row: 0,
      });
    });
    if (matchedWeek && clashes.length) {
      const inWeek = clashes.filter((c) => datesSet.has(c.date));
      if (inWeek.length) weekClashes.push({ item, kind, clashes: inWeek });
    }
  });
  return { byDate, weekClashes };
}

/* 组装一整周的运行图模型（7 天轨道、课块分段、活动票签、重叠斜纹、此刻线与头部统计）。 */
export function schedChartModel(week, data, labelMin) {
  const wk = schedValidWeek(week);
  const weekObj = wk && data && data.weeks ? data.weeks[String(wk)] : null;
  if (!weekObj) return null;
  const mondayMs = schedParseIsoUtc(weekObj.monday);
  if (mondayMs === null) return null;
  const today = String((data && data.today) || "");
  const isCurrentWeek = schedValidWeek(data && data.current_week) === wk;
  const dates = [];
  for (let i = 0; i < 7; i += 1) dates.push(schedFmtIsoUtc(mondayMs + i * SCHED_DAY_MS));
  const { byDate, weekClashes } = schedCollectWeekActivities(new Set(dates), data);
  const nowMark = isCurrentWeek ? schedNowMin(today) : null;
  let courseCount = 0;
  let periodCount = 0;
  const lanes = dates.map((dateStr, idx) => {
    const dayNum = idx + 1;
    const rawCourses = Array.isArray(weekObj.days && weekObj.days[dateStr]) ? weekObj.days[dateStr] : [];
    const acts = byDate.get(dateStr) || [];
    const overlays = [];
    const hotKeys = new Set();
    acts.forEach((act) => {
      act.clashes.forEach((cl) => {
        hotKeys.add(cl.name + "#" + cl.first + "#" + cl.last);
        cl.segments.forEach((seg) => {
          overlays.push({ a: Math.max(0, seg[0] - SCHED_START_MIN), b: Math.min(SCHED_SPAN_MIN, seg[1] - SCHED_START_MIN) });
        });
      });
    });
    const courseEntries = rawCourses.map((cls, ci) => {
      courseCount += 1;
      periodCount += Math.max(0, (Number(cls.last) || 0) - (Number(cls.first) || 0) + 1);
      const spans = Array.isArray(cls.spans) && cls.spans.length ? cls.spans : [];
      const a = spans.length ? Math.max(0, spans[0][0] - SCHED_START_MIN) : 0;
      const b = spans.length ? Math.min(SCHED_SPAN_MIN, spans[spans.length - 1][1] - SCHED_START_MIN) : 0;
      return {
        cls, idx: ci, a, b, row: 0,
        hot: hotKeys.has(String(cls.name || "") + "#" + cls.first + "#" + cls.last),
        spans,
      };
    });
    const courseRows = courseEntries.length ? schedAssignRows(courseEntries, (e) => [e.a, e.b]) : 0;
    const actRows = acts.length ? schedAssignRows(acts, (e) => schedActSpan(e, labelMin)) : 0;
    const isToday = isCurrentWeek && dateStr === today;
    const clashActCount = acts.filter((a) => a.hit).length;
    return {
      date: dateStr, mmdd: dateStr.slice(5), dayNum, weekday: SCHED_DAY_NAMES[dayNum],
      isToday, thin: dayNum >= 6 && !courseEntries.length && !acts.length,
      courses: courseEntries, courseRows, acts, actRows, overlays, clashActCount,
      nowMark: isToday ? nowMark : null,
    };
  });
  return {
    week: wk, monday: dates[0], sunday: dates[6], fetchedAt: String(weekObj.fetched_at || ""),
    isCurrentWeek, courseCount, periodCount, weekClashes, lanes,
  };
}
