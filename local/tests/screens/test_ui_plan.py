#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并测试模块：test_ui_plan.py（来源：test_plan_machine.py, test_plan_transitions.py, test_ui_plan_board.py, test_ui_plan_flow.py）。

@author Env0i
"""
from __future__ import annotations

# ==================== 源自 test_plan_machine.py ====================
"""计划栏标题区的状态机：十九个阶段、判断先后、样子表与每个阶段的现状文字。

三件事分开守：`boardPhase` 只看事实、按原分支的先后给出一个阶段；`BOARD_STYLE` 的键与阶段
一一对应；整页沙箱里每个阶段各摆一次，标签、标题、副行都要与改结构之前一字不差。

网格就在本文件里（`GRID`），用的是测试自带的沙箱：不读证据目录、不复制仓库。

@author Env0i
"""

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))

from fixtures.ui_harness import run_js  # noqa: E402

PHASES = ("first_use", "logging_in", "result", "terms_hold", "broken", "list_error",
          "list_loading", "run_target", "run_settling", "run_preparing", "next_open",
          "next_upcoming", "school_empty", "clock_pending", "none_eligible",
          "none_upcoming", "selected_paused", "editing", "selected")

# 整页网格：把状态摆成各种组合，每个组合都问一次 boardPhase 再画一次标题区。
# 「每个阶段挑一种最有代表性的样子」（NAMED）供逐字对照，其余铺开只为把分支压满。
GRID = r"""
const OUT = { total: 0, rows: [], phases: {}, named: {}, machine: typeof boardPhase === "function" };
const realClock = businessNowMs;
const mk = (id, name, signed, start, end) => normalize({ id: id, name: name, place: "学生公寓",
  signed: signed, checkin_required: false, checkout_required: false,
  sign_start: start, sign_end: end,
  act_start: "2099-01-04 09:00:00", act_end: "2099-01-04 11:00:00" });
const SETS = {
  empty: [],
  signed: [mk("s1", "已报场", true, "2026-11-06 09:00:00", "2026-11-06 20:00:00")],
  open: [mk("o1", "开放场", false, "2026-11-06 13:00:00", "2026-11-06 20:00:00"),
         mk("o2", "第二场", false, "2026-11-06 13:30:00", "2026-11-06 21:00:00")],
  future: [mk("f1", "未来场", false, "2026-11-07 09:00:00", "2026-11-08 09:00:00"),
           mk("f2", "再一场", false, "2026-11-09 09:00:00", "2026-11-10 09:00:00")],
};
const terminal = () => ({
  id: "p1", status: "partial", gen: 1,
  tasks: new Map([["t1", { task_id: "t1", activity_id: "o1", name: "开放场", status: "success" }]]),
});
const RUNS = {
  submitting: () => ({
    id: "p1", status: "running", gen: 1,
    tasks: new Map([["t1", { task_id: "t1", activity_id: "o1", name: "开放场", status: "submitting",
      attempts: 2, signup_mode: "instant_signup", sign_start: "2026-11-06 13:00:00" }]]),
  }),
  arming: () => ({
    id: "p1", status: "running", gen: 1,
    tasks: new Map([["t1", { task_id: "t1", activity_id: "o1", name: "开放场", status: "waiting",
      attempts: 0, signup_mode: "instant_signup", sign_start: "2026-11-06 13:00:00" }]]),
  }),
  waiting: () => ({
    id: "p1", status: "running", gen: 1,
    tasks: new Map([["t1", { task_id: "t1", activity_id: "f1", name: "未来场", status: "waiting",
      attempts: 0, signup_mode: "pre_register", sign_start: "2026-11-07 09:00:00" }]]),
  }),
  settling: () => ({
    id: "p1", status: "running", gen: 1,
    tasks: new Map([["t1", { task_id: "t1", activity_id: "o1", name: "开放场", status: "success" }]]),
  }),
  preparing: () => ({ id: "p1", status: "running", gen: 1, tasks: new Map() }),
};
const blank = () => {
  const tag = $("#board-tag");
  tag.dataset = {};
  $("#board-tag-text").textContent = "";
  const box = $("#selected");
  box.className = "";
  box.textContent = "";
  $("#selected-meta").innerHTML = "";
  $("#board-text").innerHTML = "";
};
const reset = (d) => {
  S.demo = d.demo;
  S.busy = d.busy;
  S.listState = d.listState;
  S.online = true;
  S.terms = { version: "v1", acceptedVersion: d.terms === "accepted" ? "v1" : "",
    acceptedAt: "", declined: d.terms === "declined", prompted: true,
    unknown: d.terms === "unknown" };
  S.login = { present: d.present, ok: true, result: "valid", checking: false,
    loginPending: d.loginPending, view: { state: "ok" }, preLoginSnapshot: null };
  S.runtime = { error: d.broken ? "missing" : null, checkPending: false, listPending: false,
    roundError: null };
  S.items = SETS[d.items];
  S.byId = new Map(S.items.map((i) => [String(i.id), i]));
  S.selected = new Set(S.items.slice(0, d.sel).map((i) => String(i.id)));
  S.editing = d.editing ? { ids: [], doneN: 0 } : null;
  S.plan = { id: null, status: "idle", tasks: new Map(), gen: 1 };
  S.resultOpen = false;
  S.resultSel = null;
  S.cancel = { busyId: null };
  S.starting = false;
  S.stopping = false;
  setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
  businessNowMs = d.clock ? realClock : () => null;
  if (d.result) {
    S.plan = terminal();
    S.resultOpen = true;
    S.resultSel = selectionSignature();
  }
  if (d.run) S.plan = RUNS[d.run]();
};
const read = () => ({
  tone: $("#board-tag").dataset.tone,
  dot: $("#board-tag").dataset.dot,
  tag: $("#board-tag-text").textContent,
  cls: $("#selected").className,
  title: $("#selected").textContent,
  meta: $("#selected-meta").innerHTML,
  /* 副行有两支写 innerHTML、其余写 textContent：桩里两者不联动，两个都读才比得全 */
  text: $("#board-text").textContent,
  html: $("#board-text").innerHTML,
});
const factsOf = () => {
  const next = boardTargetItem();
  return { busy: S.busy, present: S.login.present, runtimeError: !!S.runtime.error,
    loginPending: !!S.login.loginPending, resultMode: resultMode(), termsLocked: termsLocked(),
    listState: S.listState, itemsCount: S.items.length, selectedCount: selectedItems().length,
    hasNext: !!next, nextOpenNow: !!next && stateOf(next) === "open",
    clockKnown: bnowS() !== null, demo: S.demo, editing: !!S.editing,
    runPhase: executionView().phase };
};
const push = (d, name) => {
  reset(d);
  const facts = factsOf();
  const phase = OUT.machine ? boardPhase(facts) : null;
  blank();
  paintSelected();
  const row = read();
  OUT.total += 1;
  OUT.rows.push(row);
  if (phase) OUT.phases[phase] = (OUT.phases[phase] || 0) + 1;
  if (name) OUT.named[name] = row;
};
/* 每个阶段挑一种最有代表性的样子，供新测试逐字对照；另加两个表里会分叉的写法 */
const BASE_IDLE = { busy: false, run: null, present: true, loginPending: false, broken: false,
  listState: "ready", terms: "accepted", items: "empty", sel: 0, result: false,
  editing: false, clock: true, demo: false };
const NAMED = [
  ["first_use", { present: false }],
  ["logging_in", { loginPending: true }],
  ["result", { result: true }],
  ["terms_hold", { terms: "locked" }],
  ["terms_hold_unknown", { terms: "unknown" }],
  ["broken", { broken: true, listState: "idle" }],
  ["list_error", { listState: "error", items: "empty" }],
  ["list_loading", { listState: "loading", items: "open" }],
  ["run_target", { busy: true, run: "submitting" }],
  ["run_settling", { busy: true, run: "settling" }],
  ["run_preparing", { busy: true, run: "preparing" }],
  ["next_open", { items: "open" }],
  ["next_upcoming", { items: "future" }],
  ["school_empty", { items: "empty" }],
  ["clock_pending", { items: "signed", clock: false }],
  ["none_eligible", { items: "signed" }],
  ["none_upcoming", { items: "signed", listState: "idle" }],
  ["selected_paused", { items: "open", sel: 1, terms: "locked" }],
  ["editing", { items: "open", sel: 1, editing: true }],
  ["selected", { items: "open", sel: 1 }],
  ["selected_two", { items: "open", sel: 2 }],
];
for (const item of NAMED) push(Object.assign({}, BASE_IDLE, item[1]), item[0]);
const IDLE = [];
for (const present of [true, false, undefined])
for (const loginPending of [false, true])
for (const broken of [false, true])
for (const listState of ["ready", "loading", "error", "idle"])
for (const terms of ["accepted", "locked", "unknown"])
for (const items of ["empty", "signed", "open", "future"])
for (const result of [false, true])
for (const editing of [false, true])
for (const clock of [true, false])
for (const demo of [false, true]) {
  const top = items === "empty" ? 1 : 3;
  for (let sel = 0; sel < top; sel += 1) {
    IDLE.push({ busy: false, run: null, present: present, loginPending: loginPending,
      broken: broken, listState: listState, terms: terms, items: items, sel: sel,
      result: result, editing: editing, clock: clock, demo: demo });
  }
}
for (const d of IDLE) push(d);
for (const loginPending of [false, true])
for (const run of ["submitting", "arming", "waiting", "settling", "preparing"])
for (const items of ["empty", "open"])
for (const terms of ["accepted", "locked"])
for (const present of [true, false])
for (const sel of [0, 1]) {
  push({ busy: true, run: run, present: present, loginPending: loginPending, broken: false,
    listState: "ready", terms: terms, items: items, sel: sel, result: false,
    editing: false, clock: true, demo: false });
}
out.push(OUT);
"""


def facts(**kw) -> dict:
    """一条事实：默认是「没在跑、登录过、列表空、没选场」的平静状态。"""
    base = {"busy": False, "present": True, "runtimeError": False, "loginPending": False,
            "resultMode": False, "termsLocked": False, "listState": "idle", "itemsCount": 0,
            "selectedCount": 0, "hasNext": False, "nextOpenNow": False, "clockKnown": True,
            "demo": False, "editing": False, "runPhase": "idle"}
    base.update(kw)
    return base


# 每个阶段各一条，再加「谁压过谁」的八条
CASES = [
    ("first_use", facts(present=False), "first_use"),
    ("logging_in", facts(loginPending=True), "logging_in"),
    ("result", facts(resultMode=True), "result"),
    ("terms_hold", facts(termsLocked=True), "terms_hold"),
    ("broken", facts(runtimeError=True), "broken"),
    ("list_error", facts(listState="error"), "list_error"),
    ("list_loading", facts(listState="loading"), "list_loading"),
    ("run_waiting", facts(busy=True, runPhase="waiting"), "run_target"),
    ("run_arming", facts(busy=True, runPhase="arming"), "run_target"),
    ("run_submitting", facts(busy=True, runPhase="submitting"), "run_target"),
    ("run_settling", facts(busy=True, runPhase="settling"), "run_settling"),
    ("run_preparing", facts(busy=True, runPhase="preparing"), "run_preparing"),
    ("run_idle", facts(busy=True, runPhase="idle"), "run_preparing"),
    ("next_open", facts(hasNext=True, nextOpenNow=True), "next_open"),
    ("next_upcoming", facts(hasNext=True), "next_upcoming"),
    ("school_empty", facts(listState="ready"), "school_empty"),
    ("clock_pending", facts(listState="ready", itemsCount=1, clockKnown=False), "clock_pending"),
    ("clock_pending_demo", facts(listState="ready", itemsCount=1, clockKnown=False,
                                 demo=True), "none_eligible"),
    ("none_eligible", facts(listState="ready", itemsCount=1), "none_eligible"),
    ("none_upcoming", facts(itemsCount=1), "none_upcoming"),
    ("selected_paused", facts(selectedCount=1, termsLocked=True), "selected_paused"),
    ("editing", facts(selectedCount=1, editing=True), "editing"),
    ("selected", facts(selectedCount=1), "selected"),
    ("login_over_result", facts(loginPending=True, resultMode=True), "logging_in"),
    ("result_over_terms", facts(resultMode=True, termsLocked=True), "result"),
    ("busy_over_empty", facts(busy=True, listState="ready"), "run_preparing"),
    ("first_use_needs_idle", facts(present=False, busy=True, runPhase="preparing"),
     "run_preparing"),
    ("first_use_needs_healthy", facts(present=False, runtimeError=True), "broken"),
    ("terms_with_selection", facts(termsLocked=True, selectedCount=2), "selected_paused"),
    ("editing_needs_selection", facts(editing=True, listState="ready", itemsCount=1),
     "none_eligible"),
]

# 每个阶段在整页沙箱里画出来的现状（照改结构之前的实际输出抄）
EXPECTED = {
    "first_use": {"tone": "off", "dot": "true", "tag": "首次使用", "title": "登录后开始",
                  "text": "登录后自动加载。"},
    "logging_in": {"tone": "amber", "dot": "true", "tag": "登录中", "title": "正在打开登录窗口",
                   "text": "在浏览器里登完再回来；中途关掉窗口会保留原来的登录状态。"},
    "result": {"tone": "green", "dot": "true", "tag": "报名成功", "title": "报名计划完成",
               "text": "每场结束时都向学校核对过。"},
    "terms_hold": {"tone": "off", "dot": "true", "tag": "已暂停", "title": "同意条款后才能报名",
                   "text": "登录、活动列表和报名计划都停用了。帮助和设置照常可用。"},
    "broken": {"tone": "red", "dot": "true", "tag": "不可用", "title": "暂时不能报名",
               "text": "程序组件缺失，处理办法在顶部提示里。"},
    "list_error": {"tone": "red", "dot": "true", "tag": "需重试", "title": "活动暂时没加载",
                   "text": "具体原因看左边列表的提示。"},
    "list_loading": {"tone": "off", "dot": "true", "tag": "加载中", "title": "活动列表正在加载",
                     "text": "先等这一次加载结束。"},
    "run_target": {"tone": "red", "dot": "true", "tag": "正在提交", "title": "开放场",
                   "text": "已提交 2 次"},
    "run_settling": {"tone": "amber", "dot": "true", "tag": "汇总中", "title": "正在汇总结果",
                     "text": "每一场都结束了，正在汇总这一轮的结果。"},
    "run_preparing": {"tone": "amber", "dot": "true", "tag": "准备中", "title": "正在准备报名",
                      "text": "计划已经接管，正在核对每一场的开放时间。"},
    "next_open": {"tone": "amber", "dot": "false", "tag": "开放中", "title": "开放场",
                  "text": "", "meta_has": "学生公寓"},
    "next_upcoming": {"tone": "amber", "dot": "true", "tag": "下一场", "title": "未来场",
                      "text": "", "meta_has": "学生公寓"},
    "school_empty": {"tone": "off", "dot": "true", "tag": "暂时没有", "title": "学校当前没有活动",
                     "text": "稍后刷新再看。"},
    "clock_pending": {"tone": "amber", "dot": "true", "tag": "时间待校准", "title": "时间待校准",
                      "text": "校准北京时间后才能判断哪些场次可以报名。查看时间详情",
                      "html_has": "data-open-clock"},
    "none_eligible": {"tone": "off", "dot": "true", "tag": "暂时没有", "title": "没有可报名的场次",
                      "text": "列表里的活动已报名、已截止或还没公布报名时间。"},
    "none_upcoming": {"tone": "off", "dot": "true", "tag": "暂时没有",
                      "title": "近期没有要开放的活动",
                      "text": "可能还没公布报名时间，也可能都报过了。过一会儿点「刷新」看看。"},
    "selected_paused": {"tone": "off", "dot": "true", "tag": "已暂停", "title": "已选 1 场",
                        "text": "1 场立即报名"},
    "editing": {"tone": "amber", "dot": "true", "tag": "修改中", "title": "已选 1 场",
                "text": "1 场立即报名"},
    "selected": {"tone": "amber", "dot": "true", "tag": "报名计划", "title": "已选 1 场",
                 "text": "1 场立即报名"},
}

_GRID_CACHE: dict = {}


def grid() -> dict:
    """跑一次整张网格：总组数、阶段命中数、每阶段一条现状。"""
    if not _GRID_CACHE:
        _GRID_CACHE.update(run_js(GRID)[0])
    return _GRID_CACHE


class PhaseTableTests(unittest.TestCase):
    def test_phases_are_frozen_and_in_order(self):
        got = run_js(r"""
out.push({ frozen: Object.isFrozen(BOARD_PHASES), phases: BOARD_PHASES.slice(),
  table: typeof BOARD_STYLE === "object" && BOARD_STYLE ? Object.keys(BOARD_STYLE) : null });
""")[0]
        self.assertTrue(got["frozen"], "BOARD_PHASES 必须冻结")
        self.assertEqual(tuple(got["phases"]), PHASES)
        self.assertIsNotNone(got["table"], "view.js 要导出按阶段取的样子表")
        self.assertEqual(sorted(got["table"]), sorted(PHASES), "样子表的键要与阶段一一对应")

    def test_phase_choices_and_their_order(self):
        cases = [c[1] for c in CASES]
        got = run_js("const cases = %s;\nout.push(cases.map((c) => boardPhase(c)));"
                     % json.dumps(cases, ensure_ascii=False))[0]
        for (name, _, want), got_phase in zip(CASES, got):
            self.assertEqual(got_phase, want, "%s 应落到 %s" % (name, want))

    def test_grid_runs_every_phase_at_least_once(self):
        data = grid()
        self.assertTrue(data["machine"], "网格里应当能调到 boardPhase")
        for phase in PHASES:
            self.assertGreater(data["phases"].get(phase, 0), 0, "网格没覆盖到 %s" % phase)
        self.assertEqual(data["total"], len(data["rows"]))
        self.assertGreater(data["total"], 1000, "网格太小，覆盖不住分支")


class BoardTextTests(unittest.TestCase):
    def test_every_phase_draws_its_current_text(self):
        named = grid()["named"]
        for phase in PHASES:
            want = EXPECTED[phase]
            got = named[phase]
            self.assertEqual(got["tag"], want["tag"], "%s 的标签字" % phase)
            self.assertEqual(got["tone"], want["tone"], "%s 的标签色调" % phase)
            self.assertEqual(got["dot"], want["dot"], "%s 的圆点" % phase)
            self.assertEqual(got["title"], want["title"], "%s 的标题" % phase)
            self.assertEqual(got["cls"], "b-title", "%s 的标题 class" % phase)
            if "text" in want:
                self.assertEqual(got["text"], want["text"], "%s 的副行" % phase)
            if "meta_has" in want:
                self.assertIn(want["meta_has"], got["meta"], "%s 的地点时间" % phase)
            if "html_has" in want:
                self.assertIn(want["html_has"], got["html"], "%s 的副行 HTML" % phase)

    def test_terms_unknown_and_two_selected_keep_their_wording(self):
        named = grid()["named"]
        self.assertEqual(named["terms_hold_unknown"]["title"], "重新确认条款后才能报名")
        self.assertEqual(named["terms_hold_unknown"]["text"],
                         "登录、活动列表和报名计划暂时停用。帮助和设置照常可用。")
        self.assertEqual(named["selected_two"]["title"], "已选 2 场")
        self.assertEqual(named["selected_two"]["text"], "2 场立即报名")

# ==================== 源自 test_plan_transitions.py ====================
"""计划栏新转移的行为测试：要你输验证码、停止没成功、快照对账与窗口恢复。

先断言用户看得到的（运行提示、按钮、说明、记录），再断言内部标记。
沙箱按 index.html 的加载顺序回放真实脚本；学校请求一律用本地桩。

@author Env0i
"""


TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))


TRANSITIONS_PRELUDE = r'''
setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
S.terms.version = "v1"; S.terms.acceptedVersion = "v1"; S.demo = false; S.online = true;
const flush = async () => { for (let i = 0; i < 8; i += 1) await Promise.resolve(); };
const running = (open) => {
  S.busy = true; S.stopping = false; S.editing = null; S.stopNote = null;
  S.plan = { id: "p1", status: "running", tasks: new Map(), source: "" };
  S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲",
    status: "waiting", attempts: 0, sign_start: open });
};
const warn = () => ({ text: $("#run-warn").textContent, html: $("#run-warn").innerHTML,
  hidden: $("#run-warn").hidden, tone: $("#run-warn").dataset.tone || "" });
const look = () => ({ warn: warn(), editing: S.editing || null, stopping: S.stopping,
  note: S.stopNote || null, logs: S.recentLogs.join("|"), stop: $("#btn-stop").textContent,
  plan: $("#btn-plan").textContent, board: $("#board-text").textContent,
  busy: S.busy, editNoteHidden: $("#edit-note").hidden });
const needHint = (mode) => {
  if (mode === "blocked") {
    window.onBackend.check({ ok: false, result: "expired", session_present: true,
      auto_state: "idle" });
    window.onBackend.login_auto({ auto_state: "blocked", auto_block: "ocr_missing" });
  } else {
    window.onBackend.check({ ok: false, result: "expired", session_present: true,
      auto_state: "handoff" });
  }
};
'''

TIMELY = "登录失效了，电脑认不出验证码。只要在 14:03:20 前输完验证码，计划照常继续；" \
         "否则 14:05:00 开放的那批会以“登录失效”结束。"


class RunWarnTransitionTests(unittest.TestCase):
    def test_needs_code_prompts_entering_captcha_when_time_allows(self):
        for mode in ("handoff", "blocked"):
            with self.subTest(mode=mode):
                data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {} };
running("2026-11-06 14:05:00"); needHint(%s); render();
out.push({ pill: $("#pill-text").textContent, warn: warn() });
''' % ('"' + mode + '"'))[0]
                self.assertEqual(data["pill"], "要你输验证码")
                self.assertIn(TIMELY, data["warn"]["text"])
                self.assertIn('data-act="login"', data["warn"]["html"])
                self.assertIn("输入验证码", data["warn"]["html"])

    def test_plain_expiry_keeps_the_original_relogin_sentence(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {} };
running("2026-11-06 14:05:00");
window.onBackend.check({ ok: false, result: "expired", session_present: true,
  auto_state: "idle" }); render();
out.push(warn());
''')[0]
        self.assertIn("重新登录", data["text"])
        self.assertNotIn("电脑认不出验证码", data["text"])
        self.assertIn('data-act="login"', data["html"])

    def test_too_late_keeps_the_original_sentence_for_both_login_cases(self):
        for mode in ("handoff", "idle"):
            with self.subTest(mode=mode):
                data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {} };
running("2026-11-06 14:00:30");
window.onBackend.check({ ok: false, result: "expired", session_present: true,
  auto_state: %s }); render();
out.push(warn());
''' % ('"handoff"' if mode == "handoff" else '"idle"'))[0]
                self.assertIn("来不及重新登录", data["text"])
                self.assertIn("这一批", data["text"])
                self.assertNotIn("data-act=", data["html"])


class StopFailureTransitionTests(unittest.TestCase):
    def test_stop_failure_while_editing_says_pausing_failed(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: { stop_plan: () => Promise.reject(new Error("桥接断了")) } };
running("2026-11-06 16:00:00"); S.editing = { ids: [], doneN: 0 };
doStopPlan(); await flush(); render(); out.push(look());
''')[0]
        self.assertEqual(data["warn"]["text"], "没能暂停，计划照常进行。")
        self.assertEqual(data["warn"]["tone"], "warn")
        self.assertFalse(data["editing"])
        self.assertTrue(data["editNoteHidden"])
        self.assertIn("停止没成功，计划继续运行", data["logs"])
        self.assertEqual(data["note"], {"planId": "p1", "text": "没能暂停，计划照常进行。"})

    def test_plain_stop_failure_says_stopping_failed(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: { stop_plan: () => Promise.reject(new Error("桥接断了")) } };
running("2026-11-06 16:00:00"); doStopPlan(); await flush(); render(); out.push(look());
''')[0]
        self.assertEqual(data["warn"]["text"], "没能停止，计划照常进行。")
        self.assertEqual(data["warn"]["tone"], "warn")
        self.assertEqual(data["note"], {"planId": "p1", "text": "没能停止，计划照常进行。"})

    def test_login_hint_wins_over_a_stop_note(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: { stop_plan: () => Promise.reject(new Error("桥接断了")) } };
running("2026-11-06 16:00:00"); doStopPlan(); await flush();
needHint("handoff"); render(); out.push(look());
''')[0]
        self.assertIn(TIMELY.replace("14:03:20", "15:58:20")
                      .replace("14:05:00", "16:00:00"), data["warn"]["text"])
        self.assertIn("输入验证码", data["warn"]["html"])

    def test_another_stop_clears_the_previous_stop_note(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
let first = true;
window.pywebview = { api: { stop_plan: () => first
  ? (first = false, Promise.reject(new Error("桥接断了"))) : new Promise(() => {}) } };
running("2026-11-06 16:00:00"); doStopPlan(); await flush();
const before = look();
doStopPlan(); render(); out.push({ before: before.note, after: look() });
''')[0]
        self.assertEqual(data["before"]["text"], "没能停止，计划照常进行。")
        self.assertIsNone(data["after"]["note"])
        self.assertTrue(data["after"]["warn"]["hidden"])

    def test_stop_note_from_an_earlier_plan_does_not_show_on_a_new_one(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: { stop_plan: () => Promise.reject(new Error("桥接断了")) } };
running("2026-11-06 16:00:00"); doStopPlan(); await flush();
S.busy = true; S.stopping = false; S.editing = null;
S.plan = { id: "p2", status: "running", tasks: new Map(), source: "" };
S.plan.tasks.set("t2", { task_id: "t2", activity_id: "a2", name: "活动乙",
  status: "waiting", attempts: 0, sign_start: "2026-11-06 16:00:00" });
render(); out.push({ view: look(), planId: S.plan.id });
''')[0]
        self.assertNotIn("没能停止，计划照常进行。", data["view"]["warn"]["text"])
        self.assertTrue(data["view"]["busy"])
        self.assertEqual(data["view"]["note"]["planId"], "p1")
        self.assertNotEqual(data["view"]["note"]["planId"], data["planId"])


class StopResyncTransitionTests(unittest.TestCase):
    def test_no_such_plan_resyncs_from_bootstrap_instead_of_lying(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
const calls = [];
window.pywebview = { api: {
  stop_plan: () => { calls.push("stop_plan"); return Promise.resolve({ ok: false,
    text: "当前没有这个计划" }); },
  bootstrap: () => { calls.push("bootstrap"); return Promise.resolve({ busy: false }); },
} };
running("2026-11-06 16:00:00"); doStopPlan(); await flush();
out.push({ calls: calls, view: look() });
''')[0]
        self.assertEqual(data["calls"], ["stop_plan", "bootstrap"])
        self.assertNotIn("正在停止", data["view"]["stop"])
        self.assertEqual(data["view"]["plan"], "开始报名计划")
        self.assertIn("可能还没公布报名时间", data["view"]["board"])
        self.assertFalse(data["view"]["busy"])
        self.assertFalse(data["view"]["stopping"])
        self.assertIsNone(data["view"]["note"])
        self.assertNotIn("照常进行", data["view"]["warn"]["text"])

    def test_window_return_drops_a_stale_stopping_flag(self):
        data = run_js(r'''
setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
S.busy = true; S.stopping = true;
S.plan = { id: "p1", status: "running", tasks: new Map() };
window.pywebview = { api: { bootstrap: () => Promise.resolve({ busy: false }),
  list_activities: () => Promise.resolve({ ok: true, items: [] }) } };
document.hidden = false;
window.__docListeners.visibilitychange.forEach((fn) => fn());
for (let i = 0; i < 8; i += 1) await Promise.resolve();
out.push({ stopping: S.stopping, stop: $("#btn-stop").textContent });
''')[0]
        self.assertFalse(data["stopping"])
        self.assertNotIn("正在停止", data["stop"])

    def test_terminal_snapshot_syncs_global_busy_without_touching_result(self):
        """同计划同终态的有效快照：全局忙态随快照禁用/恢复登录按钮，结果页与结论不动。"""
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.onBackend.plan({ plan_id: "p1", plan_generation: 1, status: "running", tasks: [] });
window.onBackend.plan_done({ plan_id: "p1", plan_generation: 1,
  status: "completed", summary: { total: 0 } });
const reply = (busy) => ({ busy: busy, plan: { plan_id: "p1", plan_generation: 1,
  status: "completed", summary: { total: 0 }, tasks: [] } });
let next = reply(false);
window.pywebview = { api: {
  bootstrap: () => Promise.resolve(next),
  check: () => Promise.resolve({ ok: true, result: "valid" }),
  list_activities: () => Promise.resolve({ ok: true, items: [] }),
} };
document.hidden = false;
const back = async (busy) => {
  next = reply(busy);
  window.__docListeners.visibilitychange.forEach((fn) => fn());
  for (let i = 0; i < 8; i += 1) await Promise.resolve();
  return { busy: S.busy, loginDisabled: $("#btn-login").disabled,
           open: S.resultOpen, status: S.plan.status,
           title: $("#selected").textContent };
};
const on = await back(true);
const off = await back(false);
out.push({ on: on, off: off });
''')[0]
        self.assertTrue(data["on"]["busy"], "同计划同终态的有效快照要能同步全局忙态")
        self.assertTrue(data["on"]["loginDisabled"], "全局忙态时登录按钮禁用")
        self.assertTrue(data["on"]["open"], "结果页状态保持打开")
        self.assertEqual(data["on"]["status"], "completed", "已定结论不被快照改写")
        self.assertFalse(data["off"]["busy"], "忙态撤掉后恢复空闲")
        self.assertFalse(data["off"]["loginDisabled"], "登录按钮随全局忙态恢复")
        self.assertTrue(data["off"]["open"], "结果页不会被忙态同步关掉")


class FrameAndStopLogTests(unittest.TestCase):
    """收尾小修：外框随登录、停止记录按快照写。先断言用户看得到的，再断言内部值。"""

    def test_login_pending_draws_idle_frame_but_keeps_login_heading(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: { login: () => new Promise(() => {}) } };
doLogin(); render();
out.push({ frame: $("#board").dataset.planState, tag: $("#board-tag-text").textContent,
  title: $("#selected").textContent, pending: S.login.loginPending, busy: S.busy });
''')[0]
        self.assertEqual(data["frame"], "idle", "浏览器登录窗口开着时外框按没在跑画")
        self.assertEqual(data["tag"], "登录中")
        self.assertEqual(data["title"], "正在打开登录窗口")
        self.assertTrue(data["pending"])
        self.assertTrue(data["busy"])

    def test_waiting_plan_keeps_running_frame(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {} };
running("2026-11-06 16:00:00"); render();
out.push({ frame: $("#board").dataset.planState, pending: S.login.loginPending });
''')[0]
        self.assertEqual(data["frame"], "running", "计划等开放时外框仍是运行色")
        self.assertFalse(data["pending"])

    def test_snapshot_not_busy_writes_plan_already_ended(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {
  stop_plan: () => Promise.resolve({ ok: false, text: "当前没有这个计划" }),
  bootstrap: () => Promise.resolve({ busy: false }) } };
running("2026-11-06 16:00:00"); S.editing = { ids: [], doneN: 0 };
doStopPlan(); await flush(); render(); out.push({ logs: S.recentLogs.join("|"), busy: S.busy });
''')[0]
        self.assertIn("计划已经结束，修改作废", data["logs"])
        self.assertNotIn("计划继续运行", data["logs"])
        self.assertFalse(data["busy"])

    def test_snapshot_busy_writes_stop_failed_as_before(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {
  stop_plan: () => Promise.resolve({ ok: false, text: "当前没有这个计划" }),
  bootstrap: () => Promise.resolve({ busy: true }) } };
running("2026-11-06 16:00:00"); S.editing = { ids: [], doneN: 0 };
doStopPlan(); await flush(); render(); out.push({ logs: S.recentLogs.join("|"), busy: S.busy });
''')[0]
        self.assertIn("停止没成功，计划继续运行", data["logs"])
        self.assertNotIn("计划已经结束，修改作废", data["logs"])
        self.assertTrue(data["busy"])

    def test_bootstrap_failure_writes_stop_failed_conservatively(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {
  stop_plan: () => Promise.resolve({ ok: false, text: "当前没有这个计划" }),
  bootstrap: () => Promise.reject(new Error("快照拿不到")) } };
running("2026-11-06 16:00:00"); S.editing = { ids: [], doneN: 0 };
doStopPlan(); await flush(); render(); out.push({ logs: S.recentLogs.join("|"), busy: S.busy });
''')[0]
        self.assertIn("停止没成功，计划继续运行", data["logs"])
        self.assertNotIn("计划已经结束，修改作废", data["logs"])
        self.assertTrue(data["busy"])

    def test_plain_refusal_writes_neither_editing_sentence(self):
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {
  stop_plan: () => Promise.resolve({ ok: false, text: "当前没有这个计划" }),
  bootstrap: () => Promise.resolve({ busy: false }) } };
running("2026-11-06 16:00:00");
doStopPlan(); await flush(); render(); out.push({ logs: S.recentLogs.join("|"), busy: S.busy });
''')[0]
        self.assertNotIn("停止没成功，计划继续运行", data["logs"])
        self.assertNotIn("计划已经结束，修改作废", data["logs"])
        self.assertIn("当前没有这个计划", data["logs"])
        self.assertFalse(data["busy"])

    def test_stale_plan_snapshot_does_not_end_the_running_plan(self):
        """B 运行时返回旧 A 的终态：不得把 B 记成已结束。"""
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {
  stop_plan: () => Promise.resolve({ ok: false, text: "当前没有这个计划" }),
  bootstrap: () => Promise.resolve({ busy: false, plan: {
    plan_id: "pa", plan_generation: 1, status: "completed", summary: { total: 1 },
    tasks: [{ task_id: "ta", activity_id: "a1", name: "A场一", status: "success" }] } }) } };
window.onBackend.plan({ plan_id: "pb", plan_generation: 2, status: "running",
  tasks: [{ task_id: "tb", activity_id: "b1", name: "B场一", status: "waiting", attempts: 0 }] });
S.editing = { ids: [], doneN: 0 };
doStopPlan(); await flush(); render();
out.push({ logs: S.recentLogs.join("|"), busy: S.busy, id: S.plan.id, status: S.plan.status });
''')[0]
        self.assertIn("停止没成功，计划继续运行", data["logs"])
        self.assertNotIn("计划已经结束，修改作废", data["logs"])
        self.assertEqual(data["id"], "pb", "旧 A 的快照不得换掉 B")
        self.assertEqual(data["status"], "running")
        self.assertTrue(data["busy"])

    def test_valid_terminal_snapshot_ends_the_plan_even_with_global_busy(self):
        """B 的有效终态与另一操作的 busy true 同时返回：仍记 B 已结束。"""
        data = run_js(TRANSITIONS_PRELUDE + r'''
window.pywebview = { api: {
  stop_plan: () => Promise.resolve({ ok: false, text: "当前没有这个计划" }),
  bootstrap: () => Promise.resolve({ busy: true, plan: {
    plan_id: "pb", plan_generation: 2, status: "failed", summary: { total: 1 },
    tasks: [{ task_id: "tb", activity_id: "b1", name: "B场一", status: "failed",
              stop_reason: "unconfirmed", attempts: 3 }] } }) } };
window.onBackend.plan({ plan_id: "pb", plan_generation: 2, status: "running", tasks: [] });
S.editing = { ids: [], doneN: 0 };
doStopPlan(); await flush(); render();
out.push({ logs: S.recentLogs.join("|"), busy: S.busy, id: S.plan.id, status: S.plan.status });
''')[0]
        self.assertIn("计划已经结束，修改作废", data["logs"])
        self.assertNotIn("停止没成功，计划继续运行", data["logs"])
        self.assertEqual(data["id"], "pb")
        self.assertEqual(data["status"], "failed")
        self.assertTrue(data["busy"], "另一操作的全局忙态保持")

# ==================== 源自 test_ui_plan_board.py ====================
"""计划栏认状态、认按钮和任务卡的行为测试。

@author Env0i
"""


TESTS = Path(__file__).resolve().parents[1]
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))



BOARD_PRELUDE = r'''
setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
S.terms.version = "v1"; S.terms.acceptedVersion = "v1";
S.terms.acceptedVersion = "v1"; S.demo = true; S.online = true;
S.band = "narrow";
const mk = (id, name, extra) => Object.assign({ id: id, name: name,
  place: "学生公寓", signed: false, checkin_required: false, checkout_required: false,
  sign_start: "2026-11-07 09:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" }, extra || {});
const load = (items) => window.onBackend.activities({ ok: true, items: items });
'''


class PlanBoardBehaviorTests(unittest.TestCase):
    # 没选活动但有当前开放场次时，计划栏给出选场入口，选中后才显示可开始的计划。
    def test_empty_board_offers_pick_and_selected_board_offers_start(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "开放活动", { sign_start: "2026-11-06 13:00:00" })]);
render();
const empty = { pickHidden: $("#btn-board-pick").hidden,
  why: $("#plan-why").textContent, startDisabled: $("#btn-plan").disabled };
S.selected.add("a1"); render();
out.push({ empty, selected: { title: $("#selected").textContent,
  startDisabled: $("#btn-plan").disabled } });
''')[0]
        self.assertFalse(data["empty"]["pickHidden"])
        self.assertIn("先在时刻表勾选活动", data["empty"]["why"])
        self.assertTrue(data["empty"]["startDisabled"])
        self.assertEqual(data["selected"]["title"], "已选 1 场")
        self.assertFalse(data["selected"]["startDisabled"])

    # 运行中等待开放时，标题和任务卡都表达等待，用户仍能取消未提交的场次。
    def test_waiting_plan_shows_waiting_target_and_cancel_action(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "未来活动")]);
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "未来活动",
  status: "waiting", sign_start: "2026-11-07 09:00:00", attempts: 0 });
render();
out.push({ tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  cancel: $("#plan-tasks").textContent, runActions: $("#run-actions").hidden });
''')[0]
        self.assertEqual(data["tag"], "等开放")
        self.assertEqual(data["title"], "未来活动")
        self.assertIn("取消这一场", data["cancel"])
        self.assertFalse(data["runActions"])

    # 距离开放五秒内，运行标题从等待开放改成即将开放，避免用户错过临界窗口。
    def test_waiting_plan_turns_to_soon_inside_five_seconds(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "临近活动", { sign_start: "2026-11-06 14:00:04" })]);
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "临近活动",
  status: "waiting", sign_start: "2026-11-06 14:00:04", attempts: 0 });
render(); out.push({ tag: $("#board-tag-text").textContent,
  title: $("#selected").textContent });
''')[0]
        self.assertEqual(data["tag"], "即将开放")
        self.assertEqual(data["title"], "临近活动")

    # 计划在等待开放且登录失效时，来得及时显示重新登录，进入一百秒窗口后修改被禁用。
    def test_login_failure_warning_and_modify_gate_follow_open_window(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "未来活动", { sign_start: "2026-11-06 14:20:00" })]);
S.demo = false; S.login.present = true; S.login.ok = false; S.login.result = "expired";
S.login.view = { state: "bad" }; S.busy = true;
S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "未来活动",
  status: "waiting", sign_start: "2026-11-06 14:20:00", attempts: 0 });
render();
const timely = { warning: $("#run-warn").textContent, modify: $("#btn-modify").disabled };
setBusinessNow(Date.UTC(2026, 10, 6, 6, 19, 0)); render();
out.push({ timely, late: { warning: $("#run-warn").textContent,
  modify: $("#btn-modify").disabled, why: $("#modify-why").textContent } });
''')[0]
        self.assertIn("重新登录", data["timely"]["warning"])
        self.assertFalse(data["timely"]["modify"])
        self.assertIn("来不及重新登录", data["late"]["warning"])
        self.assertTrue(data["late"]["modify"])
        self.assertIn("100 秒内开放", data["late"]["why"])

    # 修改草稿时，详情说明写出已结束场次和最近开放倒计时，运行重新开始后说明消失。
    def test_edit_note_is_visible_only_for_the_editing_draft(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "未来活动", { sign_start: "2026-11-06 14:04:00" })]);
S.selected.add("a1"); S.editing = { ids: ["a1"], doneN: 2 }; render();
const editing = { hidden: $("#edit-note").hidden, text: $("#edit-note").textContent };
S.editing = null; render();
out.push({ editing, after: { hidden: $("#edit-note").hidden,
  text: $("#edit-note").textContent } });
''')[0]
        self.assertFalse(data["editing"]["hidden"])
        self.assertIn("已结束的 2 场不受影响", data["editing"]["text"])
        self.assertIn("离最近一场开放只剩", data["editing"]["text"])
        self.assertTrue(data["after"]["hidden"])
        self.assertEqual(data["after"]["text"], "")

    # 结果页只给可重报的失败场次重新选择，完成按钮回到普通草稿。
    def test_result_actions_reselect_only_eligible_tasks(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "可重报", { sign_start: "2026-11-07 09:00:00" }),
  mk("a2", "已满", { sign_start: "2026-11-07 09:00:00" }),
  mk("a3", "待核对", { sign_start: "2026-11-07 09:00:00" })]);
S.plan = { id: "p1", status: "partial", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "可重报", status: "failed" });
S.plan.tasks.set("t2", { task_id: "t2", activity_id: "a2", name: "已满", status: "failed", stop_reason: "full" });
S.plan.tasks.set("t3", { task_id: "t3", activity_id: "a3", name: "待核对", status: "failed", stop_reason: "unconfirmed" });
S.busy = false; openResultPage(); render();
const result = { actionsHidden: $("#result-actions").hidden, reselectHidden: $("#btn-reselect").hidden,
  stats: $("#plan-stats").textContent };
reselectFailed();
out.push({ result, after: { selected: Array.from(S.selected), editing: S.editing || null,
  resultOpen: S.resultOpen } });
''')[0]
        self.assertFalse(data["result"]["actionsHidden"])
        self.assertFalse(data["result"]["reselectHidden"])
        self.assertIn("报名未成功", data["result"]["stats"])
        self.assertEqual(data["after"]["selected"], ["a1"])
        self.assertIsNone(data["after"]["editing"])
        self.assertFalse(data["after"]["resultOpen"])

    # 计划运行时待核对场次不提供重发，只给刷新核对；草稿态才显示该按钮。
    def test_unconfirmed_task_switches_from_cancel_to_verify(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "活动甲")]);
S.plan = { id: "p1", status: "partial", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲",
  status: "failed", stop_reason: "unconfirmed", attempts: 1 });
S.busy = false; openResultPage(); render();
out.push({ html: $("#plan-tasks").textContent, verify: $("#plan-tasks").textContent.includes("刷新核对") });
''')[0]
        self.assertTrue(data["verify"])
        self.assertIn("刷新核对", data["html"])
        self.assertNotIn("取消这一场", data["html"])

    # 任务卡把自动登录等待、准备提交和已提交次数分别写成用户可读说明。
    def test_task_cards_explain_login_wait_and_submission_phase(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "活动甲", { sign_start: "2026-11-06 13:00:00" })]);
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲",
  status: "waiting", sign_start: "2026-11-06 13:00:00", login_wait: "waiting", attempts: 0 });
render(); const login = $("#plan-tasks").textContent;
S.plan.tasks.get("t1").login_wait = ""; S.plan.tasks.get("t1").status = "submitting";
S.plan.tasks.get("t1").attempts = 2; S.plan.tasks.get("t1").max_attempts = 3; render();
out.push({ login, submitting: $("#plan-tasks").textContent });
''')[0]
        self.assertIn("电脑正在自动登录", data["login"])
        self.assertIn("提交中", data["submitting"])
        self.assertIn("已提交 2 次", data["submitting"])

    # 预报名任务已有页面或监测 checkpoint 时，任务卡写已准备好而不是继续等待。
    def test_prepared_task_uses_checkpoint_in_visible_detail(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "已准备活动", { sign_start: "2026-11-06 14:30:00" })]);
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "已准备活动",
  status: "waiting", sign_start: "2026-11-06 14:30:00", page_opened_at: bnowS() });
render(); out.push({ detail: $("#plan-tasks").textContent });
''')[0]
        self.assertIn("已准备好", data["detail"])
    # 没登录过的新用户打开时，大屏先说「登录后开始」，不摆空列表的结论。
    def test_first_use_board_invites_login(self):
        data = run_js(BOARD_PRELUDE + r'''
S.demo = false; S.login.present = false; S.login.result = "none";
S.login.view = { state: "none" };
S.items = []; S.byId = new Map(); S.selected = new Set(); S.listState = "ready";
render();
out.push({ tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  text: $("#board-text").textContent });
''')[0]
        self.assertEqual(data["tag"], "首次使用")
        self.assertEqual(data["title"], "登录后开始")
        self.assertEqual(data["text"], "登录后自动加载。")

    # 登录窗口还开着时大屏说「登录中」；组件缺失、列表失败、正在加载各有自己的短状态。
    def test_board_names_login_component_error_and_loading_states(self):
        data = run_js(BOARD_PRELUDE + r'''
const look = () => ({ tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  text: $("#board-text").textContent });
S.login.loginPending = true; render(); const loginPending = look();
S.login.loginPending = false; S.runtime.error = "missing"; S.listState = "idle"; render();
const component = look();
S.runtime.error = null; S.listState = "error"; render(); const listError = look();
S.listState = "loading"; render(); const loading = look();
out.push({ loginPending, component, listError, loading });
''')[0]
        self.assertEqual(data["loginPending"]["tag"], "登录中")
        self.assertEqual(data["loginPending"]["title"], "正在打开登录窗口")
        self.assertEqual(data["loginPending"]["text"],
                         "在浏览器里登完再回来；中途关掉窗口会保留原来的登录状态。")
        self.assertEqual(data["component"]["tag"], "不可用")
        self.assertEqual(data["component"]["title"], "暂时不能报名")
        self.assertIn("顶部提示", data["component"]["text"])
        self.assertEqual(data["listError"]["tag"], "需重试")
        self.assertEqual(data["listError"]["title"], "活动暂时没加载")
        self.assertIn("左边列表", data["listError"]["text"])
        self.assertEqual(data["loading"]["tag"], "加载中")
        self.assertEqual(data["loading"]["title"], "活动列表正在加载")
        self.assertIn("先等这一次加载结束", data["loading"]["text"])

    # 没有可报目标时，大屏按「学校没活动 / 没有可报场次 / 列表还没到 / 时间待校准」分开说。
    def test_empty_board_separates_school_empty_from_no_target(self):
        data = run_js(BOARD_PRELUDE + r'''
const look = () => ({ tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  text: $("#board-text").textContent });
const item = (extra) => Object.assign({ id: "a1", name: "已报场", place: "学生公寓",
  signed: true, checkin_required: false, checkout_required: false,
  sign_start: "2026-11-07 09:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" }, extra || {});
S.demo = false; S.listState = "ready"; S.items = []; S.byId = new Map();
S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" }; render(); const schoolEmpty = look();
S.items = [item()]; S.byId = new Map([["a1", S.items[0]]]); render(); const noTarget = look();
S.listState = "idle"; render(); const notReady = look();
S.listState = "ready"; const realNow = businessNowMs;
businessNowMs = () => null; render(); const noClock = look();
businessNowMs = realNow;
out.push({ schoolEmpty, noTarget, notReady, noClock });
''')[0]
        self.assertEqual(data["schoolEmpty"]["title"], "学校当前没有活动")
        self.assertIn("稍后刷新", data["schoolEmpty"]["text"])
        self.assertEqual(data["noTarget"]["title"], "没有可报名的场次")
        self.assertIn("已报名、已截止或还没公布报名时间", data["noTarget"]["text"])
        self.assertEqual(data["notReady"]["title"], "近期没有要开放的活动")
        self.assertEqual(data["noClock"]["tag"], "时间待校准")
        self.assertEqual(data["noClock"]["text"],
                         "校准北京时间后才能判断哪些场次可以报名。查看时间详情")

    # 条款没同意时大屏先停用报名，未确认与从未同意各说各的。
    def test_terms_hold_board_stops_at_terms_before_selection(self):
        data = run_js(BOARD_PRELUDE + r'''
S.demo = false; S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" };
S.items = []; S.byId = new Map(); S.selected = new Set(); S.listState = "ready";
S.terms.acceptedVersion = ""; render();
const locked = { tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  text: $("#board-text").textContent };
S.terms.unknown = true; render();
const unknown = { tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  text: $("#board-text").textContent };
out.push({ locked, unknown });
''')[0]
        self.assertEqual(data["locked"]["tag"], "已暂停")
        self.assertEqual(data["locked"]["title"], "同意条款后才能报名")
        self.assertIn("帮助和设置照常可用", data["locked"]["text"])
        self.assertEqual(data["unknown"]["tag"], "已暂停")
        self.assertEqual(data["unknown"]["title"], "重新确认条款后才能报名")
        self.assertIn("暂时停用", data["unknown"]["text"])

    # 空选时大屏先指当前开放场（「开放中」），没有才指下一场（「下一场」）。
    def test_empty_selection_board_points_at_open_then_next_activity(self):
        data = run_js(BOARD_PRELUDE + r'''
const item = (id, name, extra) => Object.assign({ id: id, name: name, place: "学生公寓",
  signed: false, checkin_required: false, checkout_required: false,
  sign_start: "2026-11-06 13:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" }, extra || {});
S.items = [item("a1", "马上能报")]; S.byId = new Map([["a1", S.items[0]]]); render();
const openNow = { tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  meta: $("#selected-meta").innerHTML };
S.items = [item("a2", "明天开放", { sign_start: "2026-11-07 09:00:00" })];
S.byId = new Map([["a2", S.items[0]]]); render();
const next = { tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  meta: $("#selected-meta").innerHTML };
out.push({ openNow, next });
''')[0]
        self.assertEqual(data["openNow"]["tag"], "开放中")
        self.assertEqual(data["openNow"]["title"], "马上能报")
        self.assertIn("学生公寓", data["openNow"]["meta"])
        self.assertEqual(data["next"]["tag"], "下一场")
        self.assertEqual(data["next"]["title"], "明天开放")
        self.assertIn("学生公寓", data["next"]["meta"])
    # 开始按钮禁用时，「还差一步」逐条说清缺什么，并给一个就地能点的动作。
    def test_start_blocker_names_each_missing_step_with_its_action(self):
        data = run_js(BOARD_PRELUDE + r'''
const item = (id, name) => ({ id: id, name: name, place: "学生公寓", signed: false,
  checkin_required: false, checkout_required: false,
  sign_start: "2026-11-07 09:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" });
const look = () => ({ why: $("#plan-why").textContent, disabled: $("#btn-plan").disabled });
S.demo = false; S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" }; S.items = []; S.byId = new Map(); S.selected = new Set();
S.listState = "ready"; render(); const blank = look();
S.runtime.error = "missing"; render(); const component = look();
S.runtime.error = null; S.cancel.busyId = "a1"; render(); const cancelBusy = look();
S.cancel.busyId = null; S.terms.acceptedVersion = ""; render(); const terms = look();
S.terms.acceptedVersion = "v1"; S.login.present = false; S.login.view = { state: "none" };
S.login.result = "none"; render(); const notLogged = look();
S.login.present = true; S.login.ok = false; S.login.result = "expired";
S.login.view = { state: "bad" }; render(); const expired = look();
S.login.result = "unknown"; S.login.view = { state: "unknown" }; render(); const unknown = look();
S.login.result = "valid"; S.login.view = { state: "checking" }; S.login.checking = true;
render(); const checking = look();
S.login.checking = false; S.login.view = { state: "ok" }; S.login.ok = true;
S.login.result = "valid"; S.items = [item("a1", "活动甲")];
S.byId = new Map([["a1", S.items[0]]]); render(); const noSelection = look();
S.selected = new Set(["a1"]); S.items = [item("a1", "活动甲"), item("a2", "活动乙")];
S.byId = new Map([["a1", S.items[0]], ["a2", S.items[1]]]);
S.selected = new Set(["a1", "a2"]); render(); const conflict = look();
out.push({ blank, component, cancelBusy, terms, notLogged, expired, unknown, checking,
  noSelection, conflict });
''')[0]
        self.assertTrue(data["blank"]["disabled"])
        self.assertIn("学校还没有可选的活动", data["blank"]["why"])
        self.assertIn("刷新", data["blank"]["why"])
        self.assertIn("程序组件缺失", data["component"]["why"])
        self.assertIn("正在取消报名", data["cancelBusy"]["why"])
        self.assertIn("先同意使用条款", data["terms"]["why"])
        self.assertIn("查看条款", data["terms"]["why"])
        self.assertIn("还没有登录", data["notLogged"]["why"])
        self.assertIn("去登录", data["notLogged"]["why"])
        self.assertIn("登录已失效", data["expired"]["why"])
        self.assertIn("重新登录", data["expired"]["why"])
        self.assertIn("登录状态还没确认", data["unknown"]["why"])
        self.assertIn("刷新", data["unknown"]["why"])
        self.assertIn("登录状态还没确认", data["checking"]["why"])
        self.assertNotIn("刷新", data["checking"]["why"])
        self.assertIn("先在时刻表勾选活动", data["noSelection"]["why"])
        self.assertIn("已选场次有问题", data["conflict"]["why"])

    # 开始按钮的字样跟运行阶段走：提交中、运行中、修改中、有时间待校准各说一句。
    def test_start_and_stop_buttons_follow_the_run_phase(self):
        data = run_js(BOARD_PRELUDE + r'''
const item = { id: "a1", name: "活动甲", place: "学生公寓", signed: false,
  checkin_required: false, checkout_required: false,
  sign_start: "2026-11-06 14:30:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" };
S.demo = false; S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" }; S.items = [normalize(item)];
S.byId = new Map([["a1", S.items[0]]]); S.selected = new Set(["a1"]);
S.listState = "ready"; render();
const idle = { start: $("#btn-plan").textContent, disabled: $("#btn-plan").disabled,
  stop: $("#btn-stop").textContent, stopDisabled: $("#btn-stop").disabled };
S.starting = true; render(); const starting = { start: $("#btn-plan").textContent,
  disabled: $("#btn-plan").disabled };
S.starting = false; S.editing = { ids: ["a1"], doneN: 0 }; render();
const editing = { start: $("#btn-plan").textContent, tag: $("#board-tag-text").textContent };
S.editing = null; const realNow = businessNowMs; businessNowMs = () => null; render();
const noClock = { start: $("#btn-plan").textContent, disabled: $("#btn-plan").disabled };
businessNowMs = realNow; S.busy = true;
S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲",
  status: "waiting", sign_start: "2026-11-06 14:30:00" });
render(); const running = { start: $("#btn-plan").textContent,
  stopDisabled: $("#btn-stop").disabled, actions: $("#run-actions").hidden };
S.stopping = true; render(); const stopping = { stop: $("#btn-stop").textContent };
out.push({ idle, starting, editing, noClock, running, stopping });
''')[0]
        self.assertEqual(data["idle"]["start"], "开始报名计划")
        self.assertFalse(data["idle"]["disabled"])
        self.assertEqual(data["idle"]["stop"], "停止计划")
        self.assertTrue(data["idle"]["stopDisabled"])
        self.assertEqual(data["starting"]["start"], "正在提交…")
        self.assertTrue(data["starting"]["disabled"])
        self.assertEqual(data["editing"]["start"], "重新开始计划")
        self.assertEqual(data["editing"]["tag"], "修改中")
        self.assertEqual(data["noClock"]["start"], "北京时间未校准")
        self.assertTrue(data["noClock"]["disabled"])
        self.assertEqual(data["running"]["start"], "计划运行中")
        self.assertFalse(data["running"]["stopDisabled"])
        self.assertFalse(data["running"]["actions"])
        self.assertEqual(data["stopping"]["stop"], "正在停止…")

    # 空选且列表已加载时给「选这一场」；有选中才给「清空」，运行中两者都收。
    def test_pick_and_clear_controls_follow_selection_and_run_state(self):
        data = run_js(BOARD_PRELUDE + r'''
const item = { id: "a1", name: "活动甲", place: "学生公寓", signed: false,
  checkin_required: false, checkout_required: false,
  sign_start: "2026-11-06 13:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" };
S.items = [normalize(item)]; S.byId = new Map([["a1", S.items[0]]]);
S.selected = new Set(); S.listState = "ready"; render();
const empty = { pick: $("#btn-board-pick").hidden, clear: $("#btn-clear-plan").hidden,
  actions: $("#route-actions").hidden };
S.selected = new Set(["a1"]); render();
const picked = { pick: $("#btn-board-pick").hidden, clear: $("#btn-clear-plan").hidden };
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲",
  status: "waiting", sign_start: "2026-11-06 13:00:00" });
render(); const running = { pick: $("#btn-board-pick").hidden,
  clear: $("#btn-clear-plan").hidden, actions: $("#route-actions").hidden };
out.push({ empty, picked, running });
''')[0]
        self.assertFalse(data["empty"]["pick"])
        self.assertTrue(data["empty"]["clear"])
        self.assertFalse(data["empty"]["actions"])
        self.assertTrue(data["picked"]["pick"])
        self.assertFalse(data["picked"]["clear"])
        self.assertTrue(data["running"]["pick"])
        self.assertTrue(data["running"]["clear"])
        self.assertTrue(data["running"]["actions"])
    # 每场结束时任务卡写人话：名额已满、未提交、待核对、已取消、报名成功各一句。
    def test_task_card_writes_each_outcome_in_plain_words(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "活动甲")]);
S.plan = { id: "p1", status: "partial", tasks: new Map() };
S.busy = true;
const card = (extra) => {
  S.plan.tasks.clear();
  S.plan.tasks.set("t1", Object.assign({ task_id: "t1", activity_id: "a1", name: "活动甲",
    status: "failed", attempts: 2 }, extra));
  render();
  return $("#plan-tasks").textContent;
};
const full = card({ stop_reason: "full" });
const loginInvalid = card({ stop_reason: "login_invalid" });
const maxed = card({ stop_reason: "max_attempts" });
const authUnavailable = card({ stop_reason: "auth_unavailable" });
const unconfirmed = card({ stop_reason: "unconfirmed" });
const unknownReply = card({ stop_reason: "unknown_reply" });
const canceled = card({ status: "canceled" });
const success = card({ status: "success", last_reason: "报名成功。" });
S.plan.status = "stopped";
const stoppedCanceled = card({ status: "canceled" });
out.push({ full, loginInvalid, maxed, authUnavailable, unconfirmed, unknownReply,
  canceled, success, stoppedCanceled });
''')[0]
        self.assertIn("名额已满", data["full"])
        self.assertIn("不是工具出错", data["full"])
        self.assertIn("已提交 2 次", data["full"])
        self.assertIn("报名未成功", data["loginInvalid"])
        self.assertIn("登录失效，先重新登录", data["loginInvalid"])
        self.assertIn("达到最大提交次数", data["maxed"])
        self.assertIn("未提交", data["authUnavailable"])
        self.assertIn("登录状态无法确认", data["authUnavailable"])
        self.assertIn("待核对", data["unconfirmed"])
        self.assertIn("没拿到确定回应", data["unconfirmed"])
        self.assertIn("不会再自动重发", data["unconfirmed"])
        self.assertIn("学校回了无法识别的结果", data["unknownReply"])
        self.assertIn("已取消", data["canceled"])
        self.assertIn("你取消了这一场", data["canceled"])
        self.assertIn("报名成功", data["success"])
        self.assertIn("学校回“报名成功”", data["success"])
        self.assertIn("计划已停止，这一场没有提交", data["stoppedCanceled"])

    # 结果页与整屏外框按结论分开：只有待核对说「需确认」，全失败说「没有成功」。
    def test_result_page_distinguishes_pending_from_total_failure(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "活动甲")]);
const page = (tasks, status) => {
  S.plan = { id: "p1", status: status, tasks: new Map() };
  tasks.forEach((task) => S.plan.tasks.set(task.task_id, task));
  S.busy = false; openResultPage(); render();
  return { tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
    text: $("#board-text").textContent, frame: $("#board").dataset.planState,
    stats: $("#plan-stats").textContent };
};
const pending = page([{ task_id: "t1", activity_id: "a1", name: "活动甲",
  status: "failed", stop_reason: "unconfirmed" }], "completed");
const failed = page([{ task_id: "t1", activity_id: "a1", name: "活动甲",
  status: "failed", stop_reason: "max_attempts" }], "failed");
const partial = page([{ task_id: "t1", activity_id: "a1", name: "活动甲", status: "success" },
  { task_id: "t2", activity_id: "a1", name: "活动甲", status: "failed" }], "partial");
out.push({ pending, failed, partial });
''')[0]
        self.assertEqual(data["pending"]["tag"], "需确认")
        self.assertIn("需确认", data["pending"]["title"])
        self.assertIn("到学校活动页核对", data["pending"]["text"])
        self.assertEqual(data["pending"]["frame"], "attention")
        self.assertIn("待核对", data["pending"]["stats"])
        self.assertEqual(data["failed"]["tag"], "未成功")
        self.assertEqual(data["failed"]["title"], "报名计划没有成功")
        self.assertEqual(data["failed"]["frame"], "failed")
        self.assertIn("报名未成功", data["failed"]["stats"])
        self.assertEqual(data["partial"]["tag"], "部分完成")
        self.assertEqual(data["partial"]["frame"], "partial")
        self.assertIn("已报名", data["partial"]["stats"])
        self.assertIn("报名未成功", data["partial"]["stats"])
    # 忙态、条款、缓存列表三件事同时成立时，大屏只报最该报的那一条。
    def test_board_keeps_busy_terms_and_cached_list_apart(self):
        data = run_js(BOARD_PRELUDE + r'''
const put = (items) => { S.items = items.map((x) => normalize(x));
  S.byId = new Map(S.items.map((i) => [String(i.id), i])); };
const look = () => ({ tag: $("#board-tag-text").textContent, title: $("#selected").textContent,
  text: $("#board-text").textContent });
S.demo = false; S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" }; S.items = []; S.byId = new Map(); S.selected = new Set();
S.listState = "ready"; S.runtime.error = null;
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.login.present = false; S.login.view = { state: "none" }; render(); const busyFirstUse = look();
S.busy = false; S.plan = { id: null, status: "idle", tasks: new Map() };
S.terms.acceptedVersion = ""; S.runtime.error = "missing"; S.listState = "idle";
render(); const termsVsComponent = look();
S.runtime.error = null; S.listState = "ready"; S.login.present = true;
S.login.view = { state: "ok" }; put([mk("a1", "活动甲")]);
S.selected = new Set(["a1"]); render(); const termsWithSelection = look();
S.terms.acceptedVersion = "v1"; S.runtime.error = "missing"; put([]); S.selected = new Set();
render(); const componentReadyList = look();
S.runtime.error = null; put([mk("a1", "活动甲")]); S.listState = "error"; render();
const errorWithCache = look();
S.listState = "loading"; render(); const loadingWithSelection = look();
S.listState = "ready"; S.selected = new Set(["a1"]); render();
S.listState = "loading"; render(); const loadingAndSelected = look();
S.listState = "ready"; S.selected = new Set();
out.push({ busyFirstUse, termsVsComponent, termsWithSelection, componentReadyList,
  errorWithCache, loadingWithSelection, loadingAndSelected });
''')[0]
        self.assertEqual(data["busyFirstUse"]["tag"], "准备中")
        self.assertEqual(data["busyFirstUse"]["title"], "正在准备报名")
        self.assertEqual(data["termsVsComponent"]["tag"], "不可用")
        self.assertEqual(data["termsVsComponent"]["title"], "暂时不能报名")
        self.assertEqual(data["termsWithSelection"]["tag"], "已暂停")
        self.assertEqual(data["termsWithSelection"]["title"], "已选 1 场")
        self.assertIn("预报名等开放", data["termsWithSelection"]["text"])
        self.assertEqual(data["componentReadyList"]["title"], "学校当前没有活动")
        self.assertEqual(data["errorWithCache"]["tag"], "下一场")
        self.assertEqual(data["errorWithCache"]["title"], "活动甲")
        self.assertEqual(data["loadingWithSelection"]["tag"], "加载中")
        self.assertEqual(data["loadingAndSelected"]["tag"], "报名计划")
        self.assertEqual(data["loadingAndSelected"]["title"], "已选 1 场")

    # 运行中按阶段换标签颜色与副行：提交中是红的，汇总与准备各说一句。
    def test_running_board_uses_tone_and_caption_for_each_phase(self):
        data = run_js(BOARD_PRELUDE + r'''
const look = () => ({ tag: $("#board-tag-text").textContent, tone: $("#board-tag").dataset.tone,
  title: $("#selected").textContent, text: $("#board-text").textContent });
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "提交场",
  status: "submitting", attempts: 1, sign_start: "2026-11-06 13:00:00", run_started_at: 1 });
render(); const submitting = look();
S.plan.tasks.clear();
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "结束场",
  status: "success", sign_start: "2026-11-06 13:00:00" }); render(); const settling = look();
S.plan.tasks.clear(); render(); const preparing = look();
out.push({ submitting, settling, preparing });
''')[0]
        self.assertEqual(data["submitting"]["tag"], "正在提交")
        self.assertEqual(data["submitting"]["tone"], "red")
        self.assertEqual(data["submitting"]["title"], "提交场")
        self.assertIn("已提交 1 次", data["submitting"]["text"])
        self.assertEqual(data["settling"]["tag"], "汇总中")
        self.assertEqual(data["settling"]["title"], "正在汇总结果")
        self.assertEqual(data["settling"]["text"], "每一场都结束了，正在汇总这一轮的结果。")
        self.assertEqual(data["preparing"]["tag"], "准备中")
        self.assertEqual(data["preparing"]["title"], "正在准备报名")
        self.assertEqual(data["preparing"]["text"], "计划已经接管，正在核对每一场的开放时间。")
    # 计划跑起来以后，大屏不再退回条款、组件、列表这些草稿态的说法。
    def test_running_board_never_falls_back_to_draft_states(self):
        data = run_js(BOARD_PRELUDE + r'''
const put = (items) => { S.items = items.map((x) => normalize(x));
  S.byId = new Map(S.items.map((i) => [String(i.id), i])); };
const look = () => ({ tag: $("#board-tag-text").textContent, title: $("#selected").textContent });
S.demo = false; S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" }; S.items = []; S.byId = new Map(); S.selected = new Set();
S.listState = "ready"; S.runtime.error = null; S.busy = true;
S.plan = { id: "p1", status: "running", tasks: new Map() };
S.terms.acceptedVersion = ""; render(); const termsLocked = look();
S.terms.acceptedVersion = "v1"; S.runtime.error = "missing"; S.listState = "idle";
render(); const component = look();
S.runtime.error = null; S.listState = "error"; render(); const listError = look();
S.listState = "loading"; render(); const loading = look();
S.busy = false; S.plan = { id: null, status: "idle", tasks: new Map() };
S.demo = true; S.listState = "ready"; put([mk("a1", "已报", { signed: true })]);
const realNow = businessNowMs; businessNowMs = () => null; render();
const demoNoClock = look(); businessNowMs = realNow;
out.push({ termsLocked, component, listError, loading, demoNoClock });
''')[0]
        self.assertEqual(data["termsLocked"]["tag"], "准备中")
        self.assertNotIn("已暂停", data["termsLocked"]["tag"])
        self.assertEqual(data["component"]["tag"], "准备中")
        self.assertNotIn("不可用", data["component"]["tag"])
        self.assertEqual(data["listError"]["tag"], "准备中")
        self.assertNotIn("需重试", data["listError"]["tag"])
        self.assertEqual(data["loading"]["tag"], "准备中")
        self.assertNotIn("加载中", data["loading"]["tag"])
        self.assertEqual(data["demoNoClock"]["title"], "没有可报名的场次")
        self.assertNotIn("时间待校准", data["demoNoClock"]["tag"])
    # 登录、刷新、清空三个按钮各自的门禁：忙、缺组件、条款、加载、取消中。
    def test_controls_disable_login_refresh_and_clear_at_their_own_gates(self):
        data = run_js(BOARD_PRELUDE + r'''
const item = { id: "a1", name: "活动甲", place: "学生公寓", signed: false,
  checkin_required: false, checkout_required: false,
  sign_start: "2026-11-07 09:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" };
const put = () => { S.items = [normalize(item)]; S.byId = new Map([["a1", S.items[0]]]); };
const look = () => ({ login: $("#btn-login").disabled, refresh: $("#btn-refresh").disabled,
  clear: $("#btn-clear-plan").disabled });
S.demo = false; S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" }; S.runtime.error = null; S.listState = "ready";
S.busy = false; S.starting = false; S.cancel = { busyId: null };
S.plan = { id: null, status: "idle", tasks: new Map() }; S.selected = new Set(); put();
updateControls(); const ready = look();
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
updateControls(); const busy = look();
S.busy = false; S.plan = { id: null, status: "idle", tasks: new Map() };
S.runtime.error = "missing"; updateControls(); const component = look();
S.runtime.error = null; S.terms.acceptedVersion = ""; updateControls(); const terms = look();
S.terms.acceptedVersion = "v1"; S.listState = "loading"; updateControls(); const loading = look();
S.listState = "ready"; S.cancel.busyId = "a1"; updateControls(); const canceling = look();
S.cancel.busyId = null; S.selected = new Set(["a1"]); S.starting = true; updateControls();
const starting = look();
S.starting = false; updateControls(); const selected = look();
out.push({ ready, busy, component, terms, loading, canceling, starting, selected });
''')[0]
        self.assertFalse(data["ready"]["login"])
        self.assertFalse(data["ready"]["refresh"])
        self.assertTrue(data["ready"]["clear"], "没选活动时清空按钮不该出现")
        self.assertTrue(data["busy"]["login"], "计划运行中不允许再开登录窗口")
        self.assertTrue(data["busy"]["clear"])
        self.assertTrue(data["component"]["login"], "缺组件时登录按钮应禁用")
        self.assertTrue(data["terms"]["login"])
        self.assertTrue(data["terms"]["refresh"])
        self.assertTrue(data["loading"]["refresh"])
        self.assertTrue(data["canceling"]["refresh"], "正在取消报名时刷新要让开")
        self.assertTrue(data["starting"]["clear"], "正在提交时不许清空选择")
        self.assertFalse(data["selected"]["clear"])

    # 停止按钮与停止确认弹层：没计划时禁用，停止中写「正在停止」，计划结束后弹层收起并把焦点交出去。
    def test_stop_button_and_stop_ask_follow_the_plan(self):
        data = run_js(BOARD_PRELUDE + r'''
const look = () => ({ stop: $("#btn-stop").textContent, disabled: $("#btn-stop").disabled,
  ask: $("#plan-stop-ask").hidden });
S.busy = false; S.stopping = false; S.plan = { id: null, status: "idle", tasks: new Map() };
updateControls(); const noPlan = look();
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
updateControls(); const running = look();
S.stopping = true; updateControls(); const stopping = look();
S.stopping = false;
$("#plan-stop-ask").hidden = false;
$("#btn-stop-yes").id = "btn-stop-yes";
document.activeElement = $("#btn-stop-yes");
S.busy = false; S.plan = { id: "p1", status: "stopped", tasks: new Map() };
focused.length = 0; updateControls();
out.push({ noPlan, running, stopping,
  after: { ask: $("#plan-stop-ask").hidden, focused: focused.slice() } });
''')[0]
        self.assertEqual(data["noPlan"]["stop"], "停止计划")
        self.assertTrue(data["noPlan"]["disabled"])
        self.assertFalse(data["running"]["disabled"])
        self.assertEqual(data["stopping"]["stop"], "正在停止…")
        self.assertTrue(data["stopping"]["disabled"])
        self.assertTrue(data["after"]["ask"], "计划结束后停止确认弹层要收起")
        self.assertEqual(data["after"]["focused"], ["#board"],
                         "结果页没开时焦点落回大屏，而不是看不见的「完成」")
    # 运行中登录失效：电脑自动登录时只说明，来不及才说这一批会结束，来得及给重新登录。
    def test_run_warning_explains_auto_login_and_both_relogin_windows(self):
        data = run_js(BOARD_PRELUDE + r'''
S.demo = false; S.login.present = true; S.login.ok = false; S.login.result = "expired";
S.login.view = { state: "bad" }; S.busy = true;
S.plan = { id: "p1", status: "running", tasks: new Map(), source: "" };
const put = (task) => { S.plan.tasks.clear(); S.plan.tasks.set("t1", Object.assign(
  { task_id: "t1", activity_id: "a1", name: "活动甲", status: "waiting" }, task));
  render(); return { warn: $("#run-warn").textContent, hidden: $("#run-warn").hidden,
    hint: $("#plan-hint").textContent, modify: $("#btn-modify").disabled,
    why: $("#modify-why").textContent }; };
const autoSubmitting = put({ status: "submitting", attempts: 1,
  login_wait: "waiting", sign_start: "2026-11-06 13:00:00" });
S.busy = true; S.plan.tasks.clear();
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲", status: "waiting",
  login_wait: "waiting", sign_start: "2026-11-07 09:00:00" }); render();
const autoWaiting = { warn: $("#run-warn").textContent };
S.plan.tasks.clear();
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲", status: "waiting",
  sign_start: "2026-11-07 09:00:00" }); render();
const timely = { warn: $("#run-warn").textContent, modify: $("#btn-modify").disabled };
S.plan.tasks.clear();
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲", status: "submitting",
  attempts: 1, sign_start: "2026-11-06 13:00:00" }); render();
const late = { warn: $("#run-warn").textContent, modify: $("#btn-modify").disabled,
  why: $("#modify-why").textContent };
S.plan.source = "phone"; S.plan.tasks.clear();
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲", status: "waiting",
  sign_start: "2026-11-07 09:00:00" }); render();
const phone = { hint: $("#plan-hint").textContent };
out.push({ autoSubmitting, autoWaiting, timely, late, phone });
''')[0]
        self.assertIn("电脑正在自动登录（最多约 20 秒）", data["autoSubmitting"]["warn"])
        self.assertIn("成功后接着提交", data["autoSubmitting"]["warn"])
        self.assertIn("计划照常等开放，不用你管", data["autoWaiting"]["warn"])
        self.assertIn("只要在", data["timely"]["warn"])
        self.assertIn("重新登录", data["timely"]["warn"])
        self.assertFalse(data["timely"]["modify"])
        self.assertIn("来不及重新登录", data["late"]["warn"])
        self.assertIn("正在提交的场次", data["late"]["warn"])
        self.assertTrue(data["late"]["modify"])
        self.assertIn("正在提交，现在不能修改", data["late"]["why"])
        self.assertIn("可以最小化窗口", data["phone"]["hint"])
        self.assertIn("这个计划是从手机开始的，电脑和手机都能看进度、停止。", data["phone"]["hint"])

    # 运行中只留「修改计划/停止计划」；草稿才摆检查条与开始按钮，修改中才给「放弃修改」。
    def test_board_actions_show_only_what_the_phase_allows(self):
        data = run_js(BOARD_PRELUDE + r'''
const item = { id: "a1", name: "活动甲", place: "学生公寓", signed: false,
  checkin_required: false, checkout_required: false,
  sign_start: "2026-11-07 09:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" };
S.items = [normalize(item)]; S.byId = new Map([["a1", S.items[0]]]); S.selected = new Set();
const look = () => ({ actions: $("#route-actions").hidden, checks: $("#plan-checks").hidden,
  start: $("#btn-plan").hidden, restore: $("#btn-edit-restore").hidden,
  clear: $("#btn-clear-plan").hidden, pick: $("#btn-board-pick").hidden });
S.busy = false; S.plan = { id: null, status: "idle", tasks: new Map() };
$("#plan-checks").hidden = true; $("#btn-plan").hidden = true;
render(); const draft = look();
S.editing = { ids: [], doneN: 0 }; render(); const editing = look();
S.editing = null; S.busy = true;
S.plan = { id: "p1", status: "running", tasks: new Map() };
render(); const running = look();
S.busy = false; S.plan = { id: "p1", status: "completed", tasks: new Map([
  ["t1", { task_id: "t1", activity_id: "a1", name: "活动甲", status: "success" }]]) };
openResultPage(); render(); const result = look();
out.push({ draft, editing, running, result });
''')[0]
        self.assertFalse(data["draft"]["actions"], "草稿要看得到主按钮")
        self.assertFalse(data["draft"]["checks"], "草稿要把检查条放出来")
        self.assertFalse(data["draft"]["start"], "草稿要把开始按钮放出来")
        self.assertTrue(data["draft"]["restore"], "没在修改时不显示「放弃修改」")
        self.assertTrue(data["draft"]["pick"], "已选活动时不显示「选这一场」")
        self.assertFalse(data["editing"]["restore"], "修改中要显示「放弃修改」")
        self.assertTrue(data["running"]["actions"], "运行中收起草稿那排按钮")
        self.assertTrue(data["running"]["pick"])
        self.assertTrue(data["result"]["actions"], "结果页不摆开始按钮")
        self.assertTrue(data["result"]["clear"])
    # 刷新核对前后任务卡换说法；学校列表显示已报名就把标签改成「报名成功」。
    def test_verify_task_switches_the_card_wording(self):
        data = run_js(BOARD_PRELUDE + r'''
load([mk("a1", "活动甲")]);
S.plan = { id: "p1", status: "partial", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "活动甲",
  status: "failed", stop_reason: "unconfirmed", attempts: 1 });
S.busy = true; render(); const before = $("#plan-tasks").textContent;
S.busy = false; S.listState = "ready"; openResultPage();
verifyTask("t1"); render(); const after = $("#plan-tasks").textContent;
const asked = Array.from(S.verifyAsked);
S.items[0].signed = true; S.byId.set("a1", S.items[0]); render();
const verified = $("#plan-tasks").textContent;
S.plan.tasks.clear();
S.plan.tasks.set("t2", { task_id: "t2", activity_id: "a1", name: "活动甲" });
render(); const noStatus = $("#plan-tasks").textContent;
out.push({ before, after, asked, verified, noStatus });
''')[0]
        self.assertIn("待核对", data["before"])
        self.assertIn("刷新核对", data["after"])
        self.assertIn("学校列表还没显示已报名", data["after"])
        self.assertIn("刷新核对", data["before"] + data["after"])
        self.assertEqual(data["asked"], ["t1"], "点过刷新核对要把这一场记下来")
        self.assertIn("报名成功", data["verified"])
        self.assertIn("学校显示已报名", data["verified"])
        self.assertIn("排队", data["noStatus"], "缺状态字段的旧载荷按「排队」显示")
    # 列表被刷新掉或还没到时，大屏与任务卡用任务自带字段显示，不回退到别的活动。
    def test_board_falls_back_to_the_task_fields_without_a_list_item(self):
        data = run_js(BOARD_PRELUDE + r'''
load([]);
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
const look = (task) => { S.plan.tasks.clear(); S.plan.tasks.set("t1", Object.assign(
  { task_id: "t1", status: "waiting", sign_start: "2026-11-07 09:00:00" }, task));
  render(); return { title: $("#selected").textContent, card: $("#plan-tasks").textContent }; };
const named = look({ activity_id: "gone", name: "已不在列表的活动" });
const unnamed = look({ activity_id: "gone" });
const empty = look({});
out.push({ named, unnamed, empty });
''')[0]
        self.assertEqual(data["named"]["title"], "已不在列表的活动")
        self.assertIn("已不在列表的活动", data["named"]["card"])
        self.assertEqual(data["unnamed"]["title"], "这一场活动")
        self.assertEqual(data["empty"]["title"], "这一场活动")
    # 修改计划的门禁：没有可信时间、有场次在提交、离开放不到一百秒都改不了。
    def test_modify_gate_closes_on_each_late_condition(self):
        data = run_js(BOARD_PRELUDE + r'''
S.demo = false; S.login.present = true; S.login.ok = true; S.login.result = "valid";
S.login.view = { state: "ok" }; S.busy = true;
S.plan = { id: "p1", status: "running", tasks: new Map() };
const look = (task) => { S.plan.tasks.clear(); S.plan.tasks.set("t1", Object.assign(
  { task_id: "t1", activity_id: "a1", name: "活动甲" }, task));
  render(); return { modify: $("#btn-modify").disabled, why: $("#modify-why").textContent }; };
const far = look({ status: "waiting", sign_start: "2026-11-07 09:00:00" });
const near = look({ status: "waiting", sign_start: "2026-11-06 14:01:00" });
const submitting = look({ status: "submitting", attempts: 1, sign_start: "2026-11-06 13:00:00" });
const realNow = businessNowMs; businessNowMs = () => null;
const noClock = look({ status: "waiting", sign_start: "2026-11-07 09:00:00" });
businessNowMs = realNow;
out.push({ far, near, submitting, noClock });
''')[0]
        self.assertFalse(data["far"]["modify"], "离开放还早时可以修改")
        self.assertIn("可以放回草稿", data["far"]["why"])
        self.assertTrue(data["near"]["modify"], "离开放不到 100 秒时不能再改")
        self.assertIn("100 秒内开放", data["near"]["why"])
        self.assertTrue(data["submitting"]["modify"])
        self.assertIn("有场次正在提交", data["submitting"]["why"])
        self.assertTrue(data["noClock"]["modify"], "没有可信现在时不能修改")
        self.assertIn("100 秒内开放", data["noClock"]["why"])

# ==================== 源自 test_ui_plan_flow.py ====================
"""计划开始、对账、停止、修改和结果出口的行为测试。

@author Env0i
"""


TESTS = Path(__file__).resolve().parents[1]
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))



FLOW_PRELUDE = r'''
setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
S.terms.version = "v1"; S.terms.acceptedVersion = "v1";
S.terms.acceptedVersion = "v1"; S.demo = true; S.online = true;
const flush = async () => { for (let i = 0; i < 8; i += 1) await Promise.resolve(); };
const mk = (id, name, extra) => Object.assign({ id: id, name: name,
  place: "学生公寓", signed: false, checkin_required: false, checkout_required: false,
  sign_start: "2026-11-07 09:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" }, extra || {});
const load = (items) => window.onBackend.activities({ ok: true, items: items });
'''


class PlanFlowBehaviorTests(unittest.TestCase):
    # 计划已经运行时焦点在页面上按回车，用户看不到失败结果，也不会再次发开始请求。
    def test_enter_during_running_plan_does_not_start_again(self):
        data = run_js(FLOW_PRELUDE + r'''
let starts = 0;
window.pywebview = { api: { start_plan: () => { starts += 1; return Promise.resolve({ ok: true }); } } };
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
render(); __dispatchKey({ key: "Enter" });
out.push({ result: $("#result").textContent, starts: starts,
  button: $("#btn-plan").textContent });
''')[0]
        self.assertEqual(data["button"], "计划运行中")
        self.assertEqual(data["result"], "")
        self.assertEqual(data["starts"], 0)

    # 已完成计划收到同计划迟到的运行事件时，用户仍看到结果态，忙标志不会复活。
    def test_late_same_plan_events_do_not_revive_terminal_plan(self):
        data = run_js(FLOW_PRELUDE + r'''
S.busy = false;
S.plan = { id: "p1", gen: 3, status: "completed", tasks: new Map([
  ["t1", { task_id: "t1", activity_id: "a1", name: "活动甲", status: "success" }],
]) };
openResultPage(); render();
window.onBackend.plan({ plan_id: "p1", plan_generation: 3, status: "running", tasks: [] });
window.onBackend.task({ plan_id: "p1", plan_generation: 3, task_id: "t1", activity_id: "a1",
  name: "活动甲", status: "waiting" });
render();
out.push({ title: $("#selected").textContent, button: $("#btn-plan").textContent,
  busy: S.busy, status: S.plan.status, resultOpen: S.resultOpen });
''')[0]
        self.assertIn("报名计划", data["title"])
        self.assertNotEqual(data["button"], "计划运行中")
        self.assertFalse(data["busy"])
        self.assertEqual(data["status"], "completed")
        self.assertTrue(data["resultOpen"])

    # 开始桥接没有及时回话时，用户先看到提交中，再看到正在确认且不能重复开始。
    def test_start_timeout_enters_reconciliation_without_restarting(self):
        data = run_js(FLOW_PRELUDE + r'''
let starts = 0;
window.pywebview = { api: {
  start_plan: () => { starts += 1; return Promise.reject(new Error("没有回话")); },
  start_request_state: () => new Promise(() => {}),
} };
load([mk("a1", "活动甲")]); S.selected.add("a1");
startPlan(); const submitting = { text: $("#btn-plan").textContent, disabled: $("#btn-plan").disabled };
await flush();
out.push({ submitting, reconciling: { text: $("#result").textContent,
  button: $("#btn-plan").textContent, disabled: $("#btn-plan").disabled,
  starts: starts, state: S.startRequest.state } });
''')[0]
        self.assertEqual(data["submitting"]["text"], "正在提交…")
        self.assertTrue(data["submitting"]["disabled"])
        self.assertIn("正在确认是否启动", data["reconciling"]["button"] + data["reconciling"]["text"])
        self.assertTrue(data["reconciling"]["disabled"])
        self.assertEqual(data["reconciling"]["starts"], 1)
        self.assertEqual(data["reconciling"]["state"], "reconciling")

    # 对账失败时写结果未确认和重新确认入口，不能把启动按钮放回可点状态。
    def test_reconciliation_failure_leaves_visible_unknown_result(self):
        data = run_js(FLOW_PRELUDE + r'''
window.pywebview = { api: { start_request_state: () => Promise.reject(new Error("对账失败")) } };
S.startRequest = { id: "r1", state: "reconciling", timer: null, queryTimer: null, reconcile: 0, gen: 0 };
reconcileStart("r1"); await flush();
out.push({ result: $("#result").textContent, button: $("#btn-plan").textContent,
  disabled: $("#btn-plan").disabled, state: S.startRequest.state });
''')[0]
        self.assertIn("结果未确认，请勿重复启动", data["result"])
        self.assertIn("重新确认", data["result"])
        self.assertTrue(data["disabled"])
        self.assertEqual(data["state"], "unknown")

    # 停止被后端拒绝时，正在停止会收回，修改态也结束，运行记录说明计划仍在运行。
    def test_stop_rejection_clears_stopping_and_editing(self):
        data = run_js(FLOW_PRELUDE + r'''
window.pywebview = { api: { stop_plan: () => Promise.resolve({ ok: false, text: "暂时不能停" }) } };
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.editing = { ids: [], doneN: 0 }; doStopPlan();
const during = { text: $("#btn-stop").textContent, stopping: S.stopping };
await flush(); render();
out.push({ during, after: { text: $("#btn-stop").textContent, stopping: S.stopping,
  editing: S.editing, log: S.recentLogs.join("|") } });
''')[0]
        self.assertEqual(data["during"]["text"], "正在停止…")
        self.assertTrue(data["during"]["stopping"])
        self.assertEqual(data["after"]["text"], "停止计划")
        self.assertFalse(data["after"]["stopping"])
        self.assertIsNone(data["after"]["editing"])
        self.assertIn("停止没成功，计划继续运行", data["after"]["log"])

    # 停止成功后收到结束事件，按钮回到停止计划，结果页打开且不再保留忙态。
    def test_stop_success_waits_for_plan_done_before_result(self):
        data = run_js(FLOW_PRELUDE + r'''
window.pywebview = { api: { stop_plan: () => Promise.resolve({ ok: true }) } };
S.busy = true; S.plan = { id: "p1", gen: 1, status: "running", tasks: new Map() };
doStopPlan(); const during = { text: $("#btn-stop").textContent, busy: S.busy };
window.onBackend.plan_done({ plan_id: "p1", plan_generation: 1, status: "stopped", summary: {} });
render();
out.push({ during, after: { text: $("#btn-stop").textContent, busy: S.busy,
  resultOpen: S.resultOpen === true } });
''')[0]
        self.assertEqual(data["during"]["text"], "正在停止…")
        self.assertTrue(data["during"]["busy"])
        self.assertEqual(data["after"]["text"], "停止计划")
        self.assertFalse(data["after"]["busy"])
        self.assertTrue(data["after"]["resultOpen"])

    # 放弃修改前先恢复进入修改时的原计划场次，再发起新的开始请求。
    def test_restore_edited_plan_sends_original_selection(self):
        data = run_js(FLOW_PRELUDE + r'''
const calls = [];
window.pywebview = { api: { start_plan: (...args) => { calls.push(args); return Promise.resolve({ ok: false, text: "停在提交" }); } } };
load([mk("a1", "原计划"), mk("a2", "后来勾选")]);
S.selected.add("a2"); S.editing = { ids: ["a1"], doneN: 0 };
restoreEditedPlan(); await flush();
out.push({ selected: Array.from(S.selected), sent: calls.length ? calls[0][0].map((x) => x.id) : [],
  board: $("#selected").textContent });
''')[0]
        self.assertEqual(data["sent"], ["a1"])
        self.assertEqual(data["selected"], ["a1"])
        self.assertNotIn("修改中", data["board"])

    # 新代次计划事件可以接管旧计划，旧代次事件不能清掉当前运行态。
    def test_old_plan_event_cannot_replace_current_running_plan(self):
        data = run_js(FLOW_PRELUDE + r'''
S.busy = true; S.plan = { id: "new", gen: 5, status: "running", tasks: new Map() };
S.plan.tasks.set("new-task", { task_id: "new-task", name: "当前活动", status: "waiting" });
window.onBackend.plan({ plan_id: "old", plan_generation: 4, status: "stopped", tasks: [] });
render();
out.push({ id: S.plan.id, status: S.plan.status, busy: S.busy,
  task: S.plan.tasks.has("new-task"), title: $("#selected").textContent });
''')[0]
        self.assertEqual(data["id"], "new")
        self.assertEqual(data["status"], "running")
        self.assertTrue(data["busy"])
        self.assertTrue(data["task"])
        self.assertNotIn("报名计划已停止", data["title"])

    # 修改中计划自然结束时，修改作废，结果页显示新计划结论，不把旧场次放回选择。
    def test_natural_end_cancels_editing_and_opens_result(self):
        data = run_js(FLOW_PRELUDE + r'''
load([mk("a1", "活动甲")]); S.editing = { ids: ["a1"], doneN: 0 };
window.onBackend.plan({ plan_id: "p1", plan_generation: 2, status: "running",
  tasks: [{ task_id: "t1", activity_id: "a1", name: "活动甲", status: "failed" }] });
window.onBackend.plan_done({ plan_id: "p1", plan_generation: 2, status: "stopped", summary: {} });
render();
out.push({ editing: S.editing, selected: Array.from(S.selected), resultOpen: S.resultOpen === true,
  title: $("#selected").textContent });
''')[0]
        self.assertIsNone(data["editing"])
        self.assertEqual(data["selected"], [])
        self.assertTrue(data["resultOpen"])
        self.assertIn("报名计划已停止", data["title"])

    # 完成结果页清空选择并回到普通草稿，计划栏不再显示上一轮任务卡。
    def test_finish_result_returns_to_empty_draft(self):
        data = run_js(FLOW_PRELUDE + r'''
load([mk("a1", "活动甲")]); S.selected.add("a1");
S.plan = { id: "p1", status: "completed", tasks: new Map([
  ["t1", { task_id: "t1", activity_id: "a1", name: "活动甲", status: "success" }],
]) };
openResultPage(); render(); finishResult(); render();
out.push({ resultOpen: S.resultOpen, selected: Array.from(S.selected),
  tasks: $("#plan-tasks").textContent, title: $("#selected").textContent });
''')[0]
        self.assertFalse(data["resultOpen"])
        self.assertEqual(data["selected"], [])
        self.assertEqual(data["tasks"], "")
        self.assertNotEqual(data["title"], "报名计划完成")
    # 登录窗口没能打开时把原因说出来并回滚，演示模式与组件缺失各走各的出口。
    def test_login_start_reports_failure_and_keeps_previous_session(self):
        data = run_js(FLOW_PRELUDE + r'''
const reset = () => { S.demo = false; S.busy = false; S.login.present = true;
  S.login.ok = true; S.login.result = "valid"; S.login.checking = false;
  S.login.loginPending = false; S.login.view = { state: "ok" };
  S.login.preLoginSnapshot = null; setResult(null); };
reset();
window.pywebview = { api: { login: () => Promise.resolve({ ok: false, text: "窗口没起来" }) } };
doLogin();
const pending = { board: $("#selected").textContent, pending: S.login.loginPending,
  busy: S.busy };
await flush();
const refused = { text: $("#result").textContent, pending: S.login.loginPending, busy: S.busy,
  result: S.login.result, present: S.login.present };
reset();
window.pywebview = { api: { login: () => Promise.reject(new Error("桥接断了")) } };
doLogin(); await flush();
const crashed = { text: $("#result").textContent, busy: S.busy };
reset(); S.demo = true;
window.pywebview = { api: { login: () => Promise.resolve({ demo: true, text: "演示模式不联网。" }) } };
doLogin(); await flush();
const demo = { text: $("#result").textContent, busy: S.busy };
reset();
window.pywebview = { api: { login: () => Promise.resolve({ ok: false, text: "x",
  error: "worker_missing" }) } };
doLogin(); await flush();
const component = { text: $("#result").textContent, banner: $("#banners").textContent,
  busy: S.busy };
out.push({ pending, refused, crashed, demo, component });
''')[0]
        self.assertEqual(data["pending"]["board"], "正在打开登录窗口")
        self.assertTrue(data["pending"]["pending"])
        self.assertTrue(data["pending"]["busy"])
        self.assertIn("登录没能开始", data["refused"]["text"])
        self.assertIn("窗口没起来", data["refused"]["text"])
        self.assertFalse(data["refused"]["pending"])
        self.assertFalse(data["refused"]["busy"])
        self.assertEqual(data["refused"]["result"], "valid", "登录没开始时旧结论要原样留着")
        self.assertTrue(data["refused"]["present"])
        self.assertIn("登录没能开始", data["crashed"]["text"])
        self.assertIn("桥接断了", data["crashed"]["text"])
        self.assertFalse(data["crashed"]["busy"])
        self.assertIn("演示模式不登录", data["demo"]["text"])
        self.assertIn("演示模式不联网", data["demo"]["text"])
        self.assertFalse(data["demo"]["busy"])
        self.assertNotIn("登录没能开始", data["component"]["text"])
        self.assertIn("程序组件缺失", data["component"]["banner"])
        self.assertFalse(data["component"]["busy"])
    # 开始报名计划前逐个挡住：忙、条款、没选、场次有问题；挡住时一个请求都不发。
    def test_start_plan_refuses_before_sending_anything(self):
        data = run_js(FLOW_PRELUDE + r'''
let starts = 0;
window.pywebview = { api: { start_plan: () => { starts += 1; return Promise.resolve({ ok: true }); } } };
load([mk("a1", "活动甲"), mk("a2", "活动乙")]);
S.selected.add("a1"); S.listState = "ready";
S.busy = true; startPlan(); const busy = { starts: starts, result: $("#result").textContent };
S.busy = false; S.demo = false; S.terms.acceptedVersion = ""; startPlan();
const terms = { starts: starts, result: $("#result").textContent };
S.demo = true; S.terms.acceptedVersion = "v1"; S.selected = new Set(); startPlan();
const empty = { starts: starts, result: $("#result").textContent };
S.selected = new Set(["a1", "a2"]); startPlan();
const conflict = { starts: starts, result: $("#result").textContent,
  board: $("#plan-conflicts").textContent };
out.push({ busy, terms, empty, conflict });
''')[0]
        self.assertEqual(data["busy"]["starts"], 0, "计划运行中不能再发一次开始请求")
        self.assertEqual(data["busy"]["result"], "")
        self.assertEqual(data["terms"]["starts"], 0, "条款没同意不能发开始请求")
        self.assertIn("还没选活动", data["empty"]["result"])
        self.assertEqual(data["empty"]["starts"], 0)
        self.assertIn("计划还不能开始", data["conflict"]["result"])
        self.assertIn("活动时间重叠", data["conflict"]["board"])
        self.assertEqual(data["conflict"]["starts"], 0)

    # 后端接纳后排好场次并写运行记录；接纳回来的计划已经结束就不再置忙。
    def test_start_plan_reports_the_ack_and_respects_a_terminal_ack(self):
        data = run_js(FLOW_PRELUDE + r'''
window.pywebview = { api: { start_plan: () => Promise.resolve({ ok: true, plan_id: "p1" }) } };
load([mk("a1", "活动甲")]); S.selected.add("a1"); S.listState = "ready";
startPlan(); await flush(); render();
const accepted = { busy: S.busy, planId: S.plan.id, log: S.recentLogs.join("|"),
  title: $("#selected").textContent, button: $("#btn-plan").textContent };
S.busy = false; S.plan = { id: null, status: "idle", tasks: new Map() }; setResult(null);
window.pywebview = { api: { start_plan: () => Promise.resolve({ ok: true, plan_id: "p2" }) } };
startPlan(); await flush();
S.plan.status = "completed"; S.busy = false;
window.pywebview = { api: { start_plan: () => Promise.resolve({ ok: true, plan_id: "p2" }) } };
startPlan(); await flush(); render();
const terminal = { busy: S.busy, status: S.plan.status };
out.push({ accepted, terminal });
''')[0]
        self.assertTrue(data["accepted"]["busy"])
        self.assertEqual(data["accepted"]["planId"], "p1")
        self.assertIn("已安排 1 场活动：1 场预报名等开放。", data["accepted"]["log"])
        self.assertEqual(data["accepted"]["title"], "正在准备报名")
        self.assertEqual(data["accepted"]["button"], "计划运行中")
        self.assertFalse(data["terminal"]["busy"])
        self.assertEqual(data["terminal"]["status"], "completed")

    # 后端拒绝开始的三种情况：条款回绝回到门禁、组件失败只挂横幅、其余给结果框。
    def test_start_plan_rejection_branches_show_their_own_exit(self):
        data = run_js(FLOW_PRELUDE + r'''
const run = async (reply) => {
  window.pywebview = { api: { start_plan: () => Promise.resolve(reply) } };
  S.busy = false; S.starting = false;
  S.startRequest = { id: "", state: "idle", timer: null, queryTimer: null, reconcile: 0, gen: 0 };
  S.terms.acceptedVersion = "v1"; S.terms.unknown = false;
  S.runtime = { error: null, checkPending: false, listPending: false, roundError: null };
  setResult(null); load([mk("a1", "活动甲")]); S.selected = new Set(["a1"]);
  S.listState = "ready"; S.plan = { id: null, status: "idle", tasks: new Map() };
  startPlan(); await flush(); render();
  return { result: $("#result").textContent, banner: $("#banners").textContent,
    busy: S.busy, accepted: S.terms.acceptedVersion, unknown: S.terms.unknown };
};
const terms = await run({ ok: false, error: "terms_required",
  terms: { version: "v2", accepted_version: "" } });
const component = await run({ ok: false, error: "worker_missing", text: "组件缺失" });
const plain = await run({ ok: false, text: "场次已截止", errors: [], conflicts: [] });
out.push({ terms, component, plain });
''')[0]
        self.assertEqual(data["terms"]["accepted"], "")
        self.assertFalse(data["terms"]["unknown"])
        self.assertFalse(data["terms"]["busy"])
        self.assertIn("程序组件缺失", data["component"]["banner"])
        self.assertEqual(data["component"]["result"], "")
        self.assertFalse(data["component"]["busy"])
        self.assertIn("场次已截止", data["plain"]["result"])
        self.assertFalse(data["plain"]["busy"])

    # 同一场的进度事件先到、终态后到、又来了迟到的进度：标签只按终态走，不退回运行态。
    def test_task_events_keep_the_terminal_fact_and_update_the_card(self):
        data = run_js(FLOW_PRELUDE + r'''
load([mk("a1", "活动甲")]);
S.busy = true; S.plan = { id: "p1", gen: 1, status: "running", tasks: new Map() };
window.onBackend.task({ plan_id: "p1", plan_generation: 1, task_id: "t1", activity_id: "a1",
  name: "活动甲", status: "waiting", sign_start: "2026-11-07 09:00:00" });
render(); const waiting = { card: $("#plan-tasks").textContent, status: S.plan.tasks.get("t1").status };
window.onBackend.task({ plan_id: "p1", plan_generation: 1, task_id: "t1", activity_id: "a1",
  name: "活动甲", status: "success", last_reason: "报名成功。" });
render(); const done = { card: $("#plan-tasks").textContent, status: S.plan.tasks.get("t1").status,
  log: S.recentLogs.join("|") };
window.onBackend.task({ plan_id: "p1", plan_generation: 1, task_id: "t1", activity_id: "a1",
  name: "活动甲", status: "waiting", attempts: 0 });
render(); const late = { status: S.plan.tasks.get("t1").status,
  card: $("#plan-tasks").textContent };
out.push({ waiting, done, late });
''')[0]
        self.assertIn("等待开放", data["waiting"]["card"])
        self.assertEqual(data["waiting"]["status"], "waiting")
        self.assertIn("报名成功", data["done"]["card"])
        self.assertEqual(data["done"]["status"], "success")
        self.assertIn("报名成功：活动甲", data["done"]["log"])
        self.assertEqual(data["late"]["status"], "success", "终态不能被迟到的进度拖回去")
        self.assertIn("报名成功", data["late"]["card"])
    # 开始请求把每场的时间和模式一起交上去；后端说「还在处理」时不重发，改为对账。
    def test_start_plan_sends_full_items_and_waits_on_pending(self):
        data = run_js(FLOW_PRELUDE + r'''
const calls = [];
window.pywebview = { api: {
  start_plan: (...args) => { calls.push(args); return Promise.resolve({ pending: true }); },
  start_request_state: () => new Promise(() => {}),
} };
load([mk("a1", "活动甲"), mk("a2", "活动乙", { sign_start: "2026-11-06 13:00:00",
  act_start: "2026-11-10 09:00:00", act_end: "2026-11-10 11:00:00" })]);
S.selected = new Set(["a1", "a2"]); S.listState = "ready"; S.busy = false;
startPlan(); await flush();
const sent = calls.length ? calls[0][0] : [];
out.push({ calls: calls.length, items: sent, state: S.startRequest.state,
  starting: S.starting, button: $("#btn-plan").textContent });
''')[0]
        self.assertEqual(data["calls"], 1, "回「还在处理」不能再发第二次开始请求")
        self.assertEqual(len(data["items"]), 2)
        self.assertEqual(data["items"][0]["sign_start"], "2026-11-07 09:00:00")
        self.assertEqual(data["items"][0]["sign_end"], "2026-11-08 09:00:00")
        self.assertEqual(data["items"][0]["act_start"], "2026-11-09 09:00:00")
        self.assertEqual(data["items"][0]["signup_mode"], "pre_register")
        self.assertEqual(data["items"][1]["signup_mode"], "instant_signup")
        self.assertEqual(data["state"], "reconciling")
        self.assertTrue(data["starting"])
        self.assertEqual(data["button"], "正在确认是否启动…")
    # 对账确认已接纳时按快照恢复任务与停止按钮；快照已经结束就不再置忙。
    def test_reconcile_accepted_restores_tasks_or_keeps_the_terminal_state(self):
        script = FLOW_PRELUDE + r'''
const run = async (snapshot, finished) => {
  S.busy = false; S.starting = true;
  S.plan = { id: null, status: "idle", tasks: new Map() };
  S.startRequest = { id: "r1", state: "submitting", timer: null, queryTimer: null, reconcile: 0, gen: 0 };
  window.pywebview = { api: { start_request_state: () => Promise.resolve({
    state: "accepted", plan_id: "p1", running: !finished, finished: finished, snapshot: snapshot,
    plan_generation: 2 }) } };
  reconcileStart("r1"); await flush(); render();
  return { busy: S.busy, planId: S.plan.id, status: S.plan.status,
    tasks: Array.from(S.plan.tasks.keys()), stop: $("#btn-stop").disabled,
    resultOpen: S.resultOpen === true, result: $("#result").textContent,
    title: $("#selected").textContent };
};
'''
        running = run_js(script + r'''
const running = await run({ status: "running", tasks: [
  { task_id: "t1", activity_id: "a1", name: "活动甲", status: "waiting",
    sign_start: "2026-11-07 09:00:00" }] }, false);
out.push(running);
''')[0]
        finished = run_js(script + r'''
const finished = await run({ status: "completed", tasks: [
  { task_id: "t1", activity_id: "a1", name: "活动甲", status: "success" }] }, true);
out.push(finished);
''')[0]
        data = {"running": running, "finished": finished}
        self.assertTrue(data["running"]["busy"])
        self.assertEqual(data["running"]["planId"], "p1")
        self.assertEqual(data["running"]["tasks"], ["t1"])
        self.assertFalse(data["running"]["stop"])
        self.assertEqual(data["running"]["title"], "活动甲")
        self.assertFalse(data["finished"]["busy"], "接纳回来的快照已经结束，不能置忙")
        self.assertEqual(data["finished"]["status"], "completed")
        self.assertTrue(data["finished"]["resultOpen"])
        self.assertIn("报名计划完成", data["finished"]["title"])

    def test_stop_plan_timeout_reconciles_when_plan_done_is_lost(self):
        """stop_plan 返回 ok 但 plan_done 丢失时，15 秒兜底对账应解除 S.stopping 并给出提示。"""
        data = run_js(FLOW_PRELUDE + r'''
const origSet = setTimeout, origClear = clearTimeout;
const timers = new Map(); let seq = 0;
setTimeout = (fn, ms) => { const id = ++seq; timers.set(id, { fn, ms }); return id; };
clearTimeout = (id) => { timers.delete(id); };
window.pywebview = { api: {
  stop_plan: () => Promise.resolve({ ok: true }),
  bootstrap: () => Promise.resolve({ busy: true, plan: { plan_id: "p1", status: "running", tasks: [] } }),
} };
S.busy = true;
S.plan = { id: "p1", gen: 1, status: "running", tasks: new Map() };
doStopPlan(); await flush();
const armedMs = Array.from(timers.values()).map((t) => t.ms);
for (const [id, t] of Array.from(timers.entries())) { if (t.ms === 15000) { timers.delete(id); t.fn(); } }
await flush();
const afterTimeout = { stopping: S.stopping, note: S.stopNote && S.stopNote.text };
doStopPlan(); await flush();
const armedCount = Array.from(timers.values()).filter((t) => t.ms === 15000).length;
handlePlanDone({ plan_id: "p1", plan_generation: 1, status: "stopped", tasks: [] });
const afterDoneCount = Array.from(timers.values()).filter((t) => t.ms === 15000).length;
setTimeout = origSet; clearTimeout = origClear;
out.push({ armedMs, afterTimeout, armedCount, afterDoneCount });
''')[0]
        self.assertIn(15000, data["armedMs"])
        self.assertFalse(data["afterTimeout"]["stopping"])
        self.assertIn("超时", data["afterTimeout"]["note"] or "")
        self.assertEqual(data["armedCount"], 1)
        self.assertEqual(data["afterDoneCount"], 0)

# ==================== 计划栏草稿段：提醒分组卡、继续勾选空位与竖排路线图 ====================
"""计划栏草稿段的分组卡行为：提醒卡位置、底栏跳转按钮、虚线空位与路线站行。

结构断言读 index.html 的计划栏片段（沙箱桩没有真实层级）；行为断言走整页沙箱，
开始前提醒的触发数据用「断网 + 1 小时后开放」凑出两条，不碰真实网络。

@author Env0i
"""


TESTS = Path(__file__).resolve().parents[1]
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))


PANEL_PRELUDE = r'''
setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
S.terms.version = "v1"; S.terms.acceptedVersion = "v1"; S.demo = true; S.online = true;
const mk = (id, name, extra) => Object.assign({ id: id, name: name,
  place: "学生公寓", signed: false, checkin_required: false, checkout_required: false,
  sign_start: "2026-11-07 09:00:00", sign_end: "2026-11-08 09:00:00",
  act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 11:00:00" }, extra || {});
const load = (items) => window.onBackend.activities({ ok: true, items: items });
'''


class PlanDraftPrewarnCardTests(unittest.TestCase):
    def _board_slices(self):
        """计划栏主体与底栏的 index.html 片段：结构断言用（沙箱桩没有层级）。"""
        html = (TESTS.parent / "ui" / "index.html").read_text(encoding="utf-8")
        body_at = html.index('<div class="b-body">')
        foot_at = html.index('<div class="b-foot">', body_at)
        return html[body_at:foot_at], html[foot_at:]

    # 两条提醒时分组卡要在主体里、排在尝试时长之前；底栏只有跳转按钮且数字随提醒走。
    def test_two_warnings_put_the_card_in_the_body_and_wire_the_jump(self):
        data = run_js(PANEL_PRELUDE + r'''
load([mk("a1", "活动甲")]);
S.online = false;
S.selected.add("a1"); render();
const look = { cardHidden: $("#plan-prewarn-card").hidden, ulHidden: $("#plan-prewarn").hidden,
  ul: $("#plan-prewarn").innerHTML, jumpHidden: $("#btn-prewarn-jump").hidden,
  jumpText: $("#prewarn-jump-text").textContent, checksHidden: $("#plan-checks").hidden };
const card = $("#plan-prewarn-card");
const scrolls = [];
card.scrollIntoView = (opts) => scrolls.push(opts);
$("#btn-prewarn-jump").click();
out.push({ look: look, scrolls: scrolls });
''')[0]
        look = data["look"]
        self.assertEqual(data["scrolls"], [{"block": "nearest", "behavior": "smooth"}],
                         "点了跳转按钮要把提醒卡滚进可见区")
        self.assertFalse(look["cardHidden"], "有提醒时分组卡要展开")
        self.assertFalse(look["ulHidden"])
        self.assertIn('data-tone="bad"', look["ul"])
        self.assertIn('data-tone="warn"', look["ul"])
        self.assertFalse(look["jumpHidden"], "有提醒时底栏摆跳转按钮")
        self.assertIn("有 2 条提醒", look["jumpText"])
        self.assertTrue(look["checksHidden"], "有提醒时检查小签让位")
        body, foot = self._board_slices()
        self.assertIn('id="plan-prewarn"', body)
        self.assertNotIn("plan-prewarn", foot, "底栏不再放开始前提醒")
        order = [body.index('id="plan-conflicts"'), body.index('id="plan-tickets"'),
                 body.index('id="plan-prewarn-card"'), body.index('id="policy-line"')]
        self.assertEqual(order, sorted(order), "提醒分组卡要排在已选清单之后、尝试时长之前")
        self.assertIn('id="btn-prewarn-jump"', foot)
        self.assertLess(foot.index('id="btn-prewarn-jump"'), foot.index('id="btn-plan"'))

    # 没有提醒时跳转按钮收起，检查小签照旧摆出来。
    def test_no_warnings_keep_the_check_chips_instead_of_the_jump(self):
        data = run_js(PANEL_PRELUDE + r'''
load([mk("a1", "活动甲", { sign_start: "2026-11-06 14:30:00" })]);
S.selected.add("a1"); render();
out.push({ jumpHidden: $("#btn-prewarn-jump").hidden, cardHidden: $("#plan-prewarn-card").hidden,
  checksHidden: $("#plan-checks").hidden, chips: $("#plan-checks").textContent });
''')[0]
        self.assertTrue(data["jumpHidden"], "没有提醒时跳转按钮要收起")
        self.assertTrue(data["cardHidden"])
        self.assertFalse(data["checksHidden"], "没有提醒时检查小签照旧")
        self.assertIn("都没问题", data["chips"])

    # 已选不足 3 场时空位出现，3 场或修改中收起；空位只展示，aria-hidden 不是控件。
    def test_placeholder_slot_follows_the_selected_count(self):
        data = run_js(PANEL_PRELUDE + r'''
load([mk("a1", "活动甲", { sign_start: "2026-11-06 14:30:00" }),
  mk("a2", "活动乙", { sign_start: "2026-11-06 14:30:00" }),
  mk("a3", "活动丙", { sign_start: "2026-11-06 14:30:00" })]);
S.selected.add("a1"); render();
const one = { hidden: $("#plan-tickets-more").hidden, text: $("#plan-tickets-more").textContent };
S.selected.add("a2"); S.selected.add("a3"); render();
const three = { hidden: $("#plan-tickets-more").hidden };
S.selected.delete("a2"); S.selected.delete("a3"); S.editing = { ids: ["a1"], doneN: 0 }; render();
const editing = { hidden: $("#plan-tickets-more").hidden };
out.push({ one: one, three: three, editing: editing });
''')[0]
        self.assertFalse(data["one"]["hidden"], "已选 1 场时要在清单末尾给空位")
        self.assertTrue(data["three"]["hidden"], "已选满 3 场时空位收起")
        self.assertTrue(data["editing"]["hidden"], "修改中不给空位")
        body, _ = self._board_slices()
        slot_at = body.index('id="plan-tickets-more"')
        tag_at = body.rindex("<div", 0, slot_at)
        tag = body[tag_at:body.index(">", tag_at)]
        self.assertIn("在左边继续勾选", body[slot_at:body.index("</div>", slot_at)])
        self.assertIn('aria-hidden="true"', tag)

    # 竖排路线图每站都同时有站名和时间，样式不再把站名截成省略号。
    def test_route_rows_carry_name_and_time_without_truncation(self):
        data = run_js(PANEL_PRELUDE + r'''
load([mk("a1", "未来活动")]);
S.busy = true; S.plan = { id: "p1", status: "running", tasks: new Map() };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "未来活动",
  status: "waiting", sign_start: "2026-11-07 09:00:00", attempts: 0 });
render();
const html = $("#route").innerHTML;
const pick = (re) => { const got = []; let m; while ((m = re.exec(html)) !== null) got.push(m[1]); return got; };
out.push({ rows: (html.match(/class="stn" data-s=/g) || []).length,
  names: pick(/class="stn-name">([^<]+)<\/span>/g), times: pick(/class="stn-time">([^<]+)<\/span>/g) });
''')[0]
        self.assertEqual(data["rows"], 5)
        self.assertEqual(len(data["names"]), 5, "每站都要有站名")
        self.assertEqual(len(data["times"]), 5, "每站都要有时间")
        for text in data["names"] + data["times"]:
            self.assertTrue(text, "站名与时间都不许是空串")
        css = (TESTS.parent / "ui" / "styles.css").read_text(encoding="utf-8")
        route_css = css[css.index(".route {"):css.index(".bb {")]
        self.assertNotIn("text-overflow", route_css, "路线图的站名与时间不再截成省略号")

    def test_open_batches_merge_under_now_and_hide_single_now_header(self):
        """D1/D2：已开放合一组 now，混选 3 组各画 1 组头；单组「现在」不画组头，单组预报名留组头，缺开放时间不归 now。"""
        data = run_js(PANEL_PRELUDE + r'''
const items = [
  mk("o1", "开放甲", { sign_start: "2026-11-06 12:00:00", act_start: "2026-11-09 09:00:00", act_end: "2026-11-09 10:00:00" }),
  mk("o2", "开放乙", { sign_start: "2026-11-06 12:30:00", act_start: "2026-11-09 11:00:00", act_end: "2026-11-09 12:00:00" }),
  mk("o3", "开放丙", { sign_start: "2026-11-06 13:00:00", act_start: "2026-11-09 13:00:00", act_end: "2026-11-09 14:00:00" }),
  mk("p1", "预报甲", { sign_start: "2026-11-07 09:00:00", act_start: "2026-11-10 09:00:00", act_end: "2026-11-10 10:00:00" }),
  mk("p2", "预报乙", { sign_start: "2026-11-07 09:00:00", act_start: "2026-11-10 11:00:00", act_end: "2026-11-10 12:00:00" }),
  mk("p3", "预报丙", { sign_start: "2026-11-07 10:00:00", act_start: "2026-11-10 13:00:00", act_end: "2026-11-10 14:00:00" }),
  mk("u1", "缺时场", { sign_start: "", act_start: "2026-11-11 09:00:00", act_end: "2026-11-11 10:00:00" }),
];
load(items);
const mixedGroups = groupSelected(S.items.slice(0, 6));
S.selected = new Set(["o1", "o2", "o3", "p1", "p2", "p3"]); paintTickets();
const mixedHtml = $("#plan-tickets").innerHTML;
S.selected = new Set(["o1", "o2", "o3"]); paintTickets();
const onlyOpenHtml = $("#plan-tickets").innerHTML;
S.selected = new Set(["p1", "p2"]); paintTickets();
const onlyPreHtml = $("#plan-tickets").innerHTML;
const unknownGroups = groupSelected([S.byId.get("u1")]);
out.push({
  mixedKeys: mixedGroups.map((g) => [g.key, g.items.length]),
  mixedBh: (mixedHtml.match(/class="bh"/g) || []).length,
  mixedNow: (mixedHtml.match(/现在/g) || []).length,
  onlyOpenBh: (onlyOpenHtml.match(/class="bh"/g) || []).length,
  onlyOpenTk: (onlyOpenHtml.match(/class="tk"/g) || []).length,
  onlyPreBh: (onlyPreHtml.match(/class="bh"/g) || []).length,
  onlyPreHtml,
  unknownKeys: unknownGroups.map((g) => g.key),
});
''')[0]
        self.assertEqual(data["mixedKeys"], [["now", 3], ["2026-11-07 09:00:00", 2], ["2026-11-07 10:00:00", 1]])
        self.assertEqual(data["mixedBh"], 3)
        self.assertEqual(data["mixedNow"], 1)
        self.assertEqual(data["onlyOpenBh"], 0, "草稿只剩「现在」一组时不画组头")
        self.assertEqual(data["onlyOpenTk"], 3, "不画组头时 3 张票面照常输出")
        self.assertEqual(data["onlyPreBh"], 1, "单组预报名保留组头")
        self.assertIn("预报名，同时提交 2 场", data["onlyPreHtml"])
        self.assertNotIn("now", data["unknownKeys"], "开放时间缺失不归进 now 组")

    def test_led_box_is_pinned_outside_board_body(self):
        """D3 结构：点阵屏 #led-box 位于 .b-head 之后、<div class="b-body"> 之前，不在滚动主体内。"""
        html = (TESTS.parent / "ui" / "index.html").read_text(encoding="utf-8")
        head_at = html.index('class="b-head"')
        led_at = html.index('id="led-box"')
        body_at = html.index('<div class="b-body">')
        self.assertLess(head_at, led_at)
        self.assertLess(led_at, body_at)
        body, _ = self._board_slices()
        self.assertNotIn('id="led-box"', body, "点阵屏不能留在可滚动的 .b-body 里")

    def test_toggle_selection_allows_removing_signed_or_missing_items(self):
        """D7：已报名或已从列表消失的场次点 × 取消勾选能移除；勾选已报名仍被拒绝。"""
        data = run_js(PANEL_PRELUDE + r'''
load([
  mk("a1", "刚报上的场", { sign_start: "2026-11-06 13:00:00" }),
  mk("a2", "已报老场", { signed: true, sign_start: "2026-11-06 13:00:00" }),
]);
S.selected = new Set(["a1", "gone-id"]);
S.byId.get("a1").signed = true;
render();
toggleSelection("a1", false);
const afterSignedRemove = Array.from(S.selected);
toggleSelection("gone-id", false);
const afterMissingRemove = Array.from(S.selected);
toggleSelection("a2", true);
const afterSelectSigned = Array.from(S.selected);
out.push({ afterSignedRemove, afterMissingRemove, afterSelectSigned });
''')[0]
        self.assertNotIn("a1", data["afterSignedRemove"], "已报名场次取消勾选必须能移掉")
        self.assertEqual(data["afterMissingRemove"], [], "列表里已消失的 id 取消勾选也要能移掉")
        self.assertEqual(data["afterSelectSigned"], [], "勾选已报名场次照旧被拒绝")


class AppendedTaskMergeTests(unittest.TestCase):
    """同一计划的 plan 事件多带一场新任务时，合并与列表标签照常。"""

    def test_appended_task_is_merged_drawn_and_updated(self):
        data = run_js(FLOW_PRELUDE + r'''
load([mk("a1", "活动甲"),
      mk("a2", "活动乙", { sign_start: "2026-11-08 09:00:00",
                           sign_end: "2026-11-09 09:00:00" })]);
S.busy = true;
const first = { task_id: "t1", activity_id: "a1", name: "活动甲", status: "waiting",
  signup_mode: "pre_register", sign_start: "2026-11-07 09:00:00" };
const added = { task_id: "t2", activity_id: "a2", name: "活动乙", status: "waiting",
  signup_mode: "pre_register", sign_start: "2026-11-08 09:00:00" };
window.onBackend.plan({ plan_id: "p1", plan_generation: 1, status: "running",
  tasks: [first] });
const before = { tasks: Array.from(S.plan.tasks.keys()), busy: S.busy,
  resultOpen: S.resultOpen === true };
window.onBackend.plan({ plan_id: "p1", plan_generation: 1, status: "running",
  tasks: [first, added] });
const after = { tasks: Array.from(S.plan.tasks.keys()), busy: S.busy,
  resultOpen: S.resultOpen === true, column: $("#plan-tasks").textContent,
  rows: $("#rows").innerHTML,
  label: taskDisplayLabel(S.plan.tasks.get("t2")),
  label1: taskDisplayLabel(S.plan.tasks.get("t1")),
  armed: armedTaskByActivity("a2") };
window.onBackend.task({ plan_id: "p1", plan_generation: 1, task_id: "t2",
  activity_id: "a2", name: "活动乙", status: "submitting",
  signup_mode: "pre_register", sign_start: "2026-11-08 09:00:00" });
const updated = { status: S.plan.tasks.get("t2").status,
  column: $("#plan-tasks").textContent,
  label: taskDisplayLabel(S.plan.tasks.get("t2")),
  armed: armedTaskByActivity("a2") ? armedTaskByActivity("a2").status : null };
out.push({ before, after, updated });
''')[0]
        self.assertEqual(data["before"]["tasks"], ["t1"])
        self.assertEqual(data["after"]["tasks"], ["t1", "t2"],
                         "同一计划的 plan 事件必须合并新出现的任务")
        self.assertTrue(data["after"]["busy"], "追加不改变忙态")
        self.assertFalse(data["after"]["resultOpen"], "追加不打开结果页")
        self.assertIn("活动甲", data["after"]["column"], "计划栏照常画原有场次")
        self.assertIn("活动乙", data["after"]["column"], "计划栏要画出追加场")
        self.assertIn('data-id="a2"', data["after"]["rows"], "列表要画出追加场的行")
        self.assertEqual(data["after"]["label"], "等待开放", "追加场和其他场次一样等开放")
        self.assertEqual(data["after"]["label"], data["after"]["label1"])
        self.assertIsNone(data["after"]["armed"], "等开放时列表不冒充正在提交")
        self.assertEqual(data["updated"]["status"], "submitting", "后续 task 事件照常更新它")
        self.assertIn("活动乙", data["updated"]["column"])
        self.assertEqual(data["updated"]["armed"], "submitting", "列表行跟着任务状态走")
        self.assertEqual(data["updated"]["label"], "等待开放", "开放前仍是等开放")


class RuleAutoJoinUiTests(unittest.TestCase):
    """规则加入的场次、规则已选一块、加进计划与后端计时刷新。"""

    def test_rule_task_gets_tag_and_remove_label(self):
        res = run_js(r"""
setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
S.busy = true; S.stopping = false;
S.plan = { id: "p1", status: "running", tasks: new Map(), source: "rule", gen: 1 };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "规则场", status: "waiting",
  attempts: 0, sign_start: "2026-11-06 14:05:00", signup_mode: "pre_register", origin: "rule" });
S.plan.tasks.set("t2", { task_id: "t2", activity_id: "a2", name: "用户场", status: "waiting",
  attempts: 0, sign_start: "2026-11-06 14:05:00", signup_mode: "pre_register", origin: "" });
S.items = [normalize({ id: "a1", name: "规则场", type: "实践学习", place: "x", signed: false,
  checkin_required: false, checkout_required: false,
  sign_start: "2026-11-06 14:05:00", sign_end: "2026-11-06 20:00:00",
  act_start: "2026-11-06 15:00:00", act_end: "2026-11-06 17:00:00" })];
S.byId = new Map(S.items.map((it) => [String(it.id), it]));
paintPlan();
out.push({ html: document.querySelector("#plan-tasks").innerHTML });
""")
        html = res[0]["html"]
        self.assertIn("规则加入 · 实践学习", html, "规则场次要带来源小标签")
        self.assertIn("撤掉这场", html, "规则场次等待中的取消按钮写「撤掉这场」")
        self.assertIn("取消这一场", html, "用户自己的场次保持原文字")

    def test_picked_block_lists_rows_and_unpick(self):
        res = run_js(r"""
S.autoJoin.picked = [{ id: "a1", name: "规则场", type: "实践学习",
  open_text: "11-06 14:05", enter_text: "13:55" }];
paintPlan();
const shown = !document.querySelector("#aj-picked").hidden;
const html = document.querySelector("#aj-picked").innerHTML;
S.autoJoin.picked = [];
paintPlan();
out.push({ shown, html, hidden: document.querySelector("#aj-picked").hidden });
""")
        row = res[0]
        self.assertTrue(row["shown"], "有规则已选时显示一块")
        self.assertIn("规则已选 1 场", row["html"])
        self.assertIn("11-06 14:05", row["html"])
        self.assertIn("13:55 进计划", row["html"])
        self.assertIn('data-act="aj-unpick"', row["html"], "每行要有「撤掉」")
        self.assertTrue(row["hidden"], "没有规则已选时隐藏")

    def test_append_button_only_for_non_conflicting_rows(self):
        res = run_js(r"""
setBusinessNow(Date.UTC(2026, 10, 6, 6, 0, 0));
const mk = (id, name, start, end) => normalize({ id: id, name: name, type: "实践学习",
  place: "x", signed: false, checkin_required: false, checkout_required: false,
  sign_start: "2026-11-06 09:00:00", sign_end: "2026-11-06 20:00:00",
  act_start: start, act_end: end });
const a1 = mk("a1", "计划场", "2026-11-06 10:00:00", "2026-11-06 12:00:00");
const a2 = mk("a2", "撞时场", "2026-11-06 11:00:00", "2026-11-06 13:00:00");
const a3 = mk("a3", "可加场", "2026-11-06 14:00:00", "2026-11-06 16:00:00");
S.items = [a1, a2, a3]; S.byId = new Map(S.items.map((it) => [String(it.id), it]));
S.selected = new Set(); S.busy = true; S.stopping = false;
S.plan = { id: "p1", status: "running", tasks: new Map(), source: "" };
S.plan.tasks.set("t1", { task_id: "t1", activity_id: "a1", name: "计划场",
  status: "waiting", sign_start: "2026-11-06 09:00:00" });
out.push({ inPlan: buildCardHtml(a1), clash: buildCardHtml(a2), ok: buildCardHtml(a3) });
""")
        row = res[0]
        self.assertNotIn("data-append-plan", row["inPlan"], "已在计划里的行不给按钮")
        self.assertNotIn("与计划里的", row["inPlan"], "不能把计划里的自己算成重叠")
        self.assertIn("与计划里的「计划场」时间重叠", row["clash"], "重叠行写黄字")
        self.assertNotIn("data-append-plan", row["clash"], "重叠行不给按钮")
        self.assertIn('data-append-plan="a3"', row["ok"], "不冲突的行给「加进计划」")
        self.assertIn("加进计划", row["ok"])

    def test_rule_plan_keeps_draft_and_editing(self):
        res = run_js(r"""
S.selected = new Set(["x1"]);
S.editing = { ids: ["x1"], doneN: 0 };
S.plan = { id: null, status: "idle", tasks: new Map(), source: "" };
handlePlan({ plan_id: "r1", status: "running", source: "rule", plan_generation: 1,
  tasks: [{ task_id: "t1", activity_id: "a1", name: "规则场", status: "waiting",
    signup_mode: "pre_register" }] });
const keptEditing = !!S.editing;
const keptDraft = S.selected.has("x1");
const logged = S.recentLogs.join("|");
handlePlanDone({ plan_id: "r1", status: "completed", plan_generation: 2,
  tasks: [{ task_id: "t1", activity_id: "a1", name: "规则场", status: "success",
    signup_mode: "pre_register" }] });
const stillEditing = !!S.editing;
finishResult();
out.push({ keptEditing, keptDraft, logged, stillEditing, afterFinish: S.selected.has("x1") });
""")
        row = res[0]
        self.assertTrue(row["keptEditing"], "规则计划不清用户的修改流程")
        self.assertTrue(row["keptDraft"], "规则计划不清用户草稿里的勾选")
        self.assertIn("按规则开始了报名计划", row["logged"], "运行记录写一句按规则开始")
        self.assertTrue(row["stillEditing"], "规则计划结束也不结束用户的修改")
        self.assertTrue(row["afterFinish"], "规则计划结果页「完成」不清草稿勾选")

    def test_backend_round_failure_keeps_list_and_selection(self):
        res = run_js(r"""
const item = normalize({ id: "a1", name: "活动甲", type: "实践学习", place: "x", signed: false,
  checkin_required: false, checkout_required: false,
  sign_start: "2026-11-06 09:00:00", sign_end: "2026-11-06 20:00:00",
  act_start: "2026-11-06 10:00:00", act_end: "2026-11-06 12:00:00" });
S.items = [item]; S.byId = new Map([["a1", item]]); S.selected = new Set(["a1"]);
S.listState = "ready"; S.listError = ""; autoRefreshState.fails = 0;
window.onBackend.activities({ ok: false, text: "断了", request_id: "" });
out.push({ items: S.items.length, selected: S.selected.size,
  fails: autoRefreshState.fails, state: S.listState, error: S.listError });
""")
        row = res[0]
        self.assertEqual(row["items"], 1, "后端计时轮失败不清列表")
        self.assertEqual(row["selected"], 1, "后端计时轮失败不清勾选")
        self.assertEqual(row["fails"], 1, "失败只累计次数")
        self.assertEqual(row["state"], "ready", "不切错误空态")
        self.assertEqual(row["error"], "", "不写列表错误")


class StartPlanCheckWaitTests(unittest.TestCase):
    """A6：后台检查中返回 checking_login 时等待重发（事件立刻唤醒/5 秒超时）、遵守 R11、切回不重复刷新。"""

    def test_checking_login_retries_on_check_event_and_adopts_plan(self):
        data = run_js(FLOW_PRELUDE + r'''
let starts = 0;
window.pywebview = { api: {
  start_plan: () => {
    starts += 1;
    if (starts === 1) return Promise.resolve({ ok: false, error: "checking_login", text: "正在检查登录态，等这次检查完成再开始" });
    return Promise.resolve({ ok: true, plan_id: "p1", plan_generation: 1 });
  },
} };
load([mk("a1", "活动甲")]); S.selected.add("a1");
startPlan(); await flush();
const waiting = { state: S.startRequest.state, btn: $("#btn-plan").textContent, title: $("#result").textContent, starts };
window.onBackend.check({ ok: true, result: "valid", hours_left: 5 });
await flush();
out.push({ waiting, after: { busy: S.busy, starts, plan: S.plan.id } });
''')[0]
        self.assertEqual(data["waiting"]["state"], "waiting_check")
        self.assertEqual(data["waiting"]["btn"], "正在确认登录状态…")
        self.assertIn("正在确认登录状态", data["waiting"]["title"])
        self.assertTrue(data["after"]["busy"])
        self.assertEqual(data["after"]["starts"], 2)
        self.assertEqual(data["after"]["plan"], "p1")

    def test_checking_login_timeout_and_r11_pending_and_pagehide(self):
        data = run_js(FLOW_PRELUDE + r'''
let timers = [];
let cleared = [];
globalThis.setTimeout = (fn) => { timers.push(fn); return timers.length; };
globalThis.clearTimeout = (id) => { cleared.push(id); };
let starts = 0;
window.pywebview = { api: {
  start_plan: () => { starts += 1; return Promise.resolve({ ok: false, error: "checking_login", text: "正在检查登录态，等这次检查完成再开始" }); },
} };
load([mk("a1", "活动甲")]); S.selected.add("a1");
startPlan(); await flush();
__advanceMono(5500);
timers.pop()();
await flush();
const timedOut = { starting: S.starting, result: $("#result").textContent, starts };
let pendingStarts = 0;
window.pywebview = { api: {
  start_plan: () => { pendingStarts += 1; return Promise.resolve({ pending: true }); },
  start_request_state: () => Promise.resolve({ state: "pending" }),
} };
startPlan(); await flush();
out.push({ timedOut, cleared: cleared.length, pending: { starts: pendingStarts, state: S.startRequest.state } });
''')[0]
        self.assertFalse(data["timedOut"]["starting"])
        self.assertIn("正在检查登录态，等这次检查完成再开始", data["timedOut"]["result"])
        self.assertEqual(data["timedOut"]["starts"], 2)
        self.assertGreater(data["cleared"], 0)
        self.assertEqual(data["pending"]["starts"], 1, "pending 只对账不重发 start_plan")
        self.assertEqual(data["pending"]["state"], "reconciling")

    def test_visibilitychange_does_not_fire_extra_refresh(self):
        src = (Path(__file__).resolve().parents[2] / "ui" / "features" / "shell" / "actions-wire.js").read_text(encoding="utf-8")
        block = src[src.index('document.addEventListener("visibilitychange"'):]
        block = block[:block.index("setInterval(")]
        self.assertNotIn("refresh(true", block)
        self.assertIn("autoRefreshTick()", block)



class AutoJoinLinkageBehaviorTests(unittest.TestCase):
    """决策 019 的 2026-12-05 修订在界面上长什么样：不选的默认、到点取消勾选、草稿一次加进去。"""

    PRELUDE = r'''
S.terms.version = "v1"; S.terms.acceptedVersion = "v1"; S.terms.declined = false; S.terms.unknown = false;
S.demo = false; S.online = true; S.editing = null; S.retryPolicy = { retry_for_s: 120, max_attempts: 0 };
S.cancel = { busyId: null };
/* 举办时间决定撞不撞：r1 与 m1 同一场次，n1 换一天 */
const mk = (id, name, start, end, actStart, actEnd) => ({ id: id, name: name, place: "地点",
  signed: false, checkin_required: false, checkout_required: false,
  sign_start: start, sign_end: end, act_start: actStart, act_end: actEnd });
S.items = [
  mk("r1", "规则场", "2026-12-05 13:50:00", "2026-12-05 18:00:00", "2026-12-05 14:00:00", "2026-12-05 16:00:00"),
  mk("m1", "我勾的场", "2026-12-05 13:50:00", "2026-12-05 18:00:00", "2026-12-05 14:00:00", "2026-12-05 16:00:00"),
  mk("n1", "不撞的场", "2026-12-06 09:00:00", "2026-12-06 18:00:00", "2026-12-09 09:00:00", "2026-12-09 11:00:00"),
  mk("p1", "已在计划的场", "2026-12-07 09:00:00", "2026-12-07 18:00:00", "2026-12-10 09:00:00", "2026-12-10 11:00:00"),
];
S.byId = new Map(S.items.map((i) => [String(i.id), i]));
const AJ = () => ({ ok: true, demo: false,
  settings: { enabled: true, types: [], skip_no_cancel: true, daily_limit: 0, min_points: 0, confirmed_at: "x" },
  missing: [], picked: [{ id: "r1", name: "规则场", enter_text: "13:50", open_text: "", type: "思想成长" }],
  notices: [], dismissedBanners: [], clashChoice: {}, ruleReplaced: {}, appendPendingId: "" });
const runPlan = () => {
  S.busy = true; S.stopping = false;
  S.plan = { id: "p1", status: "running", gen: 1, tasks: new Map(), source: "desktop" };
  S.plan.tasks.set("t1", { task_id: "t1", activity_id: "p1", name: "已在计划的场",
    status: "waiting", attempts: 0, origin: "user", sign_start: "2026-12-06 09:00:00" });
};
const flush = async () => { for (let i = 0; i < 8; i += 1) await Promise.resolve(); };
'''

    def test_layer4_states_when_the_rule_row_has_enter_time(self):
        data = run_js(self.PRELUDE + r'''
S.autoJoin = AJ();
S.selected = new Set(["m1"]);
const html = ruleLayer4Html(S.byId.get("m1"));
out.push({ html, plain: ruleLayer4Html(S.byId.get("n1")) });
''')[0]
        self.assertIn("不选的话，13:50 按规则报它", data["html"])
        self.assertIn('data-aj-clash="mine"', data["html"])
        self.assertEqual(data["plain"], "")

    def test_layer4_falls_back_when_enter_time_is_missing(self):
        data = run_js(self.PRELUDE + r'''
S.autoJoin = AJ();
S.autoJoin.picked[0].enter_text = "";
S.selected = new Set(["m1"]);
out.push(ruleLayer4Html(S.byId.get("m1")));
''')[0]
        self.assertIn("不选的话，到点按规则报它", data)

    def test_rule_arrival_unpicks_the_clashing_draft_and_marks_the_card(self):
        data = run_js(self.PRELUDE + r'''
S.autoJoin = AJ();
S.selected = new Set(["m1", "n1"]);
runPlan(); render();
window.onBackend.plan({ plan_id: "p1", status: "running", source: "rule",
  tasks: [{ task_id: "t2", activity_id: "r1", name: "规则场", status: "waiting",
            origin: "rule", sign_start: "2026-12-05 13:50:00" }] });
render();
out.push({ selected: Array.from(S.selected).sort(),
  replaced: S.autoJoin.ruleReplaced,
  logs: S.recentLogs.join("|"),
  card: ruleLayer4Html(S.byId.get("m1")) });
''')[0]
        self.assertEqual(data["selected"], ["n1"], "撞时间的那张被规则场次顶掉，不撞的照留")
        self.assertEqual(data["replaced"]["m1"]["name"], "规则场")
        self.assertIn("你勾的「我勾的场」和规则加入的「规则场」撞时间，已取消勾选", data["logs"])
        self.assertIn("已按规则报「规则场」", data["card"])

    def test_restore_snapshot_does_not_change_the_draft(self):
        data = run_js(self.PRELUDE + r'''
S.autoJoin = AJ();
S.selected = new Set(["m1"]);
S.plan = { id: "p1", status: "idle", gen: 0, tasks: new Map() };
handlePlan({ plan_id: "p1", status: "running", source: "rule",
  tasks: [{ task_id: "t2", activity_id: "r1", name: "规则场", status: "waiting", origin: "rule" }] },
  { restore: true });
out.push({ selected: Array.from(S.selected), replaced: S.autoJoin.ruleReplaced });
''')[0]
        self.assertEqual(data["selected"], ["m1"])
        self.assertEqual(data["replaced"], {}, "恢复回放只显示，不动当前草稿")

    def test_pending_append_stays_disabled_after_a_state_push(self):
        data = run_js(self.PRELUDE + r'''
let release = null;
window.pywebview = { api: { append_many_to_plan: () => new Promise((done) => { release = done; }) } };
S.autoJoin = AJ();
S.selected = new Set(["n1"]);
runPlan(); render();
appendManyToPlan();
const pending = $("#run-draft").innerHTML;
window.onBackend.auto_join({ state: AJ() });
out.push({ pending: pending, afterPush: $("#run-draft").innerHTML,
  pendingId: String((S.autoJoin || {}).appendManyPending || "") });
''')[0]
        self.assertIn("正在加入…", data["pending"])
        self.assertIn("正在加入…", data["afterPush"], "后端状态推送不能把在途按钮的字换回")
        self.assertIn("disabled", data["afterPush"], "后端状态推送不能把在途按钮重新点亮")
        self.assertEqual(data["pendingId"], "1")

    def test_single_append_is_single_flight_and_resets(self):
        data = run_js(self.PRELUDE + r'''
let release = null;
const calls = [];
window.pywebview = { api: { append_to_plan: (id) => {
  calls.push(id);
  return new Promise((done) => { release = done; });
} } };
S.autoJoin = AJ();
runPlan(); render();
const first = appendToPlan("m1");
const pendingId = String(S.autoJoin.appendPendingId || "");
const second = await appendToPlan("n1");
out.push({ pendingId: pendingId, second: second, calls: calls.slice() });
release({ ok: true, state: Object.assign(AJ(), { today: 3 }) });
await first;
await flush();
out.push({ afterId: String(S.autoJoin.appendPendingId || ""), today: S.autoJoin.today });
window.pywebview = { api: { append_to_plan: () => Promise.reject(new Error("网断了")) } };
appendToPlan("m1");
await flush();
out.push({ failedId: String(S.autoJoin.appendPendingId || "") });
''')
        flight, ok, failed = data
        self.assertEqual(flight["pendingId"], "m1")
        self.assertIsNone(flight["second"], "在途时第二次调用直接返回 null，不再发请求")
        self.assertEqual(flight["calls"], ["m1"], "同一时刻只发一个追加请求")
        self.assertEqual(ok["afterId"], "", "成功后清掉在途标记")
        self.assertEqual(ok["today"], 3, "后端状态照常合并")
        self.assertEqual(failed["failedId"], "", "失败后也清掉在途标记")

    def test_clash_question_survives_a_state_push(self):
        data = run_js(self.PRELUDE + r'''
S.autoJoin = AJ();
S.selected = new Set();
S.autoJoin.clashAskId = "m1";
const before = buildCardHtml(S.byId.get("m1"));
window.onBackend.auto_join({ state: AJ() });
out.push({ before: before, after: buildCardHtml(S.byId.get("m1")),
  askId: String(S.autoJoin.clashAskId || "") });
''')[0]
        self.assertIn("撞时间，报哪个", data["before"])
        self.assertIn("撞时间，报哪个", data["after"], "后端推送状态不能把撞时间提问收起")
        self.assertEqual(data["askId"], "m1")

    def test_skipped_reason_survives_a_state_push(self):
        data = run_js(self.PRELUDE + r'''
window.pywebview = { api: { append_many_to_plan: () => Promise.resolve(
  { ok: true, added: [], skipped: [{ id: "m1", text: "已经进过计划了" }] }) } };
S.autoJoin = AJ();
S.selected = new Set(["m1"]);
runPlan(); render();
appendManyToPlan();
await flush();
const afterAdd = $("#run-draft").innerHTML;
window.onBackend.auto_join({ state: AJ() });
out.push({ afterAdd: afterAdd, afterPush: $("#run-draft").innerHTML });
''')[0]
        self.assertIn("已经进过计划了", data["afterAdd"])
        self.assertIn("已经进过计划了", data["afterPush"], "后端状态推送不能把草稿里的原因清掉")

    def test_rule_arrival_does_not_treat_its_own_activity_as_a_clash(self):
        data = run_js(self.PRELUDE + r'''
S.autoJoin = AJ();
S.selected = new Set(["r1", "m1"]);
runPlan(); render();
window.onBackend.plan({ plan_id: "p1", status: "running", source: "rule",
  tasks: [{ task_id: "t2", activity_id: "r1", name: "规则场", status: "waiting",
            origin: "rule", sign_start: "2026-12-05 13:50:00" }] });
render();
out.push({ selected: Array.from(S.selected).sort(),
  replaced: Object.keys(S.autoJoin.ruleReplaced).sort(),
  logs: S.recentLogs.join("|"),
  ruleCard: ruleLayer4Html(S.byId.get("r1")),
  mineCard: ruleLayer4Html(S.byId.get("m1")) });
''')[0]
        self.assertEqual(data["selected"], [], "规则场次自己已经在计划里，只从草稿里移掉")
        self.assertEqual(data["replaced"], ["m1"], "只有真撞时间的那场记成被顶掉")
        self.assertNotIn("你勾的「规则场」", data["logs"], "规则场次自己不算撞时间，不写那句记录")
        self.assertIn("你勾的「我勾的场」和规则加入的「规则场」撞时间", data["logs"])
        self.assertNotIn("已按规则报", data["ruleCard"])
        self.assertIn("已按规则报「规则场」", data["mineCard"])

    def test_running_draft_shows_button_and_adds_all(self):
        data = run_js(self.PRELUDE + r'''
let asked = null;
window.pywebview = { api: { append_many_to_plan: (ids) => {
  asked = ids.slice();
  return Promise.resolve({ ok: true, added: ["n1"], skipped: [] });
} } };
S.autoJoin = AJ();
S.selected = new Set(["n1"]);
runPlan(); render();
const box = $("#run-draft");
const before = { hidden: !!box.hidden, html: box.innerHTML,
  wired: box.listeners && box.listeners.click ? box.listeners.click.length : 0 };
appendManyToPlan();
out.push(Object.assign({}, before, { asked, pendingHtml: box.innerHTML }));
await flush();
out.push({ selected: Array.from(S.selected), logs: S.recentLogs.join("|"),
  hiddenAfter: $("#run-draft").hidden });
''')
        before, after = data[0], data[1]
        self.assertFalse(before["hidden"])
        self.assertIn("你勾的 1 场 · 还没进计划", before["html"])
        self.assertIn("把勾选的 1 场加进计划", before["html"])
        self.assertIn("按正在跑的计划的尝试时长报，草稿里另设的不带过去", before["html"])
        self.assertEqual(before["wired"], 1, "草稿区的点击要在 wireRowActions 里接上")
        self.assertEqual(before["asked"], ["n1"])
        self.assertIn("正在加入…", before["pendingHtml"])
        self.assertIn("disabled", before["pendingHtml"])
        self.assertEqual(after["selected"], [])
        self.assertIn("加进计划「不撞的场」：预报名，等开放", after["logs"])
        self.assertTrue(after["hiddenAfter"], "加完就没有草稿可显示了")

    def test_running_draft_lists_only_picks_outside_the_plan(self):
        """开始计划不清勾选，已经进计划的那场不能再出现在「还没进计划」里；草稿的 × 在运行中照样能取消勾选。"""
        data = run_js(self.PRELUDE + r'''
let asked = null;
window.pywebview = { api: { append_many_to_plan: (ids) => {
  asked = ids.slice();
  return Promise.resolve({ ok: true, added: [], skipped: [] });
} } };
S.autoJoin = AJ();
S.selected = new Set(["p1", "m1"]);
runPlan(); render();
const box = $("#run-draft");
const html = box.innerHTML;
appendManyToPlan();
await flush();
const hit = (id) => ({ target: { closest: (sel) => (sel === "[data-remove]" ? { dataset: { remove: id } } : null) } });
box.listeners.click.forEach((fn) => fn(hit("m1")));
out.push({ html, asked, selected: Array.from(S.selected), hidden: $("#run-draft").hidden });
''')[0]
        self.assertIn("你勾的 1 场 · 还没进计划", data["html"])
        self.assertIn("我勾的场", data["html"])
        self.assertNotIn("已在计划的场", data["html"], "p1 已经是计划里的任务")
        self.assertEqual(data["asked"], ["m1"], "加进计划时不重复提交已在计划里的场次")
        self.assertEqual(data["selected"], ["p1"], "草稿的 × 取消 m1 的勾选，计划里的 p1 不动")
        self.assertTrue(data["hidden"])

    def test_running_draft_hides_without_selection_or_while_stopping(self):
        data = run_js(self.PRELUDE + r'''
S.autoJoin = AJ();
S.selected = new Set();
runPlan(); render();
const empty = $("#run-draft").hidden;
S.selected = new Set(["m1"]); render();
const shown = $("#run-draft").hidden;
S.stopping = true; render();
const stopping = $("#run-draft").hidden;
S.stopping = false; S.plan.status = "idle"; S.busy = false; render();
const idle = $("#run-draft").hidden;
out.push({ empty, shown, stopping, idle });
''')[0]
        self.assertTrue(data["empty"])
        self.assertFalse(data["shown"])
        self.assertTrue(data["stopping"], "停止中不再给加进计划的按钮")
        self.assertTrue(data["idle"])

    def test_running_draft_keeps_single_now_group_header(self):
        """D2/D6 其四：运行中草稿区没有上方概括行，只剩两场已开放时仍保留 1 个「现在」组头。"""
        data = run_js(self.PRELUDE + r'''
setBusinessNow(Date.UTC(2026, 11, 5, 8, 0, 0));
S.items.push(
  mk("o1", "开放甲", "2026-12-05 14:00:00", "2026-12-05 19:00:00", "2026-12-11 09:00:00", "2026-12-11 10:00:00"),
  mk("o2", "开放乙", "2026-12-05 15:00:00", "2026-12-05 19:00:00", "2026-12-11 11:00:00", "2026-12-11 12:00:00")
);
S.byId = new Map(S.items.map((i) => [String(i.id), i]));
S.autoJoin = AJ();
S.selected = new Set(["o1", "o2"]);
runPlan(); render();
const html = $("#run-draft").innerHTML;
out.push({
  bh: (html.match(/class="bh"/g) || []).length,
  now: (html.match(/现在/g) || []).length,
  html,
});
''')[0]
        self.assertEqual(data["bh"], 1, "运行中草稿只剩已开放组时仍画 1 个组头")
        self.assertEqual(data["now"], 1, "两场已开放合成一个「现在」组头")
        self.assertIn("立即报名 2 场", data["html"])


if __name__ == "__main__":
    unittest.main()
