import { lastCheckText } from "./state.js";
import { runPaintStatusCardsPort } from "../../shared/ports.js";
import { $ } from "../../shared/dom.js";
import { S } from "../shell/state-store.js";
/* 顶栏登录胶囊与详情卡的呈现。 */

import { loginEstimateShort } from "./state.js";
import { loginPhase, loginViewState } from "./state-machine.js";
import { termsLocked } from "../terms/state.js";

function retryLeftS(auto) {
  if (!auto || auto.state !== "backoff" || !Number.isInteger(auto.retryInS)) return null;
  const elapsed = Math.max(0, Math.floor((performance.now() - Number(auto.at || 0)) / 1000));
  return Math.max(0, auto.retryInS - elapsed);
}

function retryMinutes(auto) {
  return Math.max(1, Math.ceil(Number(auto.retryLeftS || 0) / 60));
}

/* 顶栏登录胶囊、结果条与运行日志呈现。 */
const LOGIN_APPEARANCES = {
  plan_running: {
    /* 计划运行中胶囊保持「已登录」，不打扰运行中的计划；但学校明确说登录失效（expired）时
     * 必须走「登录已失效」，电脑在自动登录时走「自动登录中…」——否则计划栏运行提醒和
     * 顶部「登录已失效」横幅永远出不来（决策 014 第 8 条）。网络原因的「暂时无法确认」仍保持原样。 */
    className: "is-busy",
    text: () => S.login.present === false ? "未登录" : "已登录",
    sub: () => "",
    note: (facts) => {
      /* 忙时胶囊只表达登录结论，不拿「正在处理」替换它（计划进度属于报名区域） */
      return facts.stopping ? "正在停止计划；已报名的场次不受影响"
        : "登录状态保持不变；计划进度见报名区域";
    },
  },
  demo: {
    /* 演示模式必须自己说出来：不能借「登录有效」的外观掩盖没有真实会话（R20） */
    className: "is-warn",
    text: () => "演示数据",
    sub: () => "",
    note: () => "不读取登录信息、不访问学校，只演示界面与流程",
  },
  auto: {
    /* 电脑正在用保存的账号自动登录（中继进度事件 origin=auto）：只说明在做什么，不出横幅 */
    className: "is-busy is-spin",
    text: () => "自动登录中…",
    sub: () => "",
    note: () => "学校说登录失效了，电脑正在用保存的账号自动登录",
  },
  logging_in: {
    /* 登录窗口仍在等待用户完成；不能把旧的有效/失效结论伪装成成功。 */
    className: "is-busy",
    text: () => "登录中…",
    sub: () => "",
    note: () => "请在弹出的浏览器中完成登录；取消或关闭窗口后会保留原状态",
  },
  checking: {
    /* 正在真实校验：本机有会话也不提前宣布「已登录」，等学校接口结论 */
    className: "is-busy",
    text: () => "检查登录…",
    sub: () => "",
    note: () => "正在检查登录状态，马上就好",
  },
  rechecking: {
    className: "is-ok is-spin",
    text: () => "已登录",
    sub: () => "正在确认",
    note: () => "正在向学校确认登录状态；确认之前先不开始新的报名",
  },
  needs_code: {
    className: "is-warn",
    text: () => "要你输验证码",
    sub: () => "",
    note: (facts) => facts.auto.block === "ocr_missing"
      ? "电脑这边认不了验证码，输入验证码就能重新登录"
      : "电脑没认出验证码，输入验证码就能接着登录",
  },
  retry_later: {
    className: "is-bad",
    text: () => "登录已失效",
    sub: (facts) => retryMinutes(facts.auto) + " 分钟后再试",
    note: (facts) => "电脑自动登录这次没成功，" + retryMinutes(facts.auto)
      + " 分钟后会再试；也可以现在重新登录",
  },
  never: {
    /* 从没登录过（session.json 缺失/解析不了/没有 token）：引导首次登录，
     * 不算失效。check 失败也是「还没登录」，不是「登录状态坏了」。 */
    className: "is-none",
    text: () => "未登录",
    sub: () => "",
    note: () => "打开顶栏的登录状态，点「登录」，在打开的浏览器中完成登录",
  },
  unknown: {
    /* 学校接口没应答/网络异常：不能误报成「重新登录」，会话原样保留 */
    className: "is-warn",
    text: () => "登录待确认",
    sub: () => "",
    note: () => "暂时无法确认登录状态；检查网络后点「刷新」，先不用重新登录",
  },
  expired: {
    /* 登录过且确认失败/过期，才叫登录已失效；hours_left=0 单独出现
     * 不代表首次未登录。present 未知（老载荷）时维持保守判失效。 */
    className: "is-bad",
    text: () => "登录已失效",
    sub: () => "",
    note: () => "重新登录后可继续使用",
  },
  valid: {
    className: "is-ok",
    text: () => "已登录",
    sub: () => lastCheckText() ? lastCheckText() + " 校验" : "",
    note: () => {
      /* 只报事实：上次向学校校验的时刻；在别处登录（比如手机上的学校页面）可能让这里失效，以实际校验为准 */
      /* E2：有估算才补「预计约到…，以学校为准」；没有就只报学校确认事实 */
      const estimate = loginEstimateShort();
      return estimate && estimate.indexOf("约到") === 0
        ? "学校确认登录有效；预计" + estimate + "，以学校为准"
        : "学校确认登录有效";
    },
  },
  unset: {
    className: "",
    text: () => "未登录",
    sub: () => "",
    note: () => "打开顶栏的登录状态，点「登录」开始使用",
  },
  terms: {
    /* 没同意条款时登录、登录检查都停用：胶囊明说在等条款，不报旧结论 */
    className: "is-none",
    text: () => "等同意条款",
    sub: () => "",
    note: () => "同意使用条款后才会检查登录",
  },
};

export function loginBannerHtml(view, busy) {
  const data = view || {};
  if (data.state === "unknown") {
    return '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>暂时无法确认登录状态。</b>'
      + "检查网络后点“刷新”，先不用重新登录。</span>"
      + '<button class="btn btn-ghost" type="button" data-act="runtime-refresh">刷新</button></div>';
  }
  if (data.phase === "needs_code") {
    return '<div class="banner" data-tone="warn" role="alert"><span class="grow"><b>要你输验证码。</b>'
      + (busy ? "报名计划还在等，开放前 100 秒以前输完就照常继续。"
        : "电脑需要你输入验证码才能继续登录。") + "</span>"
      + '<button class="btn btn-ghost" type="button" data-act="login">输入验证码</button></div>';
  }
  if (data.state === "bad") {
    return '<div class="banner" data-tone="bad" role="alert"><span class="grow"><b>登录已失效。</b>'
      + (busy ? "报名计划还在等，开放前 100 秒以前重新登录就照常继续。" : "重新登录后可以继续。")
      + "</span>" + '<button class="btn btn-ghost" type="button" data-act="login">重新登录</button></div>';
  }
  return "";
}

/* 顶栏登录胶囊、结果条与运行日志呈现。 */
export function paintLogin() {
  const pill = $("#pill");
  const detail = $("#status-detail");
  /* 登录胶囊旁只写上次校验时刻；详情卡写「预计有效」（锚点 + 10 小时估，
   * 纯提示，不参与放行或过期判定；决策 006 修订 2026-11-09）。 */
  const facts = {
    busy: S.busy, demo: S.demo, autoLogin: S.autoLogin, stopping: S.stopping,
    loginPending: S.login.loginPending, checking: S.login.checking, ok: S.login.ok,
    present: S.login.present, result: S.login.result, termsLocked: termsLocked(),
  };
  const auto = S.login.auto || { state: "idle", block: "", retryInS: null, at: 0 };
  facts.auto = { state: auto.state, block: auto.block, retryLeftS: retryLeftS(auto) };
  const phase = loginPhase(facts);
  const appearance = LOGIN_APPEARANCES[phase] || LOGIN_APPEARANCES.unset;
  const state = loginViewState(phase, facts.present);
  let cls = "pill" + (appearance.className ? " " + appearance.className : "");
  let text = appearance.text(facts);
  let sub = appearance.sub(facts);
  let note = appearance.note(facts);
  S.login.view = { state: state, text: text, sub: sub, note: note, phase: phase };
  const pillCollapsed = !!(S.collapsedBanner && S.bannerTopKey === S.collapsedBanner
    && ["net", "login_unknown", "login_needs_code", "login_expired", "migratefail"].indexOf(S.collapsedBanner) >= 0);
  pill.className = cls + (pillCollapsed ? " collapsed-warn" : "");
  pill.dataset.state = state;
  pill.setAttribute("aria-label", text + (sub ? "，" + sub : ""));
  $("#pill-text").textContent = text;
  $("#pill-sub").textContent = sub;
  detail.textContent = note;
  const loginBtnText = $("#btn-login-text");
  /* 只在「确实登录过」的几种状态里叫重新登录；首次使用和未知状态都叫登录 */
  if (loginBtnText) loginBtnText.textContent = state === "bad" || state === "warn" || state === "ok" ? "重新登录" : "登录";
  const loginBtn = $("#btn-login");
  /* 按原型：未登录/失效时转实心更醒目，有效时回到描边 */
  const solid = state === "none" || state === "bad";
  loginBtn.classList.toggle("btn-solid", solid);
  loginBtn.classList.toggle("btn-line", !solid);
  runPaintStatusCardsPort();
}
