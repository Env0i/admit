import { toTs } from "./state-time.js";
/* 「登录 Windows 后自动启动」与「上次计划没跑完」的纯投影。
 * 视图层只拿这里算好的文案与可用性去画，编排层只拿这里分好的场次去勾选，
 * 同一份状态判断不在两处各写一遍，改口径时只有这一个落点。 */

export function autostartRowView(st) {
  const state = st && typeof st === "object" ? st : {};
  const unsupported = state.status === "unsupported" || state.mode === "source";
  const enabled = !!state.enabled && !unsupported;
  const moved = !unsupported && state.status === "moved";
  const rewrite = enabled && state.status === "rewrite";
  /* 异常态优先于开启态：moved 时 enabled 仍为真，不能继续显绿；rewrite 会自愈保持绿点 */
  const text = unsupported ? "源码运行时不支持"
    : moved ? "启动项指向的程序不在了"
      : rewrite ? "已开启 · 启动项指错了，下次启动会自己改回来"
        : enabled ? "已开启 · 下次登录时在后台启动" : "没开";
  const tone = unsupported ? "" : moved ? "amber" : enabled ? "green" : "";
  return {
    text: text,
    tone: tone,
    enabled: enabled,
    disabled: unsupported,
    showMoved: state.status === "moved",
    /* 没开开关时不推飞书配置：那时最该先解决的是打开开关 */
    showFeishuTip: enabled && state.feishu === false,
  };
}

export function unfinishedPlanView(notice) {
  if (!notice || typeof notice !== "object") return null;
  const rows = Array.isArray(notice.rows) ? notice.rows.filter((row) => row && row.name) : [];
  const cleared = !!notice.cleared;
  const placed = Number(notice.placed) || 0;
  const keptBack = Number(notice.keptBack) || 0;
  const count = Number(notice.count) || rows.length || keptBack;
  if (!rows.length && !cleared && !keptBack) return null;
  let body;
  if (cleared) {
    /* 一场都没放回时不能说「把这 0 场放回」，只说明有几场没放回 */
    body = placed ? "已经把这 " + placed + " 场放回勾选，开始计划还是你自己点。" : "";
    if (keptBack) body += (placed ? "另外 " : "这 ") + keptBack + " 场没放回：列表里已经没有、已经开放或已经报名。";
  } else {
    body = "重启前这 " + count + " 场还没开放，没有替你接着报。";
  }
  return {
    rows: rows,
    count: count,
    placed: placed,
    keptBack: keptBack,
    cleared: cleared,
    body: body,
    label: "重新勾上这 " + count + " 场",
    showRecheck: !cleared,
  };
}

/* 重启前没开放、现在仍能从列表勾回的场次。已开放与已截止的按决策只提醒不再放回，
 * 开放时间未知的也放不回——勾上后过不了开始计划的门禁。 */
export function splitPlanRows(rows, items, nowS) {
  const byId = new Map();
  (items || []).forEach((item) => {
    if (item && item.id != null) byId.set(String(item.id), item);
  });
  const restorable = [];
  const missing = [];
  (rows || []).forEach((row) => {
    const item = byId.get(String(row && row.id));
    const start = item ? toTs(item.sign_start) : null;
    const end = item ? toTs(item.sign_end) : null;
    const closed = end !== null && nowS !== null && end <= nowS;
    const opened = start === null || (nowS !== null && start <= nowS);
    if (!item || item.signed || closed || opened) missing.push(row);
    else restorable.push(item);
  });
  return { items: restorable, missing: missing };
}
