/* 模块间的端口：只放会成环、又必须在运行时才调用的回调。
 * 注册发生在模块加载时，调用都晚于全部模块就绪。 */
let handlePlanPort = null;
let termsConsentRefreshPort = null;
let paintStatusCardsPort = null;
let startCheckSettledPort = null;
let autoJoinReloadPort = null;
let renderTickPort = null;
let closeSchedulePort = null;
let scheduleReloadPort = null;
let openSchedulePort = null;

export function setHandlePlanPort(fn) { handlePlanPort = fn; }
export function getHandlePlanPort() { return handlePlanPort; }
export function setTermsConsentRefreshPort(fn) { termsConsentRefreshPort = fn; }
export function runTermsConsentRefreshPort() { if (termsConsentRefreshPort) termsConsentRefreshPort(); }
export function setPaintStatusCardsPort(fn) { paintStatusCardsPort = fn; }
export function runPaintStatusCardsPort() { if (paintStatusCardsPort) paintStatusCardsPort(); }
export function setStartCheckSettledPort(fn) { startCheckSettledPort = fn; }
export function runStartCheckSettledPort() { if (startCheckSettledPort) startCheckSettledPort(); }
export function setAutoJoinReloadPort(fn) { autoJoinReloadPort = fn; }
export function runAutoJoinReloadPort() { if (autoJoinReloadPort) autoJoinReloadPort(); }
export function setRenderTickPort(fn) { renderTickPort = fn; }
export function runRenderTickPort() { if (renderTickPort) renderTickPort(); }
export function setCloseSchedulePort(fn) { closeSchedulePort = fn; }
export function runCloseSchedulePort() { if (closeSchedulePort) closeSchedulePort(); }
export function setScheduleReloadPort(fn) { scheduleReloadPort = fn; }
export function runScheduleReloadPort() { if (scheduleReloadPort) scheduleReloadPort(); }
export function setOpenSchedulePort(fn) { openSchedulePort = fn; }
export function runOpenSchedulePort(week, day) { if (openSchedulePort) openSchedulePort(week, day); }
