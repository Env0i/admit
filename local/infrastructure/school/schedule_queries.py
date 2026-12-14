# -*- coding: utf-8 -*-
"""学校课表服务的只读查询（决策 023）：一次 GET 查本人某一周。

地址整条由调用方给（site_target.TIMETABLE_URL，环境变量 / config.json / 构建内置），
本模块不含任何真实地址。请求只带学号与周次两个参数和 Accept 头，不带登录凭据、
Cookie 或 Referer。open_fn 由 grab 注入（不走系统代理的 opener），本模块不读文件、
不打印、不读墙钟；非 200、401、回包不是 JSON 都抛 ScheduleUnavailable，不重试。

@author Env0i
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

TIMEOUT_S = 15.0
MAX_BODY_BYTES = 512 * 1024


class ScheduleUnavailable(Exception):
    """课表服务这会儿查不到；只带原因类别，不带学号与回包原文。"""


def week_request(url, xh, week):
    """拼出 GET 请求：?xh=…&week=…；地址自己带了查询串就接在后面。"""
    query = urllib.parse.urlencode({"xh": str(xh), "week": int(week)})
    joiner = "&" if "?" in url else "?"
    request = urllib.request.Request(url + joiner + query, method="GET")
    request.add_header("Accept", "application/json")
    return request


def fetch_week(url, xh, week, *, open_fn, timeout=TIMEOUT_S):
    """查一周；返回学校回包的 dict（由 domain 规整），查不到抛 ScheduleUnavailable。"""
    try:
        response = open_fn(week_request(url, xh, week), timeout=timeout)
    except ScheduleUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - HTTPError、超时、断网都只报类别
        raise ScheduleUnavailable(type(exc).__name__) from None
    try:
        try:
            status = getattr(response, "status", None) or response.getcode()
            if status != 200:
                raise ScheduleUnavailable("HTTP%s" % status)
            body = response.read(MAX_BODY_BYTES + 1)
        except ScheduleUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 - 读状态码或响应体失败同样只报类别
            raise ScheduleUnavailable(type(exc).__name__) from None
    finally:
        close = getattr(response, "close", None)
        if close:
            close()
    if len(body) > MAX_BODY_BYTES:
        raise ScheduleUnavailable("TooLarge")
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        raise ScheduleUnavailable("NotJson") from None
    if not isinstance(data, dict):
        raise ScheduleUnavailable("NotJson")
    return data
