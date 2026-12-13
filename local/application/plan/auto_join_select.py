# -*- coding: utf-8 -*-
"""自动加入服务的列表核对与筛选。

AutoJoinSelector 处理每轮列表：首次开关的基线、已选场次的核对与撤下、
按规则筛出新活动；进程内函数负责占用计算、阻塞原因与记录改写。
持锁期间只读写内存状态，绝不持锁调端口、做 IO 或发事件。

@author Env0i
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping

from application.plan.auto_join_context import AutoJoinContext, copy_record, fmt_mmdd_hhmm, parse_school_epoch
from application.plan.auto_join_notify import AutoJoinNotifier, make_item_notice
from domain.plan import auto_join_rules

if TYPE_CHECKING:
    from application.plan.auto_join_types import AutoJoinRuntimeFacts

TERMINAL_TASKS = {"success", "already_signed", "failed", "canceled"}


def blocked_reason(facts: dict, runtime: AutoJoinRuntimeFacts) -> str:
    if not facts["terms"]:
        return "prereq_terms"
    if not facts["credentials"]:
        return "prereq_credentials"
    if not facts["ocr"]:
        return "prereq_ocr"
    if not facts["clock"]:
        return "prereq_clock"
    if str(runtime.get("login_result") or "") != "valid":
        if not runtime.get("relogin_ready") or runtime.get("relogin_paused"):
            return "prereq_login"
    return ""


def occupied_for_items(acts: dict, snap: Mapping[str, Any] | None,
                       picked: list[dict]) -> tuple[set[str], set[str], list[dict], list[dict]]:
    """返回 (已报名 id, 计划里未终态 id, 非规则占用行, 规则已选行)。

    规则已选单独返回，不混进占用行：核对时只让排在前面、本轮保留的规则已选
    参与后面那场的冲突判断。
    """
    in_plan: set[str] = set()
    signed_ids = {aid for aid, row in acts.items() if row.get("signed")}
    rows = [dict(row) for row in acts.values() if row.get("signed")]
    for task in (snap or {}).get("tasks") or ():
        if not isinstance(task, dict) or str(task.get("status") or "") in TERMINAL_TASKS:
            continue
        aid = str(task.get("activity_id") or "")
        if aid:
            in_plan.add(aid)
            rows.append(dict(acts[aid]) if aid in acts else {
                "id": aid, "name": str(task.get("name") or aid),
                "act_start": str(task.get("act_start") or ""),
                "act_end": str(task.get("act_end") or ""),
            })
    picked_rows = [dict(acts[str(p.get("id") or "")]) for p in picked
                   if str(p.get("id") or "") in acts]
    return signed_ids, in_plan, rows, picked_rows


def apply_recheck_drops(record: dict, last_errors: dict, verdicts: list[dict],
                        acts: dict, by_id: dict, now: float) -> tuple[bool, list[dict], list[str]]:
    dropped = {v["id"]: v for v in verdicts if v["verdict"] == "drop"}
    if not dropped:
        return False, [], []
    record["picked"] = [p for p in record["picked"] if str(p.get("id") or "") not in dropped]
    notices: list[dict] = []
    logs: list[str] = []
    for aid, info in dropped.items():
        last_errors.pop(aid, None)
        item = acts.get(aid) or by_id.get(aid) or {"id": aid}
        name = str(item.get("name") or aid)
        if info["reason"] == "signed":
            logs.append("规则已选的「%s」已报名，从待选列表移除" % name)
        else:
            msg = auto_join_rules.dropped_text(name, info["reason"], info.get("detail") or "")
            notices.append(make_item_notice("dropped", aid, item, info["reason"], msg, now))
    return True, notices, logs


def apply_evaluate_result(record: dict, res: dict, cfg: dict, now: float) -> tuple[bool, list[dict]]:
    if not (res["seen_add"] or res["pick"] or res["notify"]):
        return False, []
    changed = False
    seen_set = set(record["seen"])
    for aid in res["seen_add"]:
        if aid not in seen_set:
            record["seen"].append(aid)
            seen_set.add(aid)
            changed = True
    # 与 seen 同理去重：后台线程与外部并发调用 run_once 时不得把同一场重复写进 picked
    picked_set = {str(p.get("id") or "") for p in record["picked"]}
    notices: list[dict] = []
    for item in res["pick"]:
        aid = str(item["id"])
        if aid in picked_set:
            continue
        picked_set.add(aid)
        record["picked"].append({"id": aid, "sign_start": str(item.get("sign_start") or "")})
        record["daily"]["count"] = int(record["daily"].get("count") or 0) + 1
        ep = parse_school_epoch(item.get("sign_start"))
        msg = auto_join_rules.picked_text(str(item.get("name") or aid), fmt_mmdd_hhmm(ep))
        notices.append(make_item_notice("picked", aid, item, "", msg, now))
        changed = True
    for info in res["notify"]:
        item = info["item"]
        ep = parse_school_epoch(item.get("sign_start"))
        why = auto_join_rules.reason_text(info["reason"], info.get("detail") or "", cfg)
        msg = auto_join_rules.notify_text(str(item.get("name") or item["id"]), fmt_mmdd_hhmm(ep), why)
        notices.append(make_item_notice("notify", str(item["id"]), item, info["reason"], msg, now))
        changed = True
    return changed, notices


def apply_baseline(record: dict, rows: list[dict]) -> None:
    seen_set = set(record["seen"])
    for row in rows:
        aid = str(row.get("id") or "")
        if aid and aid not in seen_set:
            record["seen"].append(aid)
            seen_set.add(aid)


class AutoJoinSelector:
    """每轮列表的核对与筛选：基线、撤下、按规则选新活动。"""

    def __init__(self, ctx: AutoJoinContext, notifier: AutoJoinNotifier) -> None:
        self.ctx: AutoJoinContext = ctx
        self.notifier: AutoJoinNotifier = notifier

    def process_pending_list(self) -> None:
        with self.ctx.lock:
            recheck_rows, eval_rows, pending_base = (
                self.ctx.mem["recheck_items"], self.ctx.mem["eval_items"], self.ctx.mem["baseline_pending"])
        if recheck_rows is None and eval_rows is None:
            return
        cfg = self.ctx.load_settings()
        demo = bool((self.ctx.ports.get("demo") or (lambda: False))())
        if pending_base and recheck_rows is not None and cfg["enabled"]:
            return self.consume_baseline(recheck_rows, eval_rows)
        acts = (self.ctx.ports.get("activities") or (lambda: {}))() or {}
        for row in eval_rows or ():
            if row.get("id"):
                acts[str(row["id"])] = dict(row)
        now = self.ctx.clock_epoch()
        if now is None:
            return
        notices_out: list[dict]
        logs_out: list[str]
        notices_out, logs_out = [], []
        if recheck_rows is not None:
            with self.ctx.lock:
                # 只清本轮认领的那份列表，避免清空处理期间新到达的列表
                if self.ctx.mem["recheck_items"] is recheck_rows:
                    self.ctx.mem["recheck_items"] = None
            self.run_recheck(recheck_rows, acts, now, notices_out, logs_out)
        if cfg["enabled"] and not demo and eval_rows is not None:
            now_m = self.ctx.now_mono()
            with self.ctx.lock:
                paused = self.ctx.is_paused_locked(now_m)
            if not paused:
                with self.ctx.lock:
                    if self.ctx.mem["eval_items"] is eval_rows:
                        self.ctx.mem["eval_items"] = None
                self.run_evaluate(eval_rows, cfg, acts, now, notices_out)
        else:
            with self.ctx.lock:
                if self.ctx.mem["eval_items"] is eval_rows:
                    self.ctx.mem["eval_items"] = None
        self.notifier.push(notices_out, logs_out)

    def consume_baseline(self, rows: list[dict], eval_rows: list[dict] | None) -> None:
        with self.ctx.lock:
            apply_baseline(self.ctx.mem["record"], rows)
            self.ctx.mem["baseline_pending"] = False
            if self.ctx.mem["recheck_items"] is rows:
                self.ctx.mem["recheck_items"] = None
            if self.ctx.mem["eval_items"] is eval_rows:
                self.ctx.mem["eval_items"] = None
        self.ctx.save_latest()

    def run_recheck(self, rows: list[dict], acts: dict, now: float,
                    notices_out: list[dict], logs_out: list[str]) -> None:
        runtime: AutoJoinRuntimeFacts = (self.ctx.ports.get("runtime_facts") or (lambda: {}))()
        with self.ctx.lock:
            picked = [dict(x) for x in self.ctx.mem["record"]["picked"]]
        if not picked:
            return
        signed_ids, _in_plan, occ, picked_rows = occupied_for_items(
            acts, runtime.get("plan_snapshot"), picked)
        by_id = {str(r["id"]): r for r in rows if r.get("id")}
        verdicts = auto_join_rules.recheck_picked(
            picked, by_id, now=now, signed_ids=signed_ids, occupied_rows=occ,
            picked_rows=picked_rows, validate=self.ctx.ports["validate"])
        with self.ctx.lock:
            changed, notices, logs = apply_recheck_drops(
                self.ctx.mem["record"], self.ctx.mem["last_errors"], verdicts, acts, by_id, now)
            if changed:
                self.notifier.record_locked(notices)
        if changed:
            self.ctx.save_latest()
            notices_out.extend(notices)
            logs_out.extend(logs)

    def run_evaluate(self, rows: list[dict], cfg: dict, acts: dict, now: float, notices_out: list[dict]) -> None:
        runtime: AutoJoinRuntimeFacts = (self.ctx.ports.get("runtime_facts") or (lambda: {}))()
        blocked = blocked_reason(self.ctx.prereq_facts(), runtime)
        with self.ctx.lock:
            rec, today_cnt = copy_record(self.ctx.mem["record"]), self.ctx.roll_daily_locked(now)
        _signed, in_plan, occ, _picked_rows = occupied_for_items(
            acts, runtime.get("plan_snapshot"), rec["picked"])
        res = auto_join_rules.evaluate(
            rows, settings=cfg, seen=rec["seen"], declined=rec["declined"],
            picked_ids=[p.get("id") for p in rec["picked"]], in_plan_ids=in_plan,
            occupied_rows=occ, picked_today=today_cnt, now=now, blocked_reason=blocked,
            validate=self.ctx.ports["validate"])
        with self.ctx.lock:
            self.ctx.roll_daily_locked(now)
            changed, notices = apply_evaluate_result(self.ctx.mem["record"], res, cfg, now)
            if changed:
                self.notifier.record_locked(notices)
        if changed:
            self.ctx.save_latest()
            notices_out.extend(notices)
