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


if __name__ == "__main__":
    unittest.main()
