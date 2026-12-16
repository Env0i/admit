import { bnowS } from "../clock/state.js";
import { activityTimeText, leftOf, modeOf, signStartKnown, stateOf } from "./state-labels.js";
import { matchesTypeFilter } from "./state-types.js";
import { S, findItem } from "../shell/state-store.js";
import { esc, hm, startOfDay, toTs } from "../shell/state-time.js";
/* 列表归一化、筛选/三态、选择与校验纯规则。 */

export function normalize(raw) {
  const item = Object.assign({}, raw || {});
  item.id = String(item.id == null ? "" : item.id);
  item.name = String(item.name || "活动");
  item.signed = !!item.signed || String(item.state || "") === "已报名" || String(item.state || "") === "signed";
  item.checkin_required = triState(item.checkin_required);
  item.checkout_required = triState(item.checkout_required);
  /* 详情补充的真实时间段：只认合法时间文本，缺失就是空（不要伪造） */
  item.checkin_start = String(item.checkin_start || "");
  item.checkin_end = String(item.checkin_end || "");
  item.checkout_start = String(item.checkout_start || "");
  item.checkout_end = String(item.checkout_end || "");
  const state = String(item.attendance_state || "");
  item.attendance_state = ["ready", "pending", "unknown"].indexOf(state) >= 0 ? state
    : (item.checkin_required !== null || item.checkout_required !== null ? "ready" : "unknown");
  item.attendance_source = String(item.attendance_source || "none");
  /* 详情里的 qxbm（20261107-conflict-cancel R2）：true 可取消 / false 报后不能取消 / null 没查到。
   * 后端的 can_sign（sfkybm）只映射不展示，这里不碰。 */
  item.cancel_allowed = triState(item.cancel_allowed);
  return item;
}

export function triState(value) {
  if (value === true || value === false) return value;
  if (typeof value === "number" && (value === 0 || value === 1)) return value === 1;
  const text = String(value == null ? "" : value).trim().toLowerCase();
  if (["1", "true", "yes", "y", "是", "需要", "有"].indexOf(text) >= 0) return true;
  if (["0", "false", "no", "n", "否", "无需", "无"].indexOf(text) >= 0) return false;
  return null;
}

export function matchesFlag(value, filter) {
  /* 需要和无需都排除未知（null）；全部保留未知 */
  if (filter === "all") return true;
  if (value === null) return false;
  return filter === "yes" ? value === true : value === false;
}

export function requirementFlags(item) {
  /* 真实字段来自详情接口：签到/签退要求 + 时间段。
   * 未知（null）分两种：详情还没回来 →「同步中」；详情已确认没有数据 →「待确认」。
   * 只有明确 false 才写「无需」，绝不把未知说成无需。 */
  const pending = item.attendance_state === "pending";
  const timeRange = (start, end) => {
    const startTs = toTs(start);
    if (!startTs) return "";
    const endTs = toTs(end);
    return " " + hm(startTs * 1000) + (endTs && endTs > startTs ? "–" + hm(endTs * 1000) : "");
  };
  const flags = [];
  const add = (text, unknown) => flags.push('<span class="activity-flag' + (unknown ? " is-unknown" : "") + '">' + esc(text) + "</span>");
  if (item.checkin_required === false) add("无需签到", false);
  else if (item.checkin_required === true) add("签到" + timeRange(item.checkin_start, item.checkin_end), false);
  else if (pending) add("签到信息同步中", true);
  else add("签到时间待确认", true);
  if (item.checkout_required === false) add("无需签退", false);
  else if (item.checkout_required === true) add("签退" + timeRange(item.checkout_start, item.checkout_end), false);
  else if (pending) add("签退信息同步中", true);
  else add("签退时间待确认", true);
  return flags.length ? '<span class="activity-flags">' + flags.join("") + "</span>" : "";
}

/* 奖励（实践分 / 虚拟工资）：与签到信息同一次详情请求，照原型 Main.dc.html:1039-1045 的 rwOf。
 * 详情没回来是「奖励同步中」；回来了但学校没给才是「未公布」；0 是真实回答，照实写 0。
 * 宽档（>= 720px）在名字右侧放两枚小标签（rewardChips），窄档（< 720px）改在 .sub 行里放一个内联块
 * （rewardInline）；两份都输出，由 CSS 媒体查询二选一显示。 */
export function rewardOf(item) {
  const num = (value) => {
    if (value === null || value === undefined || value === "") return "";
    const n = Number(value);
    return Number.isFinite(n) ? String(n) : "";
  };
  const pend = String(item.reward_state || "") !== "ready";
  const pts = pend ? "" : num(item.points);
  const wage = pend ? "" : num(item.wage);
  const title = pend ? "奖励信息同步中" : "实践分 " + (pts || "未公布") + "，虚拟工资 " + (wage || "未公布");
  return { pend: pend, pts: pts, wage: wage, title: title };
}

export function rewardChips(item) {
  if (!item) return "";
  const rw = rewardOf(item);
  if (rw.pend) return '<span class="rw" title="' + esc(rw.title) + '"><span class="rw-p">奖励同步中</span></span>';
  /* 数值放 <b> 里、单位在外，照原型 .rw-c 的排版；没有数值时不画空的 <b> */
  const ptsChip = rw.pts ? '<span class="rw-c pt"><b>' + esc(rw.pts) + "</b>分</span>" : '<span class="rw-c pt na">分未公布</span>';
  const wageChip = rw.wage ? '<span class="rw-c wg">工资<b>' + esc(rw.wage) + "</b></span>" : '<span class="rw-c wg na">工资未公布</span>';
  return '<span class="rw" title="' + esc(rw.title) + '">' + ptsChip + wageChip + "</span>";
}

export function rewardInline(item) {
  if (!item) return "";
  const rw = rewardOf(item);
  const text = rw.pend ? "奖励同步中" :
    (rw.pts ? rw.pts + " 分" : "分未公布") + " · " + (rw.wage ? "工资 " + rw.wage : "工资未公布");
  return '<span class="' + (rw.pend ? "rw-i p" : "rw-i") + '" title="' + esc(rw.title) + '">' + esc(text) + "</span>";
}

export function selectedItems() {
  return Array.from(S.selected).map((id) => findItem(id)).filter(Boolean);
}

/* 筛选只影响可见行：全局下一场、冲突检查、计划都用 S.items，不用这里的输出 */
export function filtered() {
  const keyword = S.filter.q.trim().toLowerCase();
  const now = bnowS();   // 未校准时为 null：today/week 筛选不生效（不误筛空）
  const rows = S.items.filter((item) => {
    if (keyword && (String(item.name) + " " + String(item.place || "")).toLowerCase().indexOf(keyword) < 0) return false;
    /* 可报名 = 未报名且未截止；已截止的只剩在「全部」里可见 */
    if (S.filter.status === "free" && (item.signed || stateOf(item) === "closed")) return false;
    if (S.filter.status === "signed" && !item.signed) return false;
    if (S.filter.time !== "all") {
      const stamp = toTs(item.sign_start);
      if (!stamp) return false;
      if (now != null && S.filter.time === "today" && startOfDay(stamp * 1000) !== startOfDay(now * 1000)) return false;
      if (now != null && S.filter.time === "week" && (stamp < now - 7 * 86400 || stamp > now + 7 * 86400)) return false;
    }
    if (!matchesFlag(item.checkin_required, S.filter.checkin) || !matchesFlag(item.checkout_required, S.filter.checkout)) return false;
    if (!matchesTypeFilter(item, S.filter.types)) return false;
    return true;
  });
  rows.sort((a, b) => {
    if (S.filter.sort === "name") return String(a.name).localeCompare(String(b.name), "zh");
    const ta = toTs(a.sign_start);
    const tb = toTs(b.sign_start);
    if (ta === null && tb !== null) return 1;
    if (ta !== null && tb === null) return -1;
    if (ta !== tb) return (ta || 0) - (tb || 0);
    return String(a.name).localeCompare(String(b.name), "zh");
  });
  return rows;
}

/* 可加入执行计划的统一判据：未报名且未截止（已截止只能查看）。
 * 列表计数、芯片计数、大屏指标、下一场与复选框门禁共用这一份。 */
export function isEligibleForPlan(item) {
  return !!item && !item.signed && modeOf(item) !== "closed";
}

/* LS14 报名开放时间还没公布的场次（行上写「待公布」）：原型 Main.dc.html 的 off 含 st === 'unknown'，
 * 复选框禁用。只认学校没给开放时刻的行：开放时刻已知、只是本机时钟暂不可用的行（待校准，
 * 原型 ClockDown / ClockHold 里照常可勾）不在内；已开放（open）的行立即可报，也不在内。
 * 开始计划时 validateSelection 的「报名开放时间待确认」是第二道门，这里只管勾选。 */
export function signStartPending(item) {
  return isEligibleForPlan(item) && !signStartKnown(item) && leftOf(item) === null && stateOf(item) !== "open";
}

/* 全局下一场：按全部活动算，不受筛选影响。
 * 返回 openId（已开放未截止）与 futureId（最近的未来场次）：
 * 存在开放活动时大屏与快捷选择优先 openId，只有没有开放活动才轮到
 * 未来场次；已截止活动不参与下一场。 */
export function nextOpen() {
  const now = bnowS();
  if (now == null) return { best: null, openNow: false, bestId: null,
                           openId: null, futureId: null };  // 未校准：完整空目标，不让 undefined 冒充有效值
  let best = null;
  let openNow = false;
  let openId = null;
  let openLeft = Infinity;
  let futureId = null;
  let futureLeft = Infinity;
  /* 已报名的先挑出来：signedClash 每场都扫一遍全表的话，逐行画卡片时会变成平方级 */
  const signedPool = S.items.filter((other) => other.signed);
  S.items.forEach((item) => {
    /* 和已报名活动撞时间的那场列表里是「不可加入」，大屏不能拿它当目标（否则「选这一场」点了被拦） */
    if (!isEligibleForPlan(item) || signedClash(item, signedPool)) return;
    const left = leftOf(item);
    if (left === null) return;
    if (left <= 0) {
      openNow = true;
      /* 多个开放场次取最早开放的（left 最小）：最紧急的一场 */
      if (left < openLeft) { openLeft = left; openId = item.id; }
    } else if (left < futureLeft) { futureLeft = left; futureId = item.id; }
  });
  if (futureId !== null) best = futureLeft;
  /* 统一目标：只要当前有已开放场次，倒计时就属于它——已开放没有倒计时，
   * best 必须是 null，不能把另一场未来活动的倒计时段配给这个标题（R12）。
   * 只有没有任何已开放场次时，才轮到最近未来场。 */
  if (openNow) best = null;
  const targetId = openNow ? openId : futureId;
  return { best: best, openNow: openNow, bestId: targetId,
           openId: openId, futureId: futureId };
}

/* 对齐原型 batchMap：已开放且有开放时刻的场次合成同一「现在」批并排最前，
 * 缺开放时刻的留在「待公布」组；业务时钟不可用时仍按原开放时刻分组。 */
export function groupSelected(items) {
  const isNow = (item) => modeOf(item) === "instant_signup" && signStartKnown(item);
  const groups = new Map();
  items.slice().sort((a, b) => {
    const na = isNow(a) ? 0 : 1;
    const nb = isNow(b) ? 0 : 1;
    if (na !== nb) return na - nb;
    return (toTs(a.sign_start) || Infinity) - (toTs(b.sign_start) || Infinity);
  }).forEach((item) => {
    const key = isNow(item) ? "now" : (item.sign_start || "");
    if (!groups.has(key)) groups.set(key, { key: key, items: [] });
    groups.get(key).items.push(item);
  });
  return Array.from(groups.values());
}

export function validateSelection() {
  const errors = [];
  const conflicts = [];
  const items = selectedItems();
  /* 已报名活动是外部占用：只按举办时段 act_start/act_end 比较，
   * 报名开放时间不参与（同一时刻开放的活动可以并行）。 */
  const signedItems = S.items.filter((item) => item.signed);
  items.forEach((item) => {
    if (item.signed) errors.push({ title: "此活动已报名", text: "「" + item.name + "」已报名，请从本次计划中移除。" });
    /* 报名截止是可执行门禁：已截止活动即使被勾上（时序差）也开始不了 */
    if (modeOf(item) === "closed") errors.push({ title: "报名已截止", text: "「" + item.name + "」的报名已截止（" + (item.sign_end || "时间未公布") + "），不能加入计划。" });
    if (!toTs(item.sign_start)) errors.push({ title: "报名开放时间待确认", text: "「" + item.name + "」没有可用的报名开始时间。" });
    const start = toTs(item.act_start);
    const end = toTs(item.act_end);
    if (!start || !end) errors.push({ title: "活动时间待确认", text: "「" + item.name + "」缺少完整的活动起止时间，不能静默加入可执行计划。" });
    else if (end <= start) errors.push({ title: "活动时间无效", text: "「" + item.name + "」的结束时间不晚于开始时间。" });
    if (!start || !end || end <= start || item.signed) return;
    const clash = signedItems.find((other) => {
      if (String(other.id) === String(item.id)) return false;
      const otherStart = toTs(other.act_start);
      const otherEnd = toTs(other.act_end);
      return otherStart && otherEnd && otherEnd > otherStart && start < otherEnd && otherStart < end;
    });
    if (clash) {
      errors.push({ title: "与已报名活动重叠",
                    text: "「" + item.name + "」与已报名的「" + clash.name + "」举办时间重叠（"
                      + activityTimeText(clash) + "），同一时段只能去一场。" });
    }
  });
  /* 已报名活动缺少举办时段时无法判定冲突：保守阻止，不静默放行 */
  if (items.length) {
    const unknown = signedItems.filter((item) => !toTs(item.act_start) || !toTs(item.act_end));
    if (unknown.length) {
      const names = unknown.slice(0, 3).map((item) => "「" + item.name + "」").join("、");
      errors.push({ title: "已报名活动时间待确认",
                    text: names + (unknown.length > 3 ? " 等 " + unknown.length + " 场" : "")
                      + "缺少举办时间，无法确认是否与本次选择冲突。" });
    }
  }
  for (let i = 0; i < items.length; i += 1) {
    const leftStart = toTs(items[i].act_start);
    const leftEnd = toTs(items[i].act_end);
    if (!leftStart || !leftEnd || leftEnd <= leftStart) continue;
    for (let j = i + 1; j < items.length; j += 1) {
      const rightStart = toTs(items[j].act_start);
      const rightEnd = toTs(items[j].act_end);
      if (rightStart && rightEnd && rightEnd > rightStart && leftStart < rightEnd && rightStart < leftEnd) conflicts.push({ left: items[i], right: items[j] });
    }
  }
  return { errors: uniqueErrors(errors), conflicts: conflicts };
}

/* 与已报名活动举办时间重叠的那一场（没有返回 null）：和 validateSelection 同一套半开区间比较。
 * 时刻表据此直接禁选并写明冲突对象，不等勾上以后再报错。 */
export function signedClash(item, pool) {
  if (!item || item.signed) return null;
  const start = toTs(item.act_start);
  const end = toTs(item.act_end);
  if (!start || !end || end <= start) return null;
  return (pool || S.items).find((other) => {
    if (!other.signed || String(other.id) === String(item.id)) return false;
    const otherStart = toTs(other.act_start);
    const otherEnd = toTs(other.act_end);
    return otherStart && otherEnd && otherEnd > otherStart && start < otherEnd && otherStart < end;
  }) || null;
}

/* 已选场次里和它时间重叠的另一场（没有返回 null），只用于行内说明 */
export function selectedClash(item) {
  const id = String(item && item.id);
  const hit = validateSelection().conflicts.find((c) => String(c.left.id) === id || String(c.right.id) === id);
  if (!hit) return null;
  return String(hit.left.id) === id ? hit.right : hit.left;
}

export function conflictIds() {
  const ids = new Set();
  validateSelection().conflicts.forEach((conflict) => { ids.add(String(conflict.left.id)); ids.add(String(conflict.right.id)); });
  return ids;
}

/* 计划里正在提交的那一场：行内黑竖条 + 提交中标签 */
/* 这场活动已经是计划里的一项（不论状态）：开始计划不清勾选（原勾选服务重开与修改），
 * 所以「还没进计划」的草稿要把它们排除，加进计划时也不再重复提交。 */
export function inPlanActivity(id) {
  let found = false;
  S.plan.tasks.forEach((task) => { if (String(task.activity_id) === String(id)) found = true; });
  return found;
}

export function draftPicks() {
  return selectedItems().filter((item) => !inPlanActivity(item.id));
}

export function armedTaskByActivity(id) {
  if (!S.plan.tasks.size) return null;
  let found = null;
  S.plan.tasks.forEach((task) => {
    if (String(task.activity_id) === String(id) && String(task.status) === "submitting") found = task;
  });
  return found;
}

export function uniqueErrors(errors) {
  const seen = new Set();
  return errors.filter((error) => {
    const key = error.title + "\n" + error.text;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
