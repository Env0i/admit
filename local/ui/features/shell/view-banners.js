import { $ } from "../../shared/dom.js";
import { clockUiState } from "../clock/state.js";
import { sleepMissedNames } from "../list/state-missed.js";
import { S } from "./state-store.js";
import { esc } from "./state-time.js";
/* 顶部横幅的视图。 */

import { loginBannerHtml } from "../login/view.js";
import { termsLocked } from "../terms/state.js";
import { runtimeErrorCopy } from "./state-runtime.js";
import { unfinishedPlanBannerCandidate } from "./view-autostart.js";
import { selectedClashWithNotice } from "../plan/state-auto-join.js";

function withCollapseBtn(html, key, canCollapse) {
  if (!canCollapse) return html;
  return html.replace(/<\/div>$/, '<button class="btn btn-ghost" type="button" data-act="banner-collapse">收起</button></div>');
}

function loginBannerKey() {
  const v = S.login.view || {};
  if (v.state === "unknown") return "login_unknown";
  if (v.phase === "needs_code") return "login_needs_code";
  if (v.state === "bad") return "login_expired";
  return "";
}

function migrationBannerCandidate() {
  if (!S.migration || S.migrationDismissed) return null;
  /* MG01/MG02（原型 Main:2146/2147 的 attention() 末两条）：迁移成功与失败互斥。
   * 成功走 note 档，「知道了」只收本次运行内的横幅（不落盘）；失败走警示档，
   * 「登录」复用登录失效横幅的同一入口（data-act=login → openLogin）。 */
  const mg = S.migration;
  if (mg.login_failed && mg.other_failed) {
    return {
      key: "migratefail",
      canCollapse: true,
      /* 登录和其他都失败：U+2060 连住末尾两字，防单字掉行 */
      html: '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>旧版本的数据没能搬过来。</b>' +
        "旧文件还留在原来的位置；重新登录一次就行，设置要重新调⁠一下。</span>" +
        '<button class="btn btn-ghost" type="button" data-act="login">登录</button></div>',
    };
  }
  if (mg.login_failed) {
    return {
      key: "migratefail",
      canCollapse: true,
      html: '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>旧版本的登录没能搬过来。</b>' +
        "设置和记录已经搬好，重新登录一次就行，旧文件还在原处。</span>" +
        '<button class="btn btn-ghost" type="button" data-act="login">登录</button></div>',
    };
  }
  if (mg.other_failed) {
    return {
      key: "migrated",
      canCollapse: false,
      html: '<div class="banner" data-tone="note" role="status"><span class="grow"><b>旧版本的设置或运行记录没能搬过来。</b>' +
        "登录信息已经搬好，不用重新登录；旧文件还留在原来的位置。</span>" +
        '<button class="btn btn-ghost" type="button" data-act="migrated-ok">知道了</button></div>',
    };
  }
  return {
    key: "migrated",
    canCollapse: false,
    html: '<div class="banner" data-tone="note" role="status"><span class="grow"><b>旧版本的数据已经搬过来。</b>' +
      "登录、设置和记录都在，不用重新登录，位置在“本机数据”里。</span>" +
      '<button class="btn btn-ghost" type="button" data-act="migrated-ok">知道了</button></div>',
  };
}

function collectCriticalBanners() {
  const list = [];
  if (S.runtime.error) {
    /* 组件问题只挂一条横幅（一个主要提示 + 恢复动作），不在满屏重复 */
    const copy = runtimeErrorCopy();
    list.push({
      key: "runtime_error",
      canCollapse: false,
      html: '<div class="banner" data-tone="bad" role="alert"><span class="grow"><b>' + esc(copy.title) + "。</b>" +
        esc(copy.hint) + '</span><button class="btn btn-ghost" type="button" data-act="runtime-refresh">重新检查</button></div>',
    });
  }
  if (S.terms.unknown) {
    /* TM07 照原型 Main:2138：未知态横幅拆成标题＋两句正文（日志那条归
     * markTermsUnknown，原型 Main:1180，只写一次）；停用学校动作并给
     * 唯一的重试入口；不自动弹窗——用户点开的才是可确认的同意动作 */
    list.push({
      key: "terms",
      canCollapse: false,
      html: '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>条款状态没能确认。</b>' +
        "读不到你同意过哪一版。登录、活动列表和报名计划暂时停用，打开条款重新确认后恢复。</span>" +
        '<button class="btn btn-ghost" type="button" data-act="terms-open">查看条款</button></div>',
    });
  } else if (termsLocked()) {
    /* TM06 照原型 Main:2138：之前同意过旧版（acceptedVersion 存在且 ≠ 当前版）
     * 说「更新了，还没有同意新版」；从没同意或拒绝过保留原句。 */
    const updated = !!S.terms.acceptedVersion && !!S.terms.version && S.terms.acceptedVersion !== S.terms.version;
    list.push({
      key: "terms",
      canCollapse: false,
      html: '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>' +
        (updated ? "使用条款更新了，还没有同意新版。" : "还没有同意使用条款。") + "</b>" +
        (updated ? "同意后才能登录、查看活动和开始报名计划。"
          : (S.terms.declined ? "登录、活动列表和报名计划保持停用。" : "同意后才能登录、查看活动列表与开始报名计划。")) +
        '</span><button class="btn btn-ghost" type="button" data-act="terms-open">查看条款</button></div>',
    });
  }
  if (!S.online) {
    /* 断网横幅照原型 Main.dc.html:1849：给一句下一步，并让用户自己重新检测 ——
     * 网络事件不可靠（系统仍认为联网时请求会一直挂着），所以不能只等 online 事件。 */
    list.push({
      key: "net",
      canCollapse: true,
      html: '<div class="banner" data-tone="bad" role="alert"><span class="grow"><b>网络断开了。</b>' +
        (S.busy ? "到点还没恢复，这次报名会失败；恢复后看一眼结果。" : "恢复以后点“刷新”。") + "</span>" +
        '<button class="btn btn-ghost" type="button" data-act="net-recheck">重新检测</button></div>',
    });
  }
  return list;
}

function collectSecondaryBanners() {
  const list = [];
  if (S.sleepGap) {
    /* LS21 照原型：写约几分钟，并点名睡眠期间到了开放时间的计划场次。
     * 睡眠窗口没记下来（当时业务时钟不可用）时不能断言「没有场次」，沿用原来的提醒句。 */
    const minutes = Math.max(1, Math.round(S.sleepGap / 60000));
    const missed = S.sleepWindow ? sleepMissedNames() : null;
    const detail = missed === null ? "要是睡过了开放时间，就赶不上了。看看计划和运行记录。"
      : missed.length ? "期间" + missed.map((name) => "「" + esc(name) + "」").join("") + "到了开放时间，没有提交。"
      : "期间没有场次到开放时间。";
    list.push({
      key: "sleep",
      canCollapse: false,
      html: '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>电脑刚才睡眠了约 ' + minutes +
        " 分钟。</b>" + detail + '</span><button class="btn btn-ghost" type="button" data-act="sleep-ok">知道了</button></div>',
    });
  }
  const loginHtml = loginBannerHtml(S.login.view || {}, S.busy);
  if (loginHtml) list.push({ key: loginBannerKey() || "login_expired", canCollapse: true, html: loginHtml });
  if (!S.demo && typeof clockUiState === "function" && clockUiState() === "unavailable") {
    list.push({
      key: "clock",
      canCollapse: true,
      html: '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>北京时间还没校准。</b>' +
        '校准前能看活动，不能开始报名。</span><button class="btn btn-ghost" type="button" data-act="clock-open">查看时间</button></div>',
    });
  }
  if (S.secondOpen) {
    /* GL01 note 档（原型 attention() 的 second，排在时钟之后）：又开了一次，第二份已退出，窗口已切回来 */
    list.push({
      key: "second",
      canCollapse: false,
      html: '<div class="banner" data-tone="note" role="status"><span class="grow"><b>工具已经开着。</b>' +
        '刚才又打开了一次，已切回这个窗口。同一台电脑只开一份，免得同一场报两遍。</span><button class="btn btn-ghost" type="button" data-act="second-ok">知道了</button></div>',
    });
  }
  const unfinished = unfinishedPlanBannerCandidate();
  if (unfinished) list.push(unfinished);
  const aj = autoJoinBannerCandidate();
  if (aj) list.push(aj);
  const mig = migrationBannerCandidate();
  if (mig) list.push(mig);
  return list;
}

/* 自动加入通知横幅的加粗标题：与其他横幅的「<b>标题。</b>正文」写法一致 */
const AUTO_JOIN_BANNER_TITLES = {
  picked: "已按规则选中 1 场。",
  notify: "有一场符合规则的活动没有自动加入。",
  dropped: "规则已选的一场撤掉了。",
  missed: "规则已选的一场没报上。",
  login_needed: "登录已失效，开放前请手动登录。",
};

/* 自动加入的最近一条通知（决策 014 按钮主次与左次右主）：
 * picked 给「撤掉（砖红文字）/ 查看」，notify 给「知道了 / 加入计划（墨色实心）」，
 * login_needed 给「知道了 / 去登录（墨色实心）」，dropped、missed 只给「知道了」。
 * 「知道了」只记本次运行内看过，不落盘。 */
function autoJoinBannerCandidate() {
  const aj = S.autoJoin || {};
  const notices = Array.isArray(aj.notices) ? aj.notices : [];
  const dismissed = new Set((aj.dismissedBanners || []).map(String));
  let notice = null;
  for (let i = notices.length - 1; i >= 0; i -= 1) {
    const row = notices[i];
    if (row && row.id && !dismissed.has(String(row.id))) { notice = row; break; }
  }
  if (!notice) return null;
  const nid = esc(String(notice.id));
  const aid = esc(String(notice.activity_id || ""));
  const ghost = (act, id, label) => '<button class="btn btn-ghost" type="button" data-act="' + act
    + '" data-id="' + id + '">' + label + "</button>";
  const solid = (act, id, label) => '<button class="btn btn-solid" type="button" data-act="' + act
    + '" data-id="' + id + '">' + label + "</button>";
  let acts = ghost("aj-dismiss", nid, "知道了");
  if (notice.kind === "picked") {
    acts = '<button class="btn btn-text bad" type="button" data-act="aj-unpick" data-id="' + aid + '">撤掉</button>'
      + ghost("aj-locate", aid, "查看");
  } else if (notice.kind === "notify") {
    acts = ghost("aj-dismiss", nid, "知道了") + solid("aj-join", aid, "加入计划");
  } else if (notice.kind === "login_needed") {
    /* 登录已失效但规则场次已经进了计划：给出去登录的入口，别只让人看一行字 */
    acts = ghost("aj-dismiss", nid, "知道了")
      + '<button class="btn btn-solid" type="button" data-act="login">去登录</button>';
  }
  const tone = notice.kind === "picked" || notice.kind === "dropped" || notice.kind === "missed" ? "note" : "warn";
  /* picked 的正文按活动名与开放时间拼，避免与加粗标题重复「已按规则选中」 */
  let body = esc(String(notice.text || ""));
  if (notice.kind === "picked") {
    const name = String(notice.name || notice.activity_id || "");
    const open = String(notice.open_text || "");
    body = "「" + esc(name) + "」" + esc(open) + (open ? " 开放" : "开放")
      + "，开放前 10 分钟自动放进报名计划。不想报就点撤掉。";
    /* 草稿里正好有和它撞时间的场次时补一句：不选的话按规则报（系统通知、飞书与手机页不加） */
    const clash = selectedClashWithNotice(S.autoJoin, notice);
    if (clash) body += "和你勾的「" + esc(String(clash.name || clash.id)) + "」撞时间，不选的话按规则报它。";
  }
  const title = AUTO_JOIN_BANNER_TITLES[notice.kind] || "";
  return {
    key: "autojoin",
    canCollapse: false,
    html: '<div class="banner" data-tone="' + tone + '" role="status"><span class="grow">'
      + (title ? "<b>" + title + "</b>" : "") + body + "</span>" + acts + "</div>",
  };
}

/* 一次只显示一条，按优先级取最前面那条（决策 014 第 12 条；顺序照原型 attention()）：
 * 程序组件缺失 > 条款未同意 > 断网 > 电脑刚睡眠过 > 登录待确认 > 登录已失效 > 北京时间问题
 * > 工具已经开着（note） > 旧数据迁移（MG01/MG02，原型 attention() 最后两条）。
 * 持续类横幅允许本次运行内「收起」，换成另一种问题时自动清除收起标记重新出现。 */
export function paintBanners() {
  const candidates = collectCriticalBanners().concat(collectSecondaryBanners());
  const top = candidates[0] || null;
  S.bannerTopKey = top ? top.key : "";
  if (!top || (S.collapsedBanner && S.collapsedBanner !== top.key)) S.collapsedBanner = "";
  const collapsed = !!(top && top.canCollapse && S.collapsedBanner === top.key);
  const host = $("#banners");
  if (!host) return;
  host.innerHTML = (!top || collapsed) ? "" : withCollapseBtn(top.html, top.key, top.canCollapse);
}

/* ---------------------------------------------------------------- 动作 */
