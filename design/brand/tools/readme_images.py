# -*- coding: utf-8 -*-
"""仓库首页 README 的头图与界面截图。

头图 docs/images/readme-hero.svg：程序里那块深色点阵屏，倒数 3 秒到开放，
计划里三场依次变成「报名成功」。标题用程序自带的得意黑渲染成透明 PNG 嵌进 SVG
（GitHub 用 <img> 显示 SVG，读不到网络字体）；其余文字走系统中文字体。系统开了
「减少动画」时只显示报上之后的那一帧。

截图 docs/images/main-window.png、schedule.png、score.png、auto-join.png、phone.png、og-card.png：本机回环静态服务托管
真实 local/ui，注入 pywebview 桥替身与编造的演示数据，Playwright 驱动系统 Edge
无头截图。不连外网、不读真实配置、不写临时目录路径。

用法（仓库根）：py -3.12 design/brand/tools/readme_images.py
"""
# @author Env0i
from __future__ import annotations

import argparse
import base64
from datetime import date, datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
UI_DIR = ROOT / "local" / "ui"
SITE_DIR = ROOT / "site"
OUT = ROOT / "docs" / "images"
EVIDENCE = ROOT / "design" / "evidence"
SCHOOL_TZ = timezone(timedelta(hours=8))


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# 复用已有证据脚本里的静态服务、启动快照与成绩假数据，口径与验收截图一致
C2 = _load(EVIDENCE / "2026-11-28" / "c2-polish" / "scripts" / "capture_c2.py", "capture_c2")
SC = _load(EVIDENCE / "2026-11-29" / "second-classroom" / "scripts" / "capture_score.py", "capture_score")
# 复用纯标准库的演示课表与课表规则模块，避免修改 sys.path
DEMO_DATA = _load(ROOT / "local" / "domain" / "common" / "demo_data.py", "demo_data")
SCHED_RULES = _load(ROOT / "local" / "domain" / "schedule" / "schedule_rules.py", "schedule_rules")

# ---------------------------------------------------------------- 头图

BOARD, BOARD_2, BOARD_LINE, LED_OFF = "#121513", "#1b201c", "#2c332e", "#232823"
AMBER, GREEN = "#ffb020", "#45dc8a"
ON1, ON2, ON3 = "#ecefea", "#a7afa9", "#7e8781"
CJK = "'Microsoft YaHei UI','Microsoft YaHei','PingFang SC','Noto Sans CJK SC','Source Han Sans SC',sans-serif"
LOOP_S = 9.0
# 点阵字库照 local/ui/led.js 抄用得到的几个字，点半径同为点距的 0.36
G = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11111", "00010", "00100", "00010", "00001", "10001", "01110"],
    ":": ["0", "0", "1", "0", "1", "0", "0"],
    "✓": ["0000000", "0000001", "0000011", "1000110", "1101100", "0111000", "0010000"],
}
PLAN = [("主题讲座：青年与时代", "思想成长"), ("校园开放日志愿服务", "实践学习"),
        ("简历门诊：一对一改简历", "就业创业")]


def led_cells(text: str):
    """把一串字排成点阵格：返回 [(列, 行, 是否亮)] 与总列数。"""
    cells, x = [], 0
    for i, ch in enumerate(text):
        rows = G[ch]
        for r, line in enumerate(rows):
            for c, bit in enumerate(line):
                cells.append((x + c, r, bit == "1"))
        x += len(rows[0]) + (1 if i < len(text) - 1 else 0)
    return cells, x


def dots(cells, ox: float, oy: float, pitch: float, only_on: bool) -> str:
    return "".join('<circle cx="%.1f" cy="%.1f" r="%.1f"/>' % (ox + (c + .5) * pitch, oy + (r + .5) * pitch, pitch * .36)
                   for c, r, on in cells if on or not only_on)


def frame_css(cls: str, start: float, end: float, fade: float = .08) -> str:
    """某一帧在一轮里从 start 秒亮到 end 秒，首尾各一小段淡入淡出。"""
    def pct(s: float) -> float:
        return max(0.0, min(100.0, s / LOOP_S * 100))
    a, b = pct(start), pct(end)
    keys = []
    if a > 0:
        keys += ["0%{opacity:0}", "%.2f%%{opacity:0}" % max(0, a - pct(fade))]
    keys += ["%.2f%%{opacity:1}" % a, "%.2f%%{opacity:1}" % b]
    if b < 100:
        keys += ["%.2f%%{opacity:0}" % min(100, b + pct(fade)), "100%{opacity:0}"]
    return ("@keyframes k-%s{%s}.%s{opacity:0;animation:k-%s %.1fs linear infinite}"
            % (cls, "".join(keys), cls, cls, LOOP_S))


def plan_rows(px: int, py: int, pw: int, css: list) -> str:
    """右侧计划栏：三场依次从「等待开放」变「报名成功」，照真实结果一场一场回来。"""
    out = []
    for i, (name, kind) in enumerate(PLAN):
        y = py + i * 76
        flip = 3.7 + i * .35
        css.append(frame_css("w%d" % i, 0.0, flip))
        css.append(frame_css("d%d" % i, flip, 8.6))
        out.append(
            '<rect x="%d" y="%d" width="%d" height="64" rx="9" fill="%s" stroke="%s"/>' % (px, y, pw, BOARD_2, BOARD_LINE)
            + '<text x="%d" y="%d" fill="%s" font-size="19" font-family="%s">%s</text>' % (px + 18, y + 28, ON1, CJK, name)
            + '<text x="%d" y="%d" fill="%s" font-size="15" font-family="%s">%s · 12:00 开放</text>'
            % (px + 18, y + 51, ON3, CJK, kind)
            + '<g class="w%d"><text x="%d" y="%d" text-anchor="end" fill="%s" font-size="17" font-family="%s">等待开放</text></g>'
            % (i, px + pw - 18, y + 38, ON2, CJK)
            + '<g class="d%d"><circle cx="%d" cy="%d" r="5" fill="%s"/><text x="%d" y="%d" text-anchor="end" fill="%s" '
              'font-size="17" font-weight="700" font-family="%s">报名成功</text></g>'
            % (i, px + pw - 102, y + 32, GREEN, px + pw - 18, y + 38, GREEN, CJK))
    return "".join(out)


def build_hero(title_png: bytes, title_w: int, title_h: int) -> str:
    W, H, pitch = 1200, 400, 14
    lx, ly = 64, 212
    off_cells, _ = led_cells("00:00:00")
    frames = [("f3", "00:00:03", 0.0, 1.0), ("f2", "00:00:02", 1.0, 2.0),
              ("f1", "00:00:01", 2.0, 3.0), ("f0", "00:00:00", 3.0, 3.5)]
    css = [frame_css(cls, s, e) for cls, _, s, e in frames]
    css += [frame_css("fok", 3.5, 8.6), frame_css("lw", 0.0, 3.5), frame_css("ld", 3.5, 8.6)]
    groups = ['<g class="%s" fill="%s">%s</g>' % (cls, AMBER, dots(led_cells(t)[0], lx, ly, pitch, True))
              for cls, t, _, _ in frames]
    # 报上之后点阵只亮一个绿勾，摆在整块点阵正中
    span = led_cells("00:00:00")[1]
    mid = lx + (span - 7) // 2 * pitch
    groups.append('<g class="fok" fill="%s">%s</g>' % (GREEN, dots(led_cells("✓")[0], mid, ly, pitch, True)))
    px, py, pw = 690, 120, 446
    rows = plan_rows(px, py, pw, css)
    # 减少动画：停在报上之后那一帧（要写成 g.类名，才压得过前面的 g[class]）
    css.append("@media (prefers-reduced-motion: reduce){g[class]{animation:none!important;opacity:0!important}"
               "g.fok,g.ld,g.d0,g.d1,g.d2{opacity:1!important}}")
    title = "data:image/png;base64," + base64.b64encode(title_png).decode("ascii")
    ty = 50
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Admit：点阵屏倒数到报名开放，计划里的三场依次报名成功">
<style>{"".join(css)}</style>
<defs><pattern id="dots" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="1.5" cy="1.5" r="1" fill="#ffffff" fill-opacity=".045"/></pattern></defs>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="22" fill="{BOARD}" stroke="{BOARD_LINE}"/>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="22" fill="url(#dots)"/>
<rect x="{lx}" y="{ty + 4}" width="4" height="{title_h - 8}" rx="1" fill="{AMBER}"/>
<image x="{lx + 14}" y="{ty}" width="{title_w}" height="{title_h}" href="{title}" xlink:href="{title}"/>
<text x="{lx}" y="{ty + title_h + 36}" fill="{ON2}" font-size="22" font-family="{CJK}">选好场次，到报名开放的那一刻替你提交</text>
<g class="lw"><text x="{lx}" y="{ly - 20}" fill="{ON3}" font-size="18" font-family="{CJK}">离报名开放还有</text></g>
<g class="ld"><text x="{lx}" y="{ly - 20}" fill="{GREEN}" font-size="18" font-family="{CJK}">开放了，三场都已提交</text></g>
<g fill="{LED_OFF}">{dots(off_cells, lx, ly, pitch, False)}</g>
{"".join(groups)}
<text x="{lx}" y="{ly + 7 * pitch + 46}" fill="{ON3}" font-size="17" font-family="{CJK}">北京时间独立校准，不读也不改电脑时间</text>
<text x="{px}" y="{py - 20}" fill="{ON1}" font-size="19" font-weight="700" font-family="{CJK}">报名计划</text>
<text x="{px + pw}" y="{py - 20}" text-anchor="end" fill="{ON3}" font-size="17" font-family="{CJK}">3 场同时开放</text>
{rows}
</svg>
"""


def render_title(browser, ui_url: str) -> tuple[bytes, int, int]:
    """用程序自带的得意黑把标题渲染成透明 PNG（3 倍像素，嵌入时按 1 倍尺寸放）。"""
    ctx = browser.new_context(viewport={"width": 900, "height": 200}, device_scale_factor=3)
    page = ctx.new_page()
    page.goto(ui_url + "/index.html", wait_until="domcontentloaded")
    page.set_content(f"""<!doctype html><html><head><style>
@font-face {{ font-family: SmileySans; src: url('{ui_url}/fonts/smiley-sans.woff2') format('woff2'); }}
html, body {{ margin: 0; background: transparent; }}
#t {{ display: inline-block; padding: 2px; font: 64px/1.1 SmileySans; color: {ON1}; }}
</style></head><body><span id="t">Admit</span></body></html>""")
    page.evaluate("() => document.fonts.load('64px SmileySans')")
    page.wait_for_function("() => document.fonts.check('64px SmileySans')")
    el = page.query_selector("#t")
    box = el.bounding_box()
    png = el.screenshot(omit_background=True)
    ctx.close()
    return png, round(box["width"]), round(box["height"])


# ---------------------------------------------------------------- 截图

def act(aid, name, kind, open_at, start, end, place, points, **extra) -> dict:
    row = {
        "id": aid, "name": name, "type": kind,
        "sign_start": "2026-11-06 " + open_at, "sign_end": "2026-11-06 20:00:00",
        "act_start": start, "act_end": end, "place": place,
        "points": points, "wage": "", "reward_state": "ready", "mode": "pre_register",
        "cancel_allowed": True, "signed": False,
        "checkin_required": True, "checkin_start": start, "checkin_end": start,
        "checkout_required": False, "audience_code": "2", "audience": "全体专升本学生",
        "description": "演示数据：活动内容为编造示例。",
    }
    row.update(extra)
    return row


ACTS = [
    act("a1", "主题讲座：青年与时代", "思想成长", "14:00:00", "2026-11-08 09:00:00", "2026-11-08 11:00:00", "图书馆二楼报告厅", "1"),
    act("a2", "校园开放日志愿服务", "实践学习", "14:00:00", "2026-11-08 13:30:00", "2026-11-08 16:30:00", "大学生活动中心", "2"),
    act("a3", "简历门诊：一对一改简历", "就业创业", "14:00:00", "2026-11-09 15:00:00", "2026-11-09 17:00:00", "就业指导中心 105", "1"),
    act("a4", "宿舍文明月评比宣讲", "宿舍文化", "16:30:00", "2026-11-10 19:00:00", "2026-11-10 20:00:00", "学生公寓 3 号楼大厅", "0.5"),
    act("a5", "就业指导午间沙龙", "就业创业", "16:30:00", "2026-11-11 12:10:00", "2026-11-11 13:10:00", "明德楼 B204", "1"),
    act("a6", "社区助老实践", "实践学习", "09:00:00", "2026-11-07 14:00:00", "2026-11-07 17:00:00", "校外实践基地", "2",
        signed=True, cancel_deadline="2026-11-06 19:30:00", qxbm=1),
]
AUTO_JOIN = {
    "ok": True, "demo": False, "feishu": True, "today": 1, "paused": False, "missing": [], "notices": [],
    "settings": {"enabled": True, "types": ["实践学习", "就业创业"], "skip_no_cancel": True,
                 "daily_limit": 3, "min_points": 1, "confirmed_at": "2026-11-06 09:00:00"},
    "picked": [{"id": "a5", "name": "就业指导午间沙龙", "type": "就业创业",
                "open_text": "16:30", "enter_text": "16:20"}],
}


def _build_schedule_view() -> dict:
    """按演示课表与固定业务日拼出课表视图，与主程序演示态保持一致。"""
    demo = DEMO_DATA.demo_schedule()
    fetched = {k: SCHED_RULES.normalize_week(v) for k, v in demo["weeks"].items()}
    # 必须传 date 而非 datetime，否则锚点解析失败会导致 weeks 为空
    view_day = date(2026, 11, 6)
    record = SCHED_RULES.merge_record(
        {},
        "demo",
        {k: v for k, v in fetched.items() if v},
        (demo["current_week"], SCHED_RULES.monday_of(view_day).isoformat()),
        "演示数据",
    )
    view = SCHED_RULES.record_view(record, view_day)
    view.update(ok=True, error="", text="", configured=True, has_record=True)
    return view


def init_script(boot: dict) -> str:
    """在成绩脚本的桥替身外面再包一层：补活动列表、自动加入与课表视图。"""
    sched = _build_schedule_view()
    extra = """
(() => {
  const items = %s;
  const aj = %s;
  const sched = %s;
  const inner = window.pywebview.api;
  window.pywebview.api = new Proxy({}, { get: (_, k) => {
    if (k === "list_activities") return async (roundId) => {
      setTimeout(() => window.onBackend && window.onBackend.activities({ round: roundId, ok: true, items }), 10);
      return { ok: true, queued: true };
    };
    if (k === "auto_join_state") return async () => aj;
    if (k === "set_auto_join") return async () => ({ ok: true, state: aj });
    if (k === "schedule_cached" || k === "schedule_query") return async () => sched;
    return inner[k];
  } });
})();
""" % (
        json.dumps(ACTS, ensure_ascii=False),
        json.dumps(AUTO_JOIN, ensure_ascii=False),
        json.dumps(sched, ensure_ascii=False),
    )
    return SC.make_init_script(boot) + extra


def _wait_ready_desktop(page) -> None:
    """等纯模块版界面启动就绪：登录有效、北京时间已画出且活动列表行已渲染。"""
    page.wait_for_function(
        "() => window.__modulesReady === true && typeof window.onBackend === 'object'"
        " && document.querySelector('#pill')?.getAttribute('data-state') === 'ok'"
        " && /^\\d{2}:\\d{2}:\\d{2}$/.test((document.querySelector('#clock-time')?.textContent || '').trim())"
    )
    page.wait_for_selector(".row")


def _select_items(page, ids: list[str]) -> None:
    """通过真实复选框勾选活动，避免依赖模块化后已移除的全局 S 对象。"""
    for aid in ids:
        box = page.locator(f'input.row-check[data-id="{aid}"]')
        if not box.is_checked():
            box.click()
    page.wait_for_timeout(120)


def open_page(browser, ui_url: str):
    boot = C2.make_bootstrap(ACTS)
    boot["version"] = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    boot["prefs"]["score_goals"] = SC.GOALS
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=2)
    page = ctx.new_page()
    page.add_init_script(init_script(boot))
    page.goto(ui_url + "/index.html", wait_until="networkidle")
    _wait_ready_desktop(page)
    page.evaluate("() => document.fonts.ready")
    return ctx, page


def shoot_main(browser, ui_url: str) -> None:
    ctx, page = open_page(browser, ui_url)
    _select_items(page, ["a1", "a2", "a3"])
    page.wait_for_function("() => !document.querySelector('#aj-picked').hidden")
    page.wait_for_timeout(400)
    C2.assert_no_horizontal_overflow(page, "main-window")
    page.screenshot(path=str(OUT / "main-window.png"))
    ctx.close()


def shoot_schedule(browser, ui_url: str) -> None:
    """打开课表并切到下周（2026-11-09 那周），拍出撞课红斜纹整窗截图。"""
    ctx, page = open_page(browser, ui_url)
    _select_items(page, ["a1", "a2", "a3"])
    page.click("#btn-schedule")
    page.wait_for_function(
        "() => { const s = document.querySelector('#schedule');"
        " const next = document.querySelector('#btn-sched-next');"
        " return !!(s && !s.hidden && s.querySelector('.sched-blk') && next && !next.disabled); }"
    )
    page.click("#btn-sched-next")
    page.wait_for_function(
        "() => { const s = document.querySelector('#schedule');"
        " const next = document.querySelector('#btn-sched-next');"
        " const upd = (document.querySelector('#sched-updated')?.textContent || '').trim();"
        " return !!(s && s.querySelector('.sched-ovl') && next && !next.disabled && upd !== '正在查…'); }"
    )
    page.evaluate("() => document.fonts.ready")
    page.wait_for_timeout(400)
    C2.assert_no_horizontal_overflow(page, "schedule")
    page.screenshot(path=str(OUT / "schedule.png"))
    ctx.close()


def shoot_score(browser, ui_url: str) -> None:
    ctx, page = open_page(browser, ui_url)
    SC.open_score(page)
    page.wait_for_function(
        "() => !!document.querySelector('#score-body .rule')"
        " && !document.querySelector('#score-body .skel')"
    )
    page.evaluate("() => { const b = document.querySelector('#score-body'); if (b) b.scrollTop = 0; }")
    page.wait_for_timeout(300)
    box = page.query_selector("#score").bounding_box()
    page.screenshot(path=str(OUT / "score.png"),
                    clip={"x": box["x"], "y": box["y"], "width": box["width"], "height": 560})
    ctx.close()


def shoot_auto_join(browser, ui_url: str) -> None:
    ctx, page = open_page(browser, ui_url)
    page.click("#btn-settings")
    page.wait_for_timeout(300)
    page.click('button[data-sec="auto-join"]')
    page.wait_for_timeout(450)
    page.query_selector("#aj-card").screenshot(path=str(OUT / "auto-join.png"))
    ctx.close()


def _phone_state_payload() -> dict:
    """构造手机页演示状态：固定在 13:55:00，离 14:00 批次还差 4 分 59 秒。"""
    now_epoch = datetime(2026, 11, 6, 13, 55, 0, tzinfo=SCHOOL_TZ).timestamp()
    return {
        "reset": True,
        "seq": 1,
        "events": [],
        "state": {
            "terms_ok": True,
            "busy": False,
            "login": {"valid": True, "state": "valid", "checked_at": "13:55"},
            "business_clock": {
                "state": "ready",
                "epoch_s": now_epoch,
                "tick_s": 100.0,
                "sampled_tick_s": 100.0,
                "age_s": 1.0,
            },
            "activities": ACTS,
            "plan": {"plan_id": "", "status": "ready", "tasks": []},
            "auto_join": AUTO_JOIN,
        },
    }


def shoot_phone(browser, phone_url: str) -> None:
    """在 390 宽手机视口拍手机遥控页：顶栏 Admit、点阵屏与时间轴卡片。"""
    payload = json.dumps(_phone_state_payload(), ensure_ascii=False)
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    ctx.add_cookies([{"name": "campus_phone_csrf", "value": "demo", "url": phone_url}])
    page = ctx.new_page()
    page.route("**/api/state*", lambda route: route.fulfill(
        status=200, content_type="application/json", body=payload,
    ))
    page.goto(phone_url + "/index.html", wait_until="networkidle")
    page.wait_for_function("() => !document.querySelector('#app').hidden")
    page.wait_for_function("() => document.querySelectorAll('#board-led i').length > 0")
    page.evaluate("() => document.fonts.ready")
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / "phone.png"))
    ctx.close()


def shoot_og(browser, site_url: str) -> None:
    """用减少动态效果打开落地页，裁出 1200×630 分享卡片（左标题 + 右三张已盖章的票）。"""
    ctx = browser.new_context(
        viewport={"width": 1200, "height": 630},
        device_scale_factor=1,
        reduced_motion="reduce",
    )
    page = ctx.new_page()
    page.goto(site_url + "/index.html?as=pc&offline=1", wait_until="networkidle")
    page.add_style_tag(content="""
      body { overflow: hidden; height: 630px; display: flex; flex-direction: column; justify-content: center; align-items: stretch; }
      header.top { width: 100%; position: static; background: transparent; backdrop-filter: none; height: auto; padding-top: 24px; }
      main { width: 100%; }
      header.top nav, .cta, .phone-note, .replay, main > section:not(.hero), footer { display: none !important; }
      .hero { padding-block: 16px 32px; gap: 44px; grid-template-columns: minmax(0, 1fr) 540px; }
      .hero h1 { font-size: 62px; }
      .lede { font-size: 19px; margin-top: 18px; }
    """)
    page.wait_for_function("() => document.querySelector('#ticket').classList.contains('s2')")
    page.evaluate("() => document.fonts.ready")
    page.wait_for_timeout(200)
    page.screenshot(path=str(OUT / "og-card.png"))
    ctx.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="重拍演示截图与落地页分享图")
    parser.add_argument("--with-hero", action="store_true", help="同时重绘 readme-hero.svg")
    args = parser.parse_args(argv)

    ui_httpd, ui_port = C2.start_server(UI_DIR)
    phone_httpd, phone_port = C2.start_server(UI_DIR / "m")
    site_httpd, site_port = C2.start_server(SITE_DIR)
    ui_url = "http://127.0.0.1:%d" % ui_port
    phone_url = "http://127.0.0.1:%d" % phone_port
    site_url = "http://127.0.0.1:%d" % site_port
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            hero_path = OUT / "readme-hero.svg"
            if args.with_hero or not hero_path.exists():
                png, w, h = render_title(browser, ui_url)
                hero_path.write_text(build_hero(png, w, h), encoding="utf-8")
                print("wrote readme-hero.svg")
            shoot_main(browser, ui_url)
            shoot_schedule(browser, ui_url)
            shoot_score(browser, ui_url)
            shoot_auto_join(browser, ui_url)
            shoot_phone(browser, phone_url)
            shoot_og(browser, site_url)
            print("captured main-window.png schedule.png score.png auto-join.png phone.png og-card.png")
            browser.close()
    finally:
        site_httpd.shutdown()
        phone_httpd.shutdown()
        ui_httpd.shutdown()


if __name__ == "__main__":
    main()
