#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实数据契约回归（完全离线，不读真实数据根、不访问学校）。

样本来源：2026-10-27 对 EXE 数据根的只读查询（7 场活动）与详情接口
`/dr/api/rjyHd/getInfo/{activity_id}`。id、名称、地点已替换为脱敏占位，
只保留字段名、值类型与时间形状。

覆盖两条真实缺陷：
- 报名成功但学校列表仍为 signed=false 时的回写与门禁；
- 已报名活动占用举办时段，必须参与冲突基线。

@author Env0i
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

LOCAL = Path(__file__).resolve().parents[2]
TESTS = Path(__file__).resolve().parents[1]
for _path in (str(LOCAL), str(TESTS)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fixtures.business_clock import TestWallClock  # noqa: E402
from fixtures.api_threads import stop_auto_relogin_on_cleanup  # noqa: E402
from local.domain.schedule import schedule_rules  # noqa: E402
from local.domain.score import score_rules  # noqa: E402
from local.signup_plan import TaskSpec, parse_timestamp, validate_plan  # noqa: E402


def list_row(aid, name, sign_start, sign_end, act_start, act_end, signed=False):
    """学校列表项：真实列表的签到/签退字段全部为 null，这里也保持 null。"""
    return {
        "id": aid, "name": name, "place": "教学楼",
        "sign_start": sign_start, "sign_end": sign_end,
        "act_start": act_start, "act_end": act_end,
        "signed": signed,
        "checkin_required": None, "checkout_required": None,
    }


class SignedLagContractTests(unittest.TestCase):
    """报名成功后列表暂时为 false：不能撤销已确认成功。"""

    def _api(self):
        sys.path.insert(0, str(LOCAL))
        try:
            import app as local_app
        except Exception as exc:
            self.skipTest("无法导入 local/app.py：%s" % exc)
        finally:
            sys.path.pop(0)
        self._app = local_app
        return stop_auto_relogin_on_cleanup(self, local_app.Api(clock=TestWallClock()))

    def test_success_then_school_list_still_false(self):
        api = self._api()
        activity = list_row("act-0001", "脱敏活动甲",
                            "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                            "2026-10-28 19:00:00", "2026-10-28 20:30:00")
        api._activity_list.activities = {activity["id"]: dict(activity)}
        self.assertTrue(api._confirm_signed("act-0001", "success"))
        stale = [dict(activity, signed=False)]
        merged = api._merge_list_activities(stale)
        self.assertTrue(merged[0]["signed"])
        self.assertTrue(merged[0]["sync_pending"])
        self.assertEqual(merged[0]["signed_source"], "plan_success")

    def test_unconfirmed_never_written_as_signed(self):
        api = self._api()
        activity = list_row("act-0002", "脱敏活动乙",
                            "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                            "2026-10-28 19:00:00", "2026-10-28 20:30:00")
        api._activity_list.activities = {activity["id"]: dict(activity)}
        self.assertFalse(api._confirm_signed("act-0002", "failed"))
        self.assertFalse(api._activity_list.activities["act-0002"]["signed"])

    def test_confirmed_fact_is_written_whole(self):
        """已报名这条事实一次写全：来源、确认时刻，且刚确认时不挂「待同步」。"""
        api = self._api()
        activity = list_row("act-0003", "脱敏活动丙",
                            "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                            "2026-10-28 19:00:00", "2026-10-28 20:30:00")
        api._activity_list.activities = {activity["id"]: dict(activity)}
        self.assertTrue(api._confirm_signed("act-0003", "already_signed"))
        item = api._activity_list.activities["act-0003"]
        self.assertEqual((item["signed"], item["signed_source"], item["sync_pending"]),
                         (True, "plan_already_signed", False))
        self.assertGreater(item["signed_confirmed_at"], 0)


class SignedOccupancyContractTests(unittest.TestCase):
    """已报名活动与本次选择按举办时段判冲突。"""

    # 业务时间固定在报名窗口内（东八区 aware 时间戳）：防止机器日期轮换晚于
    # 夹具 sign_end（2026-10-27 23:59:59）而先触发截止门禁；断言的时间形状与
    # 冲突语义不变，parse_timestamp 与真实实现同源（见 local/signup_plan.py）。
    NOW = parse_timestamp("2026-10-27 12:00:00").timestamp()

    def test_seven_real_shaped_activities_keep_selection_clean(self):
        # 真实列表有 7 场；这里保留同样数量级，验证全量基线不会误报
        signed = [
            list_row("s-1", "已报名甲", "2026-10-20 09:00:00", "2026-10-21 09:00:00",
                     "2026-10-24 19:00:00", "2026-10-24 20:00:00", signed=True),
            list_row("s-2", "已报名乙", "2026-10-20 09:00:00", "2026-10-21 09:00:00",
                     "2026-10-25 09:00:00", "2026-10-25 11:00:00", signed=True),
        ]
        selected = [
            list_row("n-1", "待报丙", "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                     "2026-10-28 09:00:00", "2026-10-28 11:00:00"),
        ]
        result = validate_plan(selected, now=self.NOW, signed_activities=signed)
        self.assertTrue(result["ok"], result["errors"])

    def test_overlap_with_signed_activity_is_blocked(self):
        signed = [list_row("s-1", "已报名甲", "2026-10-20 09:00:00", "2026-10-21 09:00:00",
                           "2026-10-28 19:00:00", "2026-10-28 20:00:00", signed=True)]
        selected = [list_row("n-1", "待报丙", "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                             "2026-10-28 19:30:00", "2026-10-28 21:00:00")]
        result = validate_plan(selected, now=self.NOW, signed_activities=signed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["errors"][0]["kind"], "signed_activity_overlap")
        self.assertEqual(result["errors"][0]["signed"]["activity_id"], "s-1")

    def test_same_open_time_is_not_conflict(self):
        """报名开放时间相同只决定同批调度，不是冲突依据。"""
        signed = [list_row("s-1", "已报名甲", "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                           "2026-10-28 09:00:00", "2026-10-28 10:00:00", signed=True)]
        selected = [list_row("n-1", "待报丙", "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                             "2026-10-28 10:00:00", "2026-10-28 11:00:00")]
        result = validate_plan(selected, now=self.NOW, signed_activities=signed)
        self.assertTrue(result["ok"], "首尾相接 + 同开放时刻都不是冲突")

    def test_signed_missing_window_blocks_conservatively(self):
        signed = [list_row("s-1", "已报名甲", "2026-10-20 09:00:00", "2026-10-21 09:00:00",
                           "", "", signed=True)]
        selected = [list_row("n-1", "待报丙", "2026-10-27 09:00:00", "2026-10-27 23:59:59",
                             "2026-10-28 09:00:00", "2026-10-28 11:00:00")]
        result = validate_plan(selected, now=self.NOW, signed_activities=signed)
        self.assertFalse(result["ok"])
        self.assertEqual(result["errors"][0]["kind"], "signed_activity_time_unknown")


import grab  # noqa: E402


class AttendanceDetailContractTests(unittest.TestCase):
    """详情字段契约：需要签到 + 无需签退、需要签退、时间缺失、未知值。"""

    REQUIRED_IN_ONLY_OUT = {
        "code": 1,
        "data": {"sfxyqd": "1", "qdkssj": "2026-10-24 19:00:00",
                 "qdjssj": "2026-10-24 19:40:00",
                 "sfxyqt": "0", "qtkssj": None, "qtjssj": None},
    }
    REQUIRED_BOTH_WITH_TIMES = {
        "code": 1,
        "data": {"sfxyqd": 1, "qdkssj": "2026-10-24 18:30:00",
                 "qdjssj": "2026-10-24 19:00:00",
                 "sfxyqt": 1, "qtkssj": "2026-10-24 21:00:00",
                 "qtjssj": "2026-10-24 21:20:00"},
    }
    UNKNOWN_ALL_NULL = {
        "code": 1,
        "data": {"sfxyqd": None, "qdkssj": None, "qdjssj": None,
                 "sfxyqt": None, "qtkssj": None, "qtjssj": None},
    }

    def test_checkin_required_and_checkout_not_needed(self):
        parsed = grab.parse_attendance_detail(self.REQUIRED_IN_ONLY_OUT)
        self.assertTrue(parsed["checkin_required"])
        self.assertEqual(parsed["checkin_start"], "2026-10-24 19:00:00")
        self.assertEqual(parsed["checkin_end"], "2026-10-24 19:40:00")
        self.assertFalse(parsed["checkout_required"])
        self.assertEqual(parsed["checkout_start"], "")
        self.assertEqual(parsed["checkout_end"], "")

    def test_both_required_with_time_ranges(self):
        parsed = grab.parse_attendance_detail(self.REQUIRED_BOTH_WITH_TIMES)
        self.assertTrue(parsed["checkin_required"])
        self.assertTrue(parsed["checkout_required"])
        self.assertEqual(parsed["checkout_start"], "2026-10-24 21:00:00")
        self.assertEqual(parsed["checkout_end"], "2026-10-24 21:20:00")

    def test_flag_missing_but_time_present_implies_required(self):
        parsed = grab.parse_attendance_detail({
            "code": 1, "data": {"qdkssj": "2026-10-24 19:00:00"}})
        self.assertTrue(parsed["checkin_required"])
        self.assertIsNone(parsed["checkout_required"], "没有签退时间不能推导成需要")

    def test_all_null_stays_unknown(self):
        parsed = grab.parse_attendance_detail(self.UNKNOWN_ALL_NULL)
        self.assertIsNone(parsed["checkin_required"])
        self.assertIsNone(parsed["checkout_required"])

    def test_enrich_dedupes_by_activity_id_and_degrades_per_item(self):
        calls = []

        def fake_detail(activity_id, timeout=None):
            calls.append(activity_id)
            if activity_id == "bad":
                return None
            return {"checkin_required": True, "checkin_start": "2026-10-24 19:00:00",
                    "checkin_end": "2026-10-24 19:40:00",
                    "checkout_required": False, "checkout_start": "", "checkout_end": ""}

        rows = [
            {"id": "act-1", "checkin_required": None, "checkout_required": None},
            {"id": "act-1", "checkin_required": None, "checkout_required": None},
            {"id": "bad", "checkin_required": None, "checkout_required": None},
        ]
        with mock.patch.object(grab, "fetch_activity_detail", side_effect=fake_detail):
            grab.enrich_attendance_items(rows)
        self.assertEqual(calls, ["act-1", "bad"], "同一 id 只查一次详情")
        self.assertEqual(rows[0]["attendance_state"], "ready")
        self.assertEqual(rows[0]["attendance_source"], "detail")
        self.assertTrue(rows[0]["checkin_required"])
        self.assertEqual(rows[2]["attendance_state"], "pending")
        self.assertEqual(rows[2]["attendance_error"], "detail_unavailable")
        self.assertIsNone(rows[2]["checkin_required"], "详情失败不得猜成无需")
        self.assertIsNone(rows[2]["description"], "详情失败简介应为 None 以示未同步")
        self.assertIsNone(rows[2]["audience"])
        self.assertIsNone(rows[2]["audience_code"])

    def test_description_and_audience_mapping_handles_text_and_codes(self):
        parsed = grab.parse_attendance_detail({
            "code": 1,
            "data": {"hdms": "  活动简介\n第二行  ", "mxfw": " 示例一分部 ", "hdmxfw": "1"},
        })
        self.assertEqual(parsed["description"], "活动简介\n第二行")
        self.assertEqual(parsed["audience"], "示例一分部")
        self.assertEqual(parsed["audience_code"], 1)

    def test_description_and_audience_empty_or_invalid_shapes(self):
        parsed = grab.parse_attendance_detail({
            "code": 1,
            "data": {"hdms": 123, "mxfw": None, "hdmxfw": "-2"},
        })
        self.assertEqual(parsed["description"], "")
        self.assertEqual(parsed["audience"], "")
        self.assertIsNone(parsed["audience_code"])
        for bad_code in (True, False, 1.5, "abc", ""):
            res = grab.parse_attendance_detail({"code": 1, "data": {"hdmxfw": bad_code}})
            self.assertIsNone(res["audience_code"], f"应拒绝非法代码 {bad_code!r}")
        zero = grab.parse_attendance_detail({"code": 1, "data": {"hdms": "", "hdmxfw": 0}})
        self.assertEqual(zero["description"], "")
        self.assertEqual(zero["audience_code"], 0)


class TaskSpecSnapshotContractTests(unittest.TestCase):
    """计划快照只带判定所需字段，绝不携带凭证类键。"""

    def test_spec_has_no_credential_fields(self):
        row = list_row("act-0001", "脱敏活动甲", "2026-10-27 09:00:00",
                       "2026-10-27 23:59:59", "2026-10-28 19:00:00", "2026-10-28 20:30:00")
        payload = TaskSpec.from_activity(row, "task-01", now=TestWallClock().now()).as_dict()
        for forbidden in ("token", "cookie", "storage_state", "password", "account"):
            self.assertNotIn(forbidden, payload)



class ScoreRulesContractTests(unittest.TestCase):
    """二课纯规则：只吃映射好的数据，分数一位小数，合格口径以学校的 *Jg 为准。"""

    def test_points_accepts_school_strings_and_rejects_other_shapes(self):
        cases = [("12", 12.0), ("12.34", 12.3), (" 3 ", 3.0), ("0", 0.0), ("-1.0", -1.0),
                 ("", None), (None, None), (True, None), ("abc", None), ("1e999", None)]
        for value, want in cases:
            with self.subTest(value=value):
                self.assertEqual(score_rules.points(value), want)

    def test_report_empty_flags_mean_failed(self):
        raw = {"xn": "2026-2027", "xq": "第一学期", "zf": "71.0", "jg": None, "ljjf": "",
               "sxcz": "0", "sxczJg": None, "sjxx": "21", "sjxxJg": "合格"}
        got = score_rules.normalize_report(raw)
        self.assertEqual([row["name"] for row in got["categories"]],
                         [name for _key, name in score_rules.CATEGORIES], "八类顺序固定")
        self.assertEqual(got["term"], "2026-2027 第一学期")
        self.assertEqual(got["total"], 71.0)
        self.assertIs(got["passed"], False, "jg 为空按不合格")
        self.assertEqual(got["minus"], 0.0, "累计减分为空按 0")
        self.assertEqual(got["failed_names"],
                         [name for _key, name in score_rules.CATEGORIES if name != "实践学习"])
        by_name = {row["name"]: row for row in got["categories"]}
        self.assertIs(by_name["思想成长"]["passed"], False)
        self.assertIs(by_name["实践学习"]["passed"], True)

    def test_items_sort_by_category_then_points_and_drop_unnamed(self):
        raw = {"bonusList": [
            {"lx": "运动健康", "mc": "跑步", "sjdf": "3.0"},
            {"lx": "思想成长", "mc": "讲座", "sjdf": "1.0"},
            {"lx": "运动健康", "mc": "球赛", "sjdf": "5.0"},
            {"lx": "运动健康", "mc": "未评分", "sjdf": ""},
            {"lx": "思想成长", "mc": "  ", "sjdf": "9.0"},
            {"lx": "别的类型", "mc": "杂项", "sjdf": "2.0"},
        ], "minusList": [{"lx": "实践学习", "mc": "迟到", "sjdf": "-1.0"}]}
        got = score_rules.normalize_items(raw)
        self.assertEqual([row["name"] for row in got["bonus"]],
                         ["讲座", "球赛", "跑步", "未评分", "杂项"],
                         "先按八类顺序、同类型按分值从高到低；认不出的类型排最后")
        self.assertEqual(got["bonus"][3]["points"], None)
        self.assertEqual(got["minus"], [{"type": "实践学习", "name": "迟到", "points": -1.0}])
        self.assertEqual(score_rules.normalize_items({"bonus": [], "minus": []}),
                         {"bonus": [], "minus": []}, "domain 也认归一化后的键名")

    def test_my_activities_pending_comes_from_ids_not_scores(self):
        rows = [
            {"id": "a", "hdmc": "旧的", "hdlx": "实践学习",
             "hdkssj": "2026-11-02 19:00:00", "sjdf": "0"},
            {"id": "b", "hdmc": "新的", "hdlx": "思想成长",
             "hdkssj": "2026-11-27 18:30:00", "sjdf": "2"},
            {"id": "c", "hdmc": "待认定", "hdlx": "就业创业",
             "hdkssj": "2026-11-08 12:00:00", "sjdf": None},
            {"id": "d", "hdmc": "", "hdkssj": "2026-11-09 09:00:00", "sjdf": "1"},
        ]
        got = score_rules.normalize_my_activities(rows, pending_ids=["c"])
        self.assertEqual([row["name"] for row in got], ["新的", "待认定", "旧的"], "按举办时间从近到远")
        by_name = {row["name"]: row for row in got}
        self.assertEqual(by_name["旧的"]["points"], 0.0, "「0」是真实的 0 分")
        self.assertIsNone(by_name["待认定"]["points"], "只有在待认定 id 里才是还没认定")
        self.assertEqual(by_name["新的"]["date"], "11-27")
        self.assertEqual(score_rules.normalize_my_activities([{"id": "x", "hdmc": "坏日期",
                                                             "hdkssj": "???", "sjdf": "1"}])[0]["date"], "")

    def test_pick_term_prefers_wanted_then_current_then_first(self):
        terms = [{"year": "2026-2027", "term_name": "第一学期", "current": False},
                 {"year": "2025-2026", "term_name": "第二学期", "current": True},
                 {"year": "2025-2026", "term_name": "第一学期", "current": False}]
        self.assertEqual(score_rules.pick_term(terms, "2025-2026 第一学期"),
                         ("2025-2026", "第一学期"), "指定学期优先")
        self.assertEqual(score_rules.pick_term(terms), ("2025-2026", "第二学期"), "没指定就取当前学期")
        no_current = [dict(row, current=False) for row in terms]
        self.assertEqual(score_rules.pick_term(no_current, "没有这个学期"),
                         ("2026-2027", "第一学期"), "都没标记就取第一个")
        self.assertIsNone(score_rules.pick_term([]), "空列表没有学期可选")
        self.assertIsNone(score_rules.pick_term([{"year": "", "term_name": "第一学期"}]),
                          "缺 year 的行跳过")


class ScheduleRulesContractTests(unittest.TestCase):
    """课表纯规则（决策 023）：节次左闭右开、隔得近的节连成一段、教室与教师的写法。"""

    def _sample(self):
        import json
        path = Path(__file__).resolve().parents[3] / "contracts" / "school-api" / "schedule-week.json"
        cases = {case["case"]: case["response"] for case in json.loads(path.read_text(encoding="utf-8"))}
        return cases

    def test_jc_is_left_closed_right_open(self):
        cases = [("7-11", (7, 10)), ("1-3", (1, 2)), (" 9 - 11 ", (9, 10)), ("1-2", (1, 1)),
                 ("11-12", None), ("3-3", None), ("0-2", None), ("x", None), (None, None)]
        for value, want in cases:
            with self.subTest(value=value):
                self.assertEqual(schedule_rules.parse_jc(value), want)

    def test_spans_join_short_breaks_but_not_lunch_or_dinner(self):
        cases = [((1, 4), [[500, 720]]), ((4, 5), [[675, 720], [840, 885]]),
                 ((7, 10), [[960, 1060], [1110, 1210]]), ((9, 9), [[1110, 1155]])]
        for (first, last), want in cases:
            with self.subTest(first=first, last=last):
                self.assertEqual(schedule_rules.class_spans(first, last), want)

    def test_room_and_teacher_text(self):
        rooms = [("示例工程学院教学A101", "教学A101"), ("教学B203", "教学B203"),
                 ("体育学院", "体育学院"), ("", "")]
        for value, want in rooms:
            with self.subTest(room=value):
                self.assertEqual(schedule_rules.room_text(value), want)
        teachers = [("王小明", "王老师"), ("欧阳某某,李某、*", "欧阳老师、李老师"), ("王**", "王老师"),
                    ("<已遮>", ""), ("某老师", ""), ("Tom", ""), ("", ""), ("王一 / 王二", "王老师")]
        for value, want in teachers:
            with self.subTest(teacher=value):
                self.assertEqual(schedule_rules.teacher_text(value), want)

    def test_contract_sample_normalizes_and_drops_bad_rows(self):
        raw = dict(self._sample()["schedule_week"])
        raw["list"] = raw["list"] + [{"kcmc": "", "xq": 1, "jc": "1-3"}, {"kcmc": "坏", "xq": 9, "jc": "1-3"},
                                     {"kcmc": "坏", "xq": "2", "jc": "12-13"}, "x"]
        got = schedule_rules.normalize_week(raw)
        self.assertEqual(got["term"], "2026-2027-1")
        self.assertEqual(got["week"], 15)
        self.assertEqual([(c["name"], c["day"], c["first"], c["last"]) for c in got["classes"]],
                         [("示例课程A", 1, 1, 2), ("示例课程B", 4, 7, 10)])
        self.assertNotIn("jsxm", got["classes"][0], "教师全名不出这一层")
        self.assertEqual(schedule_rules.normalize_week(self._sample()["schedule_week_empty"])["classes"], [])
        for bad in (None, [], {"week": 0, "list": []}, {"week": 23, "list": []}, {"week": True, "list": []},
                    {"week": 3, "list": None}):
            with self.subTest(bad=bad):
                self.assertIsNone(schedule_rules.normalize_week(bad))

    def test_week_and_date_follow_the_anchor(self):
        import datetime as dt
        monday = dt.date(2026, 12, 14)
        self.assertEqual(schedule_rules.week_of(15, monday, dt.date(2026, 12, 20)), 15)
        self.assertEqual(schedule_rules.week_of(15, monday, dt.date(2026, 12, 21)), 16)
        self.assertEqual(schedule_rules.week_of(15, monday, dt.date(2026, 9, 7)), 1)
        self.assertIsNone(schedule_rules.week_of(15, monday, dt.date(2027, 2, 15)), "推到 22 周以外当不知道")
        self.assertEqual(schedule_rules.week_monday(15, monday, 16), dt.date(2026, 12, 21))

    def test_overlap_counts_only_minutes_inside_class(self):
        spans = schedule_rules.class_spans(7, 10)
        cases = [((1191, 1251), 19), ((1065, 1105), 0), ((900, 1300), 200), ((1060, 1110), 0)]
        for (start, end), want in cases:
            with self.subTest(start=start, end=end):
                self.assertEqual(schedule_rules.overlap_minutes(spans, start, end), want)

    def test_merge_drops_old_weeks_on_owner_or_term_change(self):
        week = {"term": "2026-2027-1", "week": 15, "classes": []}
        old = schedule_rules.merge_record({}, "a", {"14": dict(week, week=14)}, (14, "2026-12-07"), "t1")
        same = schedule_rules.merge_record(old, "a", {"15": week}, (15, "2026-12-14"), "t2")
        self.assertEqual(sorted(same["weeks"]), ["14", "15"])
        self.assertEqual(same["anchor"], {"week": 15, "monday": "2026-12-14"})
        other = schedule_rules.merge_record(old, "b", {"15": week}, (15, "2026-12-14"), "t2")
        self.assertEqual(sorted(other["weeks"]), ["15"], "换了人不留上一个人的课")
        next_term = schedule_rules.merge_record(old, "a", {"1": dict(week, term="2026-2027-2", week=1)},
                                                (1, "2027-03-01"), "t3")
        self.assertEqual(sorted(next_term["weeks"]), ["1"], "换了学期不留旧学期的课")

    def test_record_view_dates_classes_and_skips_broken_items(self):
        import datetime as dt
        record = {"owner": "a", "term": "", "anchor": {"week": 15, "monday": "2026-12-14"},
                  "weeks": {"16": {"fetched_at": "t", "classes": [
                      {"name": "数据库实验", "day": 4, "first": 7, "last": 10, "room": "", "teacher": ""},
                      {"name": "坏", "day": 4, "first": 9, "last": 99}, "x"]}}}
        view = schedule_rules.record_view(record, dt.date(2026, 12, 16))
        self.assertEqual(view["current_week"], 15)
        week = view["weeks"]["16"]
        self.assertEqual(week["monday"], "2026-12-21")
        self.assertEqual([c["name"] for c in week["days"]["2026-12-24"]], ["数据库实验"])
        self.assertEqual((week["days"]["2026-12-24"][0]["start"], week["days"]["2026-12-24"][0]["end"]),
                         ("16:00", "20:10"))
        broken = schedule_rules.record_view({"anchor": {"week": "x"}}, None)
        self.assertEqual((broken["weeks"], broken["current_week"]), ({}, None))

    def test_merge_record_guards_owner_term_calendar_and_week_keys(self):
        week14 = {"term": "2026-2027-1", "week": 14, "classes": []}
        old = schedule_rules.merge_record({}, "a", {"14": week14}, (14, "2026-12-07"), "t1")
        other_no_term = schedule_rules.merge_record(
            old, "b", {"15": {"term": "", "week": 15, "classes": []}}, (15, "2026-12-14"), "t2")
        self.assertEqual((other_no_term["term"], sorted(other_no_term["weeks"])), ("", ["15"]))
        multi = schedule_rules.merge_record(
            old, "a", {"15": {"term": "2026-2027-1", "week": 15, "classes": []},
                       "16": {"term": "2026-2027-2", "week": 16, "classes": []}},
            (15, "2026-12-14"), "t2")
        self.assertEqual((multi["term"], sorted(multi["weeks"])), ("", ["15", "16"]))
        shifted = schedule_rules.merge_record(
            old, "a", {"15": {"term": "2026-2027-1", "week": 15, "classes": []}},
            (15, "2026-12-21"), "t2")
        self.assertEqual(sorted(shifted["weeks"]), ["15"], "第 1 周周一变了不保留旧周")
        bad_anchor = schedule_rules.merge_record(
            {"owner": "a", "term": "2026-2027-1", "anchor": {"week": "x", "monday": "bad"},
             "weeks": {"14": {"fetched_at": "t1", "classes": []}}},
            "a", {"15": {"term": "", "week": 15, "classes": []}}, (15, "2026-12-14"), "t2")
        self.assertEqual((bad_anchor["term"], sorted(bad_anchor["weeks"])), ("2026-2027-1", ["15"]))
        dirty_old = {"owner": "a", "term": "2026-2027-1", "anchor": {"week": 14, "monday": "2026-12-07"},
                     "weeks": {"01": {"fetched_at": "t1", "classes": []},
                               "0": {"fetched_at": "t1", "classes": []},
                               "23": {"fetched_at": "t1", "classes": []},
                               "١": {"fetched_at": "t1", "classes": []}}}
        cleaned = schedule_rules.merge_record(
            dirty_old, "a", {"02": {"term": "", "week": 2, "classes": []},
                             "24": {"term": "", "week": 24, "classes": []},
                             "٢": {"term": "", "week": 2, "classes": []}},
            (15, "2026-12-14"), "t2")
        self.assertEqual(sorted(cleaned["weeks"]), ["1", "2"])

    def test_record_view_handles_malformed_records_non_monday_and_overflow(self):
        import datetime as dt
        cls = {"name": "数学", "day": 1, "first": 1, "last": 2, "room": "", "teacher": ""}
        for bad in ({"anchor": ["bad"], "weeks": {"1": {"classes": [cls]}}},
                    {"anchor": {"week": 0, "monday": "2026-12-14"}, "weeks": {"1": {"classes": [cls]}}},
                    {"anchor": {"week": 23, "monday": "2026-12-14"}, "weeks": {"1": {"classes": [cls]}}},
                    {"anchor": {"week": True, "monday": "2026-12-14"}, "weeks": {"1": {"classes": [cls]}}}):
            with self.subTest(bad=bad):
                got = schedule_rules.record_view(bad, dt.date(2026, 12, 16))
                self.assertEqual((got["weeks"], got["current_week"]), ({}, None))
        bad_weeks = schedule_rules.record_view(
            {"anchor": {"week": 15, "monday": "2026-12-16"}, "weeks": ["not-dict"]},
            dt.date(2026, 12, 16))
        self.assertEqual((bad_weeks["weeks"], bad_weeks["current_week"]), ({}, 15))
        non_monday = schedule_rules.record_view(
            {"anchor": {"week": 15, "monday": "2026-12-16"},
             "weeks": {"15": {"fetched_at": "t", "classes": [cls]},
                       "bad": {"classes": [cls]}, "0": {"classes": [cls]},
                       "23": {"classes": [cls]}, "١": {"classes": [cls]}}},
            dt.date(2026, 12, 16))
        self.assertEqual(sorted(non_monday["weeks"]), ["15"])
        self.assertEqual(non_monday["weeks"]["15"]["monday"], "2026-12-14")
        self.assertIn("2026-12-14", non_monday["weeks"]["15"]["days"])
        near_max = schedule_rules.record_view(
            {"anchor": {"week": 1, "monday": "9999-12-27"},
             "weeks": {"1": {"fetched_at": "t", "classes": [
                           {"name": "周一", "day": 1, "first": 1, "last": 2, "room": "", "teacher": ""},
                           {"name": "周六越界", "day": 6, "first": 1, "last": 2, "room": "", "teacher": ""}]},
                       "2": {"fetched_at": "t", "classes": [cls]}}},
            dt.date(9999, 12, 27))
        self.assertEqual(sorted(near_max["weeks"]), ["1"])
        self.assertEqual(list(near_max["weeks"]["1"]["days"]), ["9999-12-27"])


if __name__ == "__main__":
    unittest.main()
