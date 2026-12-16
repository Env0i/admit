import { S } from "../shell/state-store.js";
import { toTs } from "../shell/state-time.js";
/* 按规则自动加入的状态投影与 S.autoJoin 的唯一写入方（只读写状态与活动数据，
 * 不碰 DOM、不发请求；别的模块只读 S.autoJoin，改它一律经本文件下面几个函数）。 */
import { availableTypes, normalizeTypeFilter } from "../list/state-types.js";

export const DEFAULT_AUTO_JOIN_SETTINGS = {
  enabled: false,
  types: [],
  skip_no_cancel: true,
  daily_limit: 0,
  min_points: 0,
  confirmed_at: "",
};

export const PREREQ_ITEMS = [
  { key: "credentials", label: "已保存账号密码", missingText: "账号密码还没保存。", actionLabel: "去保存" },
  { key: "ocr", label: "验证码识别已启用", missingText: "验证码识别还没启用。", actionLabel: "去启用" },
  { key: "clock", label: "北京时间已校准", missingText: "北京时间还没校准。", actionLabel: "去校准" },
  { key: "terms", label: "已同意当前条款", missingText: "还没同意当前版本使用条款。", actionLabel: "看条款" },
];

export function normalizeAutoJoinSettings(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const limit = Number(src.daily_limit);
  const pts = Number(src.min_points);
  return {
    enabled: !!src.enabled,
    types: normalizeTypeFilter(src.types),
    skip_no_cancel: src.skip_no_cancel === undefined ? true : !!src.skip_no_cancel,
    daily_limit: isFinite(limit) && limit > 0 ? Math.floor(limit) : 0,
    min_points: isFinite(pts) && pts > 0 ? pts : 0,
    confirmed_at: String(src.confirmed_at || ""),
  };
}

export function mergeAutoJoinState(prev, incoming) {
  const base = prev && typeof prev === "object" ? prev : {};
  const st = incoming && incoming.state && typeof incoming.state === "object"
    ? incoming.state
    : (incoming && typeof incoming === "object" ? incoming : {});
  return {
    ok: st.ok !== undefined ? !!st.ok : !!base.ok,
    demo: st.demo !== undefined ? !!st.demo : !!(base.demo || S.demo),
    settings: normalizeAutoJoinSettings(st.settings !== undefined ? st.settings : base.settings),
    missing: Array.isArray(st.missing) ? st.missing.slice() : (Array.isArray(base.missing) ? base.missing.slice() : []),
    feishu: st.feishu !== undefined ? !!st.feishu : !!base.feishu,
    today: st.today !== undefined ? (Number(st.today) || 0) : (Number(base.today) || 0),
    paused: st.paused !== undefined ? !!st.paused : !!base.paused,
    picked: Array.isArray(st.picked) ? st.picked.slice() : (Array.isArray(base.picked) ? base.picked.slice() : []),
    notices: Array.isArray(st.notices) ? st.notices.slice() : (Array.isArray(base.notices) ? base.notices.slice() : []),
    dismissedBanners: Array.isArray(base.dismissedBanners) ? base.dismissedBanners.slice() : [],
    askDropOpen: !!base.askDropOpen && Array.isArray(st.picked) ? (st.picked.length > 0 && !!st.settings && !!st.settings.enabled && !!base.askDropOpen) : false,
    clashChoice: base.clashChoice && typeof base.clashChoice === "object" ? Object.assign({}, base.clashChoice) : {},
    /* 被规则场次顶掉勾选的卡片：activityId → {ruleId, name}，用户重新勾上才清 */
    ruleReplaced: base.ruleReplaced && typeof base.ruleReplaced === "object" ? Object.assign({}, base.ruleReplaced) : {},
    appendPendingId: String(base.appendPendingId || ""),
    /* 撞时间的提问也只存在界面侧：推送不带它，合并时保留，否则后端一推送提问就收起；
     * 推送后已经不撞了也无妨，卡片会先重算是否撞时间再决定问不问 */
    clashAskId: String(base.clashAskId || ""),
    /* 一次加入在途与没加进去的原因只存在界面侧，后端状态推送不带，不能随合并丢掉 */
    appendManyPending: String(base.appendManyPending || ""),
    appendSkipped: base.appendSkipped && typeof base.appendSkipped === "object" ? Object.assign({}, base.appendSkipped) : {},
  };
}

/* 界面侧只存在内存里的五个字段：在途标记、撞时间提问、一次加入的在途与跳过原因。
 * 新加界面侧字段要同时加进 mergeAutoJoinState 与这份名单，否则一次后端推送就会冲掉。 */
const AUTO_JOIN_UI_KEYS = ["askDropOpen", "clashAskId", "appendPendingId", "appendManyPending", "appendSkipped"];

/* 取一个可写的自动加入对象：状态缺失或不是对象时先兜底成空对象。 */
function ensureAutoJoin() {
  if (!S.autoJoin || typeof S.autoJoin !== "object") S.autoJoin = {};
  return S.autoJoin;
}

/* 后端推来的自动加入状态：payload 原样透传，带 state 的包装与裸状态两种形状
 * 都由 mergeAutoJoinState 自己认。 */
export function applyAutoJoinState(payload) {
  S.autoJoin = mergeAutoJoinState(S.autoJoin, payload);
}

/* 界面侧状态只认名单里的键：patch 没带的键不动，名单外的键忽略。
 * 后端推来的字段只经 applyAutoJoinState 合并，在途、提问与跳过原因才走这里。 */
export function setAutoJoinUi(patch) {
  if (!patch || typeof patch !== "object") return;
  const aj = ensureAutoJoin();
  AUTO_JOIN_UI_KEYS.forEach((key) => {
    if (Object.prototype.hasOwnProperty.call(patch, key)) aj[key] = patch[key];
  });
}

/* 记下被规则场次顶掉勾选的卡片：activityId → {ruleId, name}，用户重新勾上才清。 */
export function markRuleReplaced(activityId, row) {
  const aj = ensureAutoJoin();
  if (!aj.ruleReplaced || typeof aj.ruleReplaced !== "object") aj.ruleReplaced = {};
  aj.ruleReplaced[String(activityId)] = row;
}

/* 重新勾上时清掉旧的顶替记录；没有记录就什么也不做。 */
export function clearRuleReplaced(activityId) {
  const aj = S.autoJoin;
  if (!aj || !aj.ruleReplaced || typeof aj.ruleReplaced !== "object") return;
  delete aj.ruleReplaced[String(activityId)];
}

/* 横幅「知道了」：记下本次运行内已读的通知编号，不落盘。 */
export function dismissAutoJoinBanner(noticeId) {
  const id = String(noticeId || "");
  if (!id) return;
  const aj = ensureAutoJoin();
  if (!Array.isArray(aj.dismissedBanners)) aj.dismissedBanners = [];
  if (aj.dismissedBanners.indexOf(id) < 0) aj.dismissedBanners.push(id);
}

/* 与条件清单同口径的缺项计数：只数 PREREQ_ITEMS 认得的缺项，全是认不得的缺项时按 1 步算 */
function missingPrereqInfo(missing) {
  const list = Array.isArray(missing) ? missing : [];
  const known = PREREQ_ITEMS.filter((p) => list.indexOf(p.key) >= 0);
  const count = known.length || (list.length ? 1 : 0);
  return { list: list, known: known, count: count };
}

/* 异常态（缺前提条件）优先于开启态绿点：只写还差几步，不承诺「不会报」 */
export function autoJoinStatusView(aj) {
  const cur = aj && typeof aj === "object" ? aj : {};
  const missing = missingPrereqInfo(cur.missing).count;
  if (cur.demo || S.demo) return { tone: "grey", text: "演示模式不会自动加入", missing: missing };
  const cfg = normalizeAutoJoinSettings(cur.settings);
  if (!cfg.enabled) return { tone: "grey", text: "没开", missing: missing };
  if (missing > 0) {
    const text = missing === 1 ? "已开启 · 还差一步没做好" : "已开启 · 还差 " + missing + " 步没做好";
    return { tone: "amber", text: text, missing: missing };
  }
  const pickedLen = Array.isArray(cur.picked) ? cur.picked.length : 0;
  const text = pickedLen > 0
    ? "已开启 · 规则已选 " + pickedLen + " 场，到点自动报"
    : "已开启 · 今天选中 " + (Number(cur.today) || 0) + " 场";
  return { tone: "green", text: text, missing: 0 };
}

export function autoJoinStatusText(aj) {
  return autoJoinStatusView(aj).text;
}

export function autoJoinTypeChoices(items, selectedTypes) {
  return availableTypes(items, selectedTypes);
}

/* 条件清单：前三项常驻，条款只在没同意时列出；「还差 N 步」按同一份缺项数（2026-12-14） */
export function autoJoinPrereqRows(missing) {
  const miss = new Set(Array.isArray(missing) ? missing : []);
  return PREREQ_ITEMS.filter((item, i) => i < 3 || miss.has(item.key)).map((item) => ({
    key: item.key, label: item.label, ok: !miss.has(item.key),
  }));
}

export function autoJoinPrereqBanner(missing) {
  const info = missingPrereqInfo(missing);
  if (!info.count) return null;
  /* 和清单同一份：只数认得的缺项、按清单顺序取第一项；全是认不得的才退回通用一句 */
  const first = info.known[0] || {
    key: String(info.list[0]), missingText: "前提条件还没完成。", actionLabel: "去处理",
  };
  const head = info.count > 1 ? "还差 " + info.count + " 步，先做这一步：" : "还差一步：";
  return { key: first.key, text: head + first.missingText, actionLabel: first.actionLabel };
}

export function autoJoinConfirmTypesText(types) {
  const list = normalizeTypeFilter(types);
  return list.length ? list.map((t) => "「" + t + "」").join("") : "（还没选类型）";
}

export function pickedById(aj) {
  const map = new Map();
  ((aj && aj.picked) || []).forEach((row) => {
    if (row && row.id) map.set(String(row.id), row);
  });
  return map;
}

/* 举办时段是否重叠：和已报名冲突、计划冲突同一套半开区间比较 */
function timesOverlap(left, right) {
  const ls = toTs(left && left.act_start);
  const le = toTs(left && left.act_end);
  const rs = toTs(right && right.act_start);
  const re = toTs(right && right.act_end);
  return !!(ls && le && rs && re && ls < re && rs < le);
}

export function clashWithPicked(item, aj) {
  if (!item || !item.id) return null;
  const picked = (aj && aj.picked) || [];
  const aid = String(item.id);
  for (let i = 0; i < picked.length; i += 1) {
    const row = picked[i];
    if (!row || String(row.id) === aid) continue;
    const target = S.byId.get(String(row.id)) || row;
    if (timesOverlap(item, target)) return Object.assign({}, row, { name: String(row.name || target.name || row.id) });
  }
  return null;
}

export function unresolvedSelectedPickedClashes(aj) {
  const out = [];
  S.selected.forEach((aid) => {
    const item = S.byId.get(aid);
    if (item && clashWithPicked(item, aj)) out.push(aid);
  });
  return out;
}

/* 草稿里和这条规则通知的活动撞时间的场次：口径与 clashWithPicked 相同（半开区间重叠），
 * 取第一场。横幅正文与「已按规则报」提示共用这一处判断 */
export function selectedClashWithNotice(aj, notice) {
  if (!notice || !notice.activity_id) return null;
  const target = S.byId.get(String(notice.activity_id));
  if (!target) return null;
  const clashes = selectedClashesWith(target);
  return clashes.length ? clashes[0] : null;
}

/* 草稿里和给定活动撞时间的全部场次（id 列表，按 S.selected 顺序） */
export function selectedClashesWith(target) {
  const out = [];
  if (!target) return out;
  S.selected.forEach((aid) => {
    const item = S.byId.get(String(aid));
    if (item && timesOverlap(item, target)) out.push(item);
  });
  return out;
}
