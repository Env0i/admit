import { $ } from "../../shared/dom.js";
import { S } from "../shell/state-store.js";
import { esc } from "../shell/state-time.js";
/* 我的二课视图层：抽屉里的成绩条、八类表格、加减分明细与活动得分。
 * 只读 S.score、写 DOM；点击与输入的行为在 actions.js 绑定。分数、学校要求与
 * 我的目标都只在这里变成文字和条，不写回任何存储（决策 020）。 */
import { checkDraft, draftGoals, fmt, goalsFor, itemsSummary, summarize, SCORE_LINE_ERROR } from "./state.js";

const CHECK_ICON = '<svg class="sc-ok" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7"/><path d="M4.8 8.2l2.2 2.2 4.2-4.4"/></svg>';
const DOT_GLYPH = ["0", "0", "0", "0", "0", "0", "1"];
const TARGET_WORD = "我的目标";

function termOf(state) {
  return (state.data && state.data.term) || state.term || "";
}

/* 当前生效的学校要求与目标：编辑时按草稿预览，其余时间按已存偏好（含带入） */
export function activeGoals() {
  if (S.score.editing && S.score.draft) return draftGoals(S.score.draft);
  return goalsFor(S.prefs, termOf(S.score));
}

export function paintScore() {
  const box = $("#score-body");
  if (!box) return;
  const state = S.score;
  paintTerm(state);
  if (state.loading) box.innerHTML = scoreSkeleton();
  else if (state.error) box.innerHTML = errorHtml(state);
  else if (state.data) box.innerHTML = bodyHtml(state);
  else box.innerHTML = welcomeHtml();
  paintScoreLed(state);
  paintFoot(state);
}

/* 学期下拉：可选项来自最近一次查询的学期列表，查询中禁用 */
function paintTerm(state) {
  const select = $("#score-term");
  if (!select) return;
  const data = state.data || {};
  const terms = data.terms || [];
  const current = state.loading ? (state.term || "") : (data.term || state.term || "");
  if (!terms.length) {
    select.innerHTML = '<option value="">' + esc(current || "学校当前学期") + "</option>";
    select.disabled = true;
    return;
  }
  select.disabled = !!state.loading;
  select.innerHTML = terms.map((term) => {
    const label = (term.year || "") + " " + (term.term_name || "");
    const selected = label === current ? " selected" : "";
    return '<option value="' + esc(label) + '"' + selected + ">" + esc(label) + "</option>";
  }).join("");
}

/* 头部点阵：led.js 的字库里没有小数点，这里补一个（只扩字形表，不动存量字库） */
function paintScoreLed(state) {
  const host = $("#score-led");
  if (!host || !window.LED_UI) return;
  if (!window.LED_UI.GLYPHS["."]) window.LED_UI.GLYPHS["."] = DOT_GLYPH;
  const report = state.data && state.data.report;
  if (state.loading || !report) {
    window.LED_UI.renderLed(host, "--.-", "dim");
    return;
  }
  window.LED_UI.renderLed(host, fmt(report.total), report.passed ? "green" : "amber");
}

function bodyHtml(state) {
  const data = state.data;
  const report = data.report;
  if (!report) {
    return slipHtml(state, null)
      + stateHtml("这学期还没有成绩单", "学校还没出这一学期的成绩单，可以在右上角换个学期。", false);
  }
  const sum = summarize(report, activeGoals());
  const items = itemsSummary(data.items);
  return slipHtml(state, sum) + tableHtml(sum, state) + tabsHtml(state, items, data.activities || []);
}

function slipHtml(state, sum) {
  const report = state.data && state.data.report;
  let body = "";
  if (report && state.editing) body = editRuleHtml(sum);
  else if (report) body = verdictHtml(report) + (sum && hasMarks(sum) ? ruleHtml(sum) : "");
  return '<div class="slip">'
    + '<div class="slip-row"><span class="led-wrap score-led" id="score-led" data-tone="amber"></span><span class="slip-unit">实践学分</span></div>'
    + body
    + "</div>";
}

function hasMarks(sum) {
  return sum.totalLine !== null || sum.target !== null;
}

function verdictHtml(report) {
  const passed = !!report.passed;
  const why = passed ? "八类都合格"
    : ((report.failed_names || []).length ? (report.failed_names || []).join("、") + "没达标" : "有分类没达标");
  return '<div class="slip-verdict"><span class="score-k">学校评定</span><b class="' + (passed ? "ok" : "bad") + '">'
    + (passed ? "合格" : "不合格") + '</b><span class="slip-why">' + esc(why) + "</span></div>";
}

/* 头部刻度尺：琥珀填充到总分，蓝刻度是学校及格线、白刻度是我的目标，各自没填就不画 */
function ruleHtml(sum) {
  const ticks = (sum.totalLine === null ? "" : tickHtml("", sum.totalTick))
    + (sum.target === null ? "" : tickHtml(" goal", sum.targetTick));
  const keys = [];
  if (sum.totalLine !== null) {
    keys.push(ruleKeyHtml("", "学校及格线 " + fmt(sum.totalLine, true),
      sum.schoolOver ? "已过线" : "还差 " + fmt(sum.schoolNeed)));
  }
  if (sum.target !== null) {
    keys.push(ruleKeyHtml(" goal", TARGET_WORD + " " + fmt(sum.target, true),
      sum.targetReached ? "已达到" : "还差 " + fmt(sum.targetNeed)));
  }
  return '<div class="rule"><div class="rule-track"><i class="rule-fill" style="width:' + sum.totalPct.toFixed(1) + '%"></i>'
    + ticks + '</div><div class="rule-legend">' + keys.join("") + "</div></div>";
}

function tickHtml(kind, left) {
  return '<i class="rule-tick' + kind + '" style="left:' + left.toFixed(1) + '%"></i>';
}

function ruleKeyHtml(kind, label, mark) {
  const tail = mark.indexOf("还差") === 0 ? '<em>' + esc(mark) + "</em>" : esc(mark);
  return '<span class="rule-key' + kind + '"><i class="rule-mark' + kind + '"></i>' + esc(label) + " · " + tail + "</span>";
}

/* 编辑态头部：学校及格线与我的目标两个输入框坐在刻度尺下方，草稿实时预览 */
function editRuleHtml(sum) {
  const draft = S.score.draft || { total: "", target: "", cats: {} };
  const stored = goalsFor(S.prefs, termOf(S.score));
  const ticks = (sum.totalLine === null ? "" : tickHtml("", sum.totalTick))
    + (sum.target === null ? "" : tickHtml(" goal", sum.targetTick));
  const note = stored.carriedFrom
    ? '<p class="rule-note">这学期还没填过，已带入 ' + esc(stored.carriedFrom) + " 的学校要求；改了只影响这学期。</p>"
    : "";
  return '<div class="rule"><div class="rule-track"><i class="rule-fill" style="width:' + sum.totalPct.toFixed(1) + '%"></i>'
    + ticks + '</div><div class="rule-legend rule-edit">'
    + '<label class="rule-key"><i class="rule-mark"></i>学校及格线<input class="sc-in sc-in-board" type="text" inputmode="decimal" data-score-total value="' + esc(draft.total) + '" placeholder="不设" aria-label="学校及格线（分）">分</label>'
    + '<label class="rule-key goal"><i class="rule-mark goal"></i>' + TARGET_WORD
    + '<input class="sc-in sc-in-board" type="text" inputmode="decimal" data-score-target value="' + esc(draft.target) + '" placeholder="不设" aria-label="我的目标（分）">分</label>'
    + "</div>" + note + "</div>";
}

function tableHtml(sum, state) {
  const editing = !!state.editing;
  const head = editing
    ? '<div class="score-sec-h"><span>学校最低分</span><span class="score-hint">照这学期的学校通知填，留空就是不设</span></div>'
    : '<div class="score-sec-h"><span>八类得分</span><span class="score-sec-r"><span class="score-key"><i class="sc-key-mark"></i>学校最低分</span>'
      + '<button class="score-link" type="button" data-score-action="edit">编辑要求与目标</button></span></div>';
  const edit = editing ? editFootHint() : "";
  const note = editing ? ""
    : '<p class="score-note">分数和合格与否来自学校；学校最低分、及格线和你的目标都是你照通知自己填的，学校接口不提供，按学期分开记。奖学金资格以学校通知为准。</p>';
  return '<div class="score-sec">' + head
    + '<div class="score-rows">' + sum.rows.map((row) => scoreRowHtml(row, state, editing)).join("") + "</div>"
    + minusHtml(state.data.report) + note + edit + "</div>";
}

/* 编辑态的「取消」在脚部，这里不留按钮，只给读屏一句当前在做什么 */
function editFootHint() {
  return '<p class="score-sr" role="status">正在编辑学校要求与我的目标</p>';
}

function scoreRowHtml(row, state, editing) {
  const draft = (state.draft && state.draft.cats) || {};
  const line = Object.prototype.hasOwnProperty.call(draft, row.key) ? draft[row.key] : "";
  const tail = editing
    ? '<input class="sc-in" type="text" inputmode="decimal" data-score-line="' + esc(row.key) + '" value="' + esc(line) + '" aria-label="' + esc(row.name) + '学校最低分" placeholder="不设">'
    : resultHtml(row);
  const tick = !editing && row.tick !== null
    ? '<b class="sc-tick" style="left:' + row.tick.toFixed(1) + '%"></b>' : "";
  return '<div class="score-row" data-passed="' + (row.passed ? "1" : "0") + '">'
    + '<span class="sc-name">' + esc(row.name) + "</span>"
    + '<span class="sc-bar"><i style="width:' + row.pct.toFixed(1) + '%"></i>' + tick + "</span>"
    + '<span class="sc-num">' + esc(fmt(row.score, true)) + "</span>"
    + '<span class="sc-tail">' + tail + "</span></div>";
}

/* 结果列永远先写学校结论：合格画对勾；不合格写红字，填了线再跟一行还差 */
function resultHtml(row) {
  const need = row.line !== null && row.need > 0 ? "还差 " + fmt(row.need, true) : "";
  if (!row.passed) {
    return '<span class="sc-flag bad">不合格' + (need ? "<small>" + esc(need) + "</small>" : "") + "</span>";
  }
  return '<span class="sc-flag ok" role="img" aria-label="合格" title="合格">' + CHECK_ICON + "</span>"
    + (need ? '<small class="sc-need">' + esc(need) + "</small>" : "");
}

function minusHtml(report) {
  return '<p class="score-minus"><span>累计减分</span><b>' + esc(fmt(report.minus || 0)) + "</b>"
    + '<small>学校总评里已经扣过，这里只列出明细，不重复扣。</small></p>';
}

function tabsHtml(state, items, activities) {
  const tab = state.tab === "mine" ? "mine" : "items";
  const count = tab === "mine" ? activities.length : items.count;
  return '<div class="score-sec score-lists">'
    + '<div class="score-tabs" role="tablist">'
    + tabButton("items", "加减分明细", items.count, tab) + tabButton("mine", "我的活动", activities.length, tab)
    + "</div>"
    + '<div class="score-list">' + (tab === "mine" ? activitiesHtml(activities) : itemsHtml(items)) + "</div>"
    + '<p class="score-sr" role="status">当前显示 ' + esc(tab === "mine" ? "我的活动" : "加减分明细") + "，共 " + count + " 项。</p></div>";
}

function tabButton(tab, label, count, active) {
  const on = tab === active;
  return '<button class="score-tab" type="button" role="tab" data-score-action="tab" data-tab="' + tab
    + '" aria-selected="' + (on ? "true" : "false") + '">' + esc(label) + " <b>" + count + "</b></button>";
}

function itemsHtml(items) {
  const bonus = items.bonus.length ? itemGroup("加分", "plus", items.bonus) : "";
  const minus = items.minus.length ? itemGroup("减分", "minus", items.minus) : "";
  if (!bonus && !minus) return '<p class="score-note">这学期还没有加减分明细。</p>';
  return bonus + minus;
}

function itemGroup(title, kind, rows) {
  const total = rows.reduce((acc, row) => acc + (Number(row.points) || 0), 0);
  const sign = kind === "plus" ? "+" : "−";
  return '<div class="score-group"><h3>' + title + " " + rows.length + ' 项 <b class="' + kind + '">'
    + sign + esc(fmt(Math.abs(total))) + "</b></h3>"
    + rows.map((row) => '<div class="score-item"><span class="si-type">' + esc(row.type) + "</span>"
      + '<span class="si-name">' + esc(row.name) + "</span>"
      + '<span class="si-pts ' + kind + '">' + sign + esc(fmt(Math.abs(Number(row.points) || 0))) + "</span></div>").join("")
    + "</div>";
}

function activitiesHtml(rows) {
  if (!rows.length) return '<p class="score-note">这学期还没有活动得分。</p>';
  return rows.map((row) => '<div class="score-item"><span class="si-type">' + esc(row.type) + "</span>"
    + '<span class="si-name">' + esc(row.name) + '</span><span class="si-date">' + esc(row.date) + "</span>"
    + '<span class="si-pts ' + (row.points === null ? "pending" : "plus") + '">'
    + (row.points === null ? "还没认定" : "+" + esc(fmt(row.points))) + "</span></div>").join("");
}

/* 失败态：登录失效与快开抢用琥珀块，其余用中性块；点阵照旧变暗，正文只留这一块 */
function errorHtml(state) {
  const kind = String(state.error || "worker");
  const titles = {
    login: "登录已失效", plan_soon: "快开抢了，先不查", network: "连不上学校",
    busy: "正在忙", closing: "程序正在关闭", site: "学校没有返回数据",
    worker: "查询没有完成", terms_required: "先同意条款",
  };
  const fixed = {
    login: "先在顶栏重新登录，再点「重新查询」。",
    plan_soon: "计划里有场次离开放不到 5 分钟，这一批报完再查。",
  };
  const title = titles[kind] || "查询没有完成";
  const warn = kind === "login" || kind === "plan_soon";
  return '<div class="slip slip-empty"><span class="led-wrap score-led" id="score-led" data-tone="dim"></span>'
    + '<span class="slip-unit">实践学分</span></div>'
    + stateHtml(title, fixed[kind] || stateBody(title, state.errorText), warn);
}

/* 正文若以标题开头，去掉重复的那句和紧跟的标点；去掉后为空就用兜底句 */
function stateBody(title, raw) {
  let text = String(raw || "").trim();
  if (text.indexOf(title) === 0) {
    text = text.slice(title.length).replace(/^[，,：:、；;。\s]+/, "").trim();
  }
  return text || "稍后再试。";
}

function stateHtml(title, text, warn) {
  return '<div class="score-state"' + (warn ? ' data-tone="warn"' : ' data-tone="neutral"') + ' role="status">'
    + "<b>" + esc(title) + "</b>" + esc(text) + "</div>";
}

function welcomeHtml() {
  return '<div class="slip slip-empty"><span class="led-wrap score-led" id="score-led" data-tone="dim"></span>'
    + '<span class="slip-unit">实践学分</span></div>'
    + '<div class="score-sec"><p class="score-note">点下面的「重新查询」读一次本人的二课成绩。</p></div>';
}

function scoreSkeleton() {
  const rows = new Array(8).fill('<div class="score-row skel"><i></i><i></i><i></i></div>').join("");
  return '<div class="slip"><span class="led-wrap score-led" id="score-led" data-tone="dim"></span>'
    + '<span class="slip-unit">实践学分</span></div>'
    + '<div class="score-sec"><p class="score-note" role="status">正在向学校查询</p>'
    + '<div class="score-rows">' + rows + "</div></div>";
}

function paintFoot(state) {
  const foot = $("#score-foot");
  if (!foot) return;
  if (state.editing) {
    foot.innerHTML = '<div class="score-edit-foot">'
      + '<span class="score-err" id="score-edit-err" role="alert" hidden></span>'
      + '<button class="btn btn-text bad" type="button" data-score-action="clear">全部清空</button><span class="grow"></span>'
      + '<button class="btn btn-line" type="button" data-score-action="cancel">取消</button>'
      + '<button class="btn btn-solid" type="button" id="btn-score-save" data-score-action="save" disabled>保存</button>'
      + "</div>";
    refreshEditState();
    return;
  }
  const when = state.queriedAt ? state.queriedAt + " 查询，" : "";
  foot.innerHTML = '<div class="score-foot-bar"><span class="score-when">' + esc(when)
    + '只在这次运行里显示，不存到电脑上</span>'
    + '<button class="btn btn-line" type="button" data-score-action="query"' + (state.loading ? " disabled" : "") + ">重新查询</button></div>";
}

/* 编辑中只改校验结果与按钮状态：不重画整块，输入框的光标与内容不动 */
export function refreshEditState() {
  const draft = S.score.draft || { cats: {} };
  const check = checkDraft(draft);
  document.querySelectorAll("#score .sc-in").forEach((input) => {
    const key = input.dataset.scoreLine !== undefined ? input.dataset.scoreLine
      : (input.dataset.scoreTarget !== undefined ? "target" : "total");
    const bad = check.problems.indexOf(key) >= 0;
    input.classList.toggle("bad", bad);
    input.setAttribute("aria-invalid", bad ? "true" : "false");
  });
  const err = $("#score-edit-err");
  if (err) {
    err.hidden = check.ok;
    err.textContent = check.ok ? "" : "有 " + check.problems.length + " 项没填对：" + SCORE_LINE_ERROR;
  }
  const save = $("#btn-score-save");
  if (save) save.disabled = !check.ok;
}
