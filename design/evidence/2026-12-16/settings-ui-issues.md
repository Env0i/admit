# 1.4.3 设置抽屉界面与同类代码排查问题清单

> @author Env0i · 日期：2026-12-16

## 结论

用户在 1.4.3 真窗口打开「设置 → 程序 → 登录 Windows 后自动在后台启动」（启动项失效态）并截图提问黄色提示条是否符合当前 UI 设计；据此对照决策 014（含 2026-12-13「检票口」精修）、决策 021、`docs/UI_SPEC.md` 及原型 `Autostart.dc.html`，对全应用前端（`local/ui/` 与 `local/ui/m/`）做只读排查，确认黄色提示条本身属于设计内提醒，但存在以下 4 类问题（只记录，暂不修复）：

- **内嵌提示条贴底线且左右缩进错位**：2 处（`#autostart-moved`、`#autostart-feishu-tip`）。
- **状态点只看开关状态、异常/缺前提态仍显绿点绿字**：2 处（自动启动 `moved` / `rewrite`、自动加入开启后 `missing` 非空）。
- **设置卡片内标题列左缩进不统一**：3 套取值并存（`54px` / `64px` / `68px`）。
- **设置抽屉按钮主次与顺序偏差**：4 处（`#btn-autostart-fix`、`#btn-terms-withdraw`、`#btn-aj-drop-confirm`、登录保存表单按钮顺序）。

## 一、样式与边距问题

| # | 现象 | 位置 | 核实依据 |
|---|---|---|---|
| S1 | 「启动项指向的程序不在了」下方黄色提示条底部紧贴下一行「版本与更新」的分割线（底边距 `0`），且左右外边距 `1.375rem`（22px）比行内边距 `16px` 往里缩 | `local/ui/index.html:458`（`#autostart-moved`）；`local/ui/styles.css:1733-1735`（`.aj-feishu-tip, .aj-missing-tip { margin: 8px 1.375rem 0; }`）；`local/ui/styles.css:1408`（`.help-tool-row { padding: 0; border-bottom: 1px solid var(--line); }`） | 用户真窗口截图 + 源码核对；该边距原本给卡片外的 `#aj-feishu-tip` / `#aj-missing-tip` 使用，搬进 `.help-tool-row` 内部后缺少下边距；原型 `Autostart.dc.html:100` 为 `margin: 0 14px 12px` |
| S2 | 开启自动启动且未配置飞书时，行内灰底建议条复用同一 CSS 规则，同样底部紧贴「版本与更新」分割线且左右内缩 | `local/ui/index.html:459`（`#autostart-feishu-tip`）；`local/ui/styles.css:1733-1734` | 源码核对，与 S1 同源 |
| S3 | 设置卡片内标题列正文左起点为 `64px`（`16px + 36px + 12px`），下方子块存在三套左缩进：`54px`（自动启动说明偏左 10px）、`64px`（程序组展开区对齐）、`68px`（高级功能组进度条/小字/红条/展开区偏右 4px） | `local/ui/styles.css:1344-1345`（`.adv-h` / `.adv-ic`）、`:1370-1384`（`.adv-bar` / `.adv-n` / `.adv-e` / `.adv-d` 为 `68px`）、`:1411`（`.prog-d` 为 `64px`）、`:1738`（`.prog-notes` 左缩进 `3.375rem` 即 `54px`、右 `1.375rem`） | 用户真窗口截图可见 `.prog-notes` 比标题略偏左 + 源码核对 |

## 二、状态点逻辑问题

| # | 现象 | 位置 | 核实依据 |
|---|---|---|---|
| L1 | 自动启动 `status === "moved"` 时，状态句写「启动项指向的程序不在了」，但前方圆点与文字显示为绿色（`adv-s green`），与异常语义冲突；另后端 `status === "rewrite"` 在前端未区分，同样落回正常绿字 | `local/ui/features/shell/state-autostart.js:10-15`（`tone: unsupported ? "" : enabled ? "green" : state.status === "moved" ? "amber" : ""`）；后端枚举见 `local/domain/desktop/autostart_rules.py:21-26` | 用户真窗口截图 + 源码核对；`moved` 时 `enabled` 仍为真，三元表达式先命中 `enabled ? "green"` 导致 `amber` 分支不可达；原型 `Autostart.dc.html:183` 为黄褐警示态 `.st.warn`；`docs/UI_SPEC.md` §5.26 列有 `rewrite` 文案 |
| L2 | 自动加入开启后，若前提条件失效（`missing` 非空，如账号密码被清除、验证码识别停用、北京时间未校准或撤回条款），卡片下方亮起黄色 `#aj-missing-tip`，但上方标题行状态点仍显示绿点绿字及正常文案 | `local/ui/features/shell/view-auto-join.js:104-109`（只判 `cfg.enabled && !isDemo`）；`local/ui/features/plan/state-auto-join.js:116-124`（`autoJoinStatusText` 未检查 `aj.missing`） | 源码核对 |

## 三、按钮主次与位置偏差（对照决策 014 2026-12-13 精修）

| # | 现象 | 位置 | 核实依据 |
|---|---|---|---|
| B1 | 「改成现在这个」会修改 Windows 启动项，当前使用浅色描边按钮 `btn-line`（沿用 11-30 旧原型），未按 12-13「改变状态用墨色实心」收口（是否改实心或保留描边待定） | `local/ui/index.html:458`（`#btn-autostart-fix`） | 源码与 `design/decisions/014-workbench-ui.md`、`Autostart.dc.html:184` 核对 |
| B2 | 「撤回同意」当前使用蓝字链接样式 `.ph-link`，未按 12-13 精修口径改为砖红文字按钮 `.btn-text.bad` | `local/ui/index.html:511`（`#btn-terms-withdraw`） | 源码与 `design/proposals/ui-refine-2026-12.md`「抽屉与对话框」核对 |
| B3 | 自动加入红底确认框 `.ph-confirm` 里的「关掉」按钮用墨色 `btn-solid`，而设置抽屉另外三处同类 `.ph-confirm` 确认按钮（关闭手机访问、清除账号密码、确认撤回同意）均用红底 `btn-stop` | `local/ui/index.html:379`（`#btn-aj-drop-confirm`）；对照 `:334`、`:424`、`:513` | 源码核对 |
| B4 | 登录表单底部「保存到本机」在左、「取消」在右，与飞书表单及设置抽屉其余确认组（左次右主）方向相反 | `local/ui/index.html:422`（`#btn-credentials-save` / `#btn-credentials-cancel`）；对照 `:489` | 源码核对 |

## 复现与核实方式

- 本轮仅做用户截图核对与静态代码只读扫描，未运行测试、未修改业务代码。
- 已同步排查其余设置行（手机访问、验证码识别、登录恢复、版本与更新、飞书提醒、条款与隐私）及手机页 `local/ui/m/`：其余设置行状态点色档优先级未见类似倒置，卡片外 `#aj-feishu-tip` / `#aj-missing-tip` 与展开区内提示块未见贴底线问题。

## 没覆盖到的项

- 未实跑 WebView2 真窗口复现 L2（自动加入开启后清空前提）、S2（开启自动启动且未配飞书）及 B1–B4 的真实视觉渲染。
- 未校验与上述类名/文案绑定的 UI 契约测试影响范围（留待决定修复范围后再查）。
