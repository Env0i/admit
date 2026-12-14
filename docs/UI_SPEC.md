# 本机版界面重做任务书（给 Codex）

这份文档是「界面该怎么长、怎么接」的权威说明。**实现契约在 §5，照着写就行。**
本轮同时扩展本机多活动计划：`local/app.py` 负责计划协调，`local/grab.py` 保持单活动报名流程，
并把活动结束时间透传给界面。

---

## 1. 范围

### 命名契约（验收条款）

- 本工具正式名称统一为**「Admit」**：页面 `document.title`、WebView 窗口标题、README 与本规范一致；系统列表（开始菜单、桌面快捷方式、「应用和功能」、任务管理器启动项与 EXE 版本信息）写**「Admit 二课」**，两种写法以决策 022 为准；辅助弹窗以「使用帮助」标明用途，不用其他产品名。
- 窄窗口（≤860px 视口）品牌区与正式窗口标题同为**「Admit」**，不再有第二种短名。
- ≤560px 视口顶栏整行换行：品牌独占首行、动作组按原 DOM 顺序换行、控件 `max-width:100%`
  且不被 `max-height:720px` 的 50px 顶栏级联裁剪；断点与具体尺寸以
  `design/specs/terms-consent.md` §八 为唯一来源，本文件不复制数值。
- 「准点」是早期视觉原型（`design/archive/prototype-2026-10-22/`）的历史称呼，只允许出现在历史说明与设计资料里，**不得**作为运行时产品名、窗口标题或帮助标题出现。
- 名称契约由 `local/tests/test_ui_contract_shell.py` 的 NameContractTests 静态守护。

| 可以重写 | 本轮仍不能动 |
|---|---|
| `local/ui/index.html` | `local/requirements.txt`、启动 bat |
| `local/ui/styles.css` | `server/**`、`local/data/**` |
| `local/ui/app.js` | 学校站点请求方式、登录与单活动页面操作 |

界面可以完全推翻重做，只要 §5 的接口调用和 §6 的文案信息量不丢。单活动 `grab()` 保留兼容，
新的多活动入口使用 `start_plan()`；不能通过开多个应用实例代替计划协调。

## 2. 用户与场景

一个校园活动「到点自动报名」工具，只服务目标学校（校园）专升本学生。
使用方式：解压绿色版 → 双击 `4-图形界面.bat` → 出窗口。用户是同学，不是开发者，
**不会看 README，也不会调参数**。

窗口背后是 `grab.py`：登录（弹真实 Chrome 手动登录一次）、拉活动列表、到点抢报名。

优先级：
1. 一眼看出现在什么状态（登录有没有过期、有多少能报、下一个还有多久开放）
2. 可以把多场活动加入一个计划；相同报名开放时刻的任务同时提交，不同批次分别等待
3. 选择前能看出活动举办时段冲突；冲突覆盖整个计划，不只检查同一开放批次
4. 失败看得懂（名额满 / 页面没放开 / 登录失效 / 断网）且单项失败不覆盖其他任务
5. 气质克制、干净，不像后台管理系统

## 3. 真实场景清单（设计必须覆盖）

| 场景 | 界面该做什么 |
|---|---|
| 第一次打开、没登录过 | 明确引导点「登录」，不要显示一堆接口异常 |
| 登录态还有 3 小时 | 胶囊显示剩余时间；剩不到 2 小时给橙色提醒 |
| 列表几百条、能报的只有几条 | 默认「全部」，支持关键词 + 状态 + 时间组合（默认不筛掉已报名，避免用户以为活动消失） |
| 活动还没开放 | 「距开放」每秒走字，让人知道程序在等 |
| 开放那一刻 | 忙碌态清晰（按钮禁用 + 进度感），别让人以为卡死 |
| 抢成功 | 强反馈（绿）+ 提示去活动页确认一眼 |
| 没抢到 | 强反馈（红）+ 具体原因 + 下一步建议 |
| 同一报名开放时刻的多场活动 | 按活动举办起止时间判断：不重叠可同时加入；重叠时提示只能选其中一场 |
| 不同报名开放时刻的多场活动 | 可以提前加入计划，按各自开放时刻依次等待；举办时段冲突仍要阻止 |
| 计划部分成功 | 每场保留自己的成功、失败、已报名或取消状态，计划显示部分完成 |
| 锁屏/最小化回来 | 状态仍准确，不能停在「正在抢」的假象 |
| 断网 | 说清是网络问题，不要笼统写「失败」 |

## 4. 信息架构（UI-B 已落地：新工作台）

### 宽档（窗口 ≥ 1040）

```
┌────────────────────────────────────────────────────────────┐
│ [品牌] [北京时间] [登录胶囊] [手机]  │ [刷新] [设置] [帮助] │
├────────────────────────────────────────────────────────────┤
│ 横幅区（优先级：组件缺失 > 条款未同意 > 断网 > 刚睡眠 > 登录 > 时间）│
├────────────────────────────────────────────────────────────┤
│ 左：时间轴（竖线节点 + 四层卡片 + 类型标签 + 筛选）│ 右：计划栏（点阵屏 + 路线图 + 主按钮）│
│                                                    │ 开始前提醒（如有）                  │
├────────────────────────────────────────────────────────────┤
│ 运行记录（可收起/展开）                                        │
└────────────────────────────────────────────────────────────┘
```

### 中档（720–1039）

- 只显示时间轴列表（左，四层卡片），右侧计划栏换成**底部计划条**：已选 N 场 + 查看计划 + 开始/禁用；列表第三层按容器宽于 `45rem` 与否在一行四格与两行两格间自动切换
- 顶栏按钮只留图标（刷新/设置/帮助）；「我的二课」留图标加「二课」两个字；演示模式下北京时间只留时刻数字，收起「演示时间」字样
- 计划运行中，计划条副行跟计划栏倒计时每秒同步；是倒计时（带 时:分 数字）时用 16px 琥珀等宽数字，说明句与其余状态照旧次要字色
- 电脑窗口最小 720 宽，贴半屏落在这一档；宽度不到 800 时品牌名只留标志（读屏仍可读）
- 有计划条且有开始前提醒时，底部不给直接"开始"，只给"查看计划"并写提醒原因
- 计划条四态（草稿 / 修改中 / 运行中 / 结果）与计划栏同源，见 §5.19；结果态不给「开始」。

### 窄档（< 720）

> 电脑窗口最小 720 宽，这一档目前到不了，样式保留。

- 同中档，时间轴竖线贴左、开放时刻挪到节点上方一行；卡片第二层不换行，放不下时省略截止时间，不显示「下一场」标签；第三层两行两格（2026-11-24 起替代原表格行收窄描述，见 §5.22）
- 再收起北京时间字样、搜索框缩短
- 详情卡铺满并去掉指示箭头；活动简介 `?` 浮层照常可用（手机态见 §5.23）

### 矮档（高 < 660）

- 点阵屏缩到 13rem
- 计划栏内部可滚动，主按钮固定底部；时间轴列表可顺畅滚动

### 手机页（独立流程）

- 配对成功后显示"Admit"顶栏 + 连接状态 + 刷新按钮
- 活动列表照时间轴呈现（规则同窄档：节点规则一致、四层卡片、第三层固定两行两格、带类型标签；「已开放」与倒计时用中性灰，10 分钟内与下一批用琥珀；第一批不做简介浮层，见 §5.22 / §5.23）
- 核对计划（电脑同意过条款 → 手机只读）
- 开始前四种重新登录路径（见 §5.9）
- 说法与电脑同一套（"重新登录"/"直接提交"/"页面点击"）
- 已选或已报名场次缺少举办时间时手机开始前就拦，口径同决策 004 与电脑 validate_plan

### 组件与状态矩阵（UI-B 已落地）

| 组件 | 状态 |
|---|---|
| 登录胶囊 | 未登录 / 检查中 / 已登录 · 上次校验 HH:MM / 自动登录中 / 登录已失效 / 暂时无法确认 / 等同意条款 |
| 登录详情 · 预计有效 | 有锚点「约到 HH:MM（按登录后 10 小时估，以学校为准）」/ 跨天「约到明天 HH:MM…」/ 无锚点「不知道（这次登录不是在本工具里完成的）」/ 时钟不可用「北京时间校准后再估」/ 估算过点但学校有效「已过预计时间，学校仍确认有效」；只作提示，不参与放行、拦截或过期判定（决策 006 修订 2026-11-09） |
| 时刻表行（时间轴卡片） | 竖线时间轴节点（已开放 / 下一批 / 等待 / 待公布）+ 固定四层卡片（默认 / 选中 / 时段冲突 / 不可加入 / 已报名含取消 / 错过了 / 空列表；2026-11-24 起由 §5.22 替代） |
| 筛选条 | 搜索框与状态胶囊常驻；其下常驻胶囊条——开放时间 / 签到 / 签退 / 活动类型四个胶囊（名称 + 当前值 + 箭头），点开小菜单选择，生效胶囊变蓝带 ×，任一生效时行尾「全部清除」；排序不算筛选，是列表右上角的切换按钮（2026-11-28 起替代「更多筛选」折叠面板，见 §5.22） |
| 空态 / 加载与刷新反馈 | 首次加载时间轴骨架 / 已有列表刷新顶部细进度条与刷新失败内联重试（不丢旧行与勾选）/ 筛选后空 / 学校返回 0 场 / 无旧列表加载失败 / 程序组件缺失（横幅优先；2026-11-24 起由 §5.25 替代） |
| 计划栏阶段 | 草稿·没选(禁用开始) / 草稿·已选 / 草稿·有提醒 / 等开放(琥珀倒计时) / 修改中 / 提交中(红色倒计时) / 结果(大数字) |
| 计划条（中窄档底部） | 草稿 / 修改中 / 运行中（沿用倒计时）/ 结果（结论标题与副行，不给开始），与计划栏同源 |
| 结果分类 | 已报名(绿) / 名额已满(中性) / 待核对(中性) / 错过了(红，电脑睡眠盖住开放时刻且没提交) / 未成功(红) / 登录失效(红) |
| 设置抽屉 | 四组导航：高级功能 / 自动加入 / 登录 / 程序（随滚动标出当前所在段）；高级功能「一项一行」；自动加入为开关、类型、护栏、前提与四句说明（2026-11-29 起，见文末「按规则自动加入」）；登录组为「失效后自动登录 · 还差 N 步」两步清单（含登录恢复，2026-11-24 起由 §5.24 替代）；程序组组合为单张卡片（含关闭窗口、更新、数据、条款与飞书提醒，2026-11-24 起由 §5.24 替代） |
| 帮助面板 | 三步说明 + 快捷键 + 页脚「重看引导」「知道了」 |
| 横幅 | 单次只一条，优先级：组件缺失 > 条款未同意 > 断网 > 刚睡眠 > 登录问题 > 时间问题 > 工具已经开着（第二份启动唤回时）> 自动加入通知 > 旧数据迁移；一次性通知「知道了」，持续问题「收起」（收起后顶栏留提示点，条款未同意与运行环境出错不可收起；2026-11-24 起由 §5.25 替代，2026-11-29 补自动加入通知） |
| 窗口出口 | 最小化(默认焦点) / 直接关闭 / 隐藏到后台；计划运行中退出要二次确认 |

**「需要更新」一档（2026-11-12）**：主程序升级后，装好的旧单体组件包会变成 `status=outdated`（与文件损坏的 `failed` 分开）。两处都显示状态 chip「需要更新」，标题行的按钮改叫「更新组件」，说明写「主程序已升级，组件需要随新版本更新」，并说明重装后配对与已存账号密码都不用重来。这一档不显示「加载失败」，也不引导去「重新导入组件包」；导入旧版本 ZIP 仍会拒绝。启用过的组件会在程序启动后自动更新一次，没启用的停在「需要更新」等用户点。

设置抽屉接口（2026-11-07 落地）：组件状态来自 `advanced_features_state`，动作为 `download_advanced_feature(key)`、`cancel_advanced_feature_download(key)`、`enable_advanced_feature(key)`（装好未启用时的「启用」，不打开导入弹窗）、导入弹窗用的 `inspect_advanced_component` 与 `install_advanced_feature`；组件位置与打开文件夹只走电脑端专用接口 `advanced_component_location(key)` 与 `open_advanced_component_dir(key)`，不进快照。手机访问的「配过对没有」= `phone_access_state.paired_count > 0` 或布尔 `live_session`（配对码、二维码、「手机已连接。配对码已换成新的…」那条绿条、「再配一台」与详情卡的配对行照旧看这一个）。「现在连着没有」读 `phone_access_state.link`（五种取值：没开启为 `off`，开启后还没有人来过为 `waiting`，最近一次来访距今小于 2 分钟为 `connected`，达到 2 分钟为 `disconnected`，时钟不可用为 `unknown`；阈值在 `domain/phone/phone_rules.py` 的 `PHONE_IDLE_DISCONNECT_S = 120`）与 `last_contact_ago_s`（最近一次来访距今的秒数，还没有来访时为 `null`）；`link` 没给或为 `unknown` 时退回「配过对 / 有活动会话」的两档旧规则，老快照下界面一字不变。设置抽屉的手机 chip、顶栏的手机标识与手机详情卡共用 `features/phone-access/state-link.js` 的 `phoneLinkView`，规则见「手机连接状态」小节。登录恢复读 `credential.saved`、`credential.staged`、`credential.staged_hint`（只用这一次的账号提示，不含密码）与 `credential.paused`（学校拒绝已保存的密码）；「只用这一次」经 `prepare_phone_relogin` 只进内存，「保存到本机」经 `save_relogin_credentials`。

**组件状态机**（2026-11-15 落地）：两个组件行（手机控制、验证码识别）在界面上走同一台状态机，代码共用一台纯函数状态机与一个行绘制函数——`features/components/state-machine.js` 的 `componentState`（纯函数，不碰 DOM、不发请求、不读时钟）与 `features/components/view-row.js` 的 `paintComponentRow`（画两行共有的主按钮、取消按钮、没装块、导入兜底、进度块、位置两行、红条、读状态说明与「重试」）；两行的认阶段 `phonePhase` / `ocrPhase` 是薄适配，名字、参数、返回值不变，行与行的差别由各自的 spec 常量与调用方算好的文案保留。

| 状态 | 触发 | 去向 | 屏上显示 |
|---|---|---|---|
| missing 没装 | 快照里没有这个组件，也没在下载 | 点主按钮 → downloading | 主按钮「下载并安装」（下载失败过改「重新下载」）；出现「没装」块 |
| downloading 下载中 | `download.state = downloading` | 下载完 → verifying | 状态句「下载中 x / y MB」；进度条给百分比；标题行右边只有「取消」 |
| verifying 校验中 | `download.state = verifying` | 通过 → enabled / disabled；失败 → 安装前的状态 + 红条 | 主按钮变「校验中…」并禁用；进度条打满 |
| checking 检查中 | 组件事务锁被别的进程占着，还没有结论 | 有结论 → 上面某一条；满 30 秒 → timeout | 状态句「正在确认组件状态…」（有缓存结论的行只留原来的字，只把圆点变蓝）；所有动作按钮收起 |
| outdated 需要更新 | `status = outdated`（主程序升级后旧组件包） | 点「更新组件」→ downloading | 主按钮「更新组件」；状态句「需要更新」+ 下面一行小字说明哪件事不用重做 |
| broken 加载失败 | `status = failed`（文件不完整） | 点「重新安装」→ downloading | 主按钮「重新安装」；状态句「加载失败」+ 下面一行深红小字「组件文件不完整。重新安装不会动你的账号和设置。」 |
| enabled 可用且启用位开着 | ready 且启用位开，或手机行正在跑 | 关掉 → disabled | 手机行跟着连接状态写「手机已连接」「等手机连接」「已断开 · N 分钟前」；识别行写「已启用 · 版本 x」 |
| disabled 在本机但没启用 | available 且启用位关 | 点「启用」→ enabled | 手机行标题行放「启用手机控制」；识别行写「已装好还没启用」，标题行放「启用」 |

三条已定的规则：检查中不假装在下载（进度块收起，也不显示成没装）；取消下载直接回到没装，界面上不留「已取消」这句话；安装失败回到安装前的状态，多一条红条说明。各状态的颜色（状态句深色、圆点亮色、小字与红条各自一档）见「设置里的组件行」小节。

读状态是一份派生事实（`probe`），只有四种取值，界面据此决定收起按钮还是给「重试」：`waiting` 等锁、还没有结论——写「正在确认组件状态…」，有缓存结论的行保留原来的字；`timeout` 等锁满 30 秒——写「另一个窗口正在安装或更新组件，已等 30 秒」；`unreadable` 暂时读不到组件状态——写「暂时读不到组件状态」；空表示读到了结论。`waiting`、`timeout`、`unreadable` 期间不给主按钮与「启用」（那几下点下去也装不上），`timeout` 与 `unreadable` 另给「重试」，面板忙时「重试」禁用。说明元素带 `data-probe`，样式与测试按它认档。30 秒这个数与 `local/domain/components/component_rules.py` 的 `COMPONENT_CHECK_TIMEOUT_S` 同口径，但两边算法不同（那边按等待起点算，这边按这一次点「重试」的起点算），改一处要一起改。

「重试」记下点下去那一刻这一行的 `lock_wait_s` 作为起点，再取一次快照；下一次快照里这一行读到结论（`probe` 为空）就把起点清掉。自动再取快照只在有行处于 `waiting` 时进行，`timeout` 与 `unreadable` 不自动轮询，交给用户点。

坏了不再走本机重新导入：标题行不再有「重新导入组件包」，两个组件的坏档都收成一个「重新安装」走同一条在线下载；导入弹窗的入口只剩下载失败后那句里内联的链接（上面「需要更新」一档里提到的那个按钮按此理解）。

**设置里的组件行**（2026-11-15 落地）：两张卡的标题行照 design/prototype/workbench-2026-11 的 AdvCheck.dc.html、AdvBroken.dc.html 等画板改成「一项一行」——一行标题里放图标、名称、名称下面一行「圆点 + 一句话状态」、右边至多一个主按钮、最右一个展开箭头；进度条长在标题行下面；需要说明时标题行下面还有一行小字（深红、琥珀、绿或灰）；真正的错误才给一条红条；其余（说明、大小、位置、导入兜底、通道、配对码、地址、再配一台、关闭确认）都收进展开区。手机访问默认展开，验证码识别默认收起。

- 一句话状态与按钮由 `features/components/state-row.js` 的 `rowHead` 按状态算出（纯函数，不碰 DOM、不发请求、不用定时器、不读时钟），落 DOM 由 `features/components/view-row.js` 的 `paintComponentRow` 做；两行共用同一份推导，行与行的差别由各自的 spec 与调用方算好递进来。
- 圆点颜色含义固定：灰没装或没开、蓝正在做、绿能用、琥珀要留意、红坏了；读不到组件状态时只把圆点变琥珀（`amber-dot`），文字照原状态写。清单在 `ROW_TONES`。
- 同一时刻只亮一只按钮：标题行右边那格放的就是当下唯一能做的事（没装「下载并安装」、下载失败过「重新下载」、需要更新「更新组件」、坏了「重新安装」、下载中「取消」、校验中「校验中…」、等锁超时或读不到「重试」、手机行「启用手机控制」「开启」「关闭手机访问」、识别行「启用」），其余按钮连位置一起收起，不摆一片灰掉的按钮。
- 小字与红条分工：提醒而不是错误的写标题行下面那行小字（需要更新的「主程序升级了，组件要跟着换」、坏了的「组件文件不完整。重新安装不会动你的账号和设置。」、读不到的「暂时读不到组件状态」、刚装好与刚启用的结果）；真正的错误（下载没完成、开启失败、启用失败）才用红条。坏档那句不再出现在红条上。
- 进度条只在下载中与校验中出现：下载中给百分比与「下载中 x / y MB」，校验中打满；安装中没有进度条，只有状态句「正在安装组件…」。
- 展开区的箭头 `aria-expanded` 跟着开合走，收起时只收容器，不动里面各块自己的显隐；点「关闭手机访问」会先把手机那一行展开再给确认块，别让用户点了没反应。
- 不编数字：代码里没有下载前就能拿到的大小，没装时只写「没装」，不写「约 N MB」；版本号拿不到时只写「已启用」。
- 缺 Cloudflare 自己的组件包（`cloudflared`）时标题行照常给「开启」，补装入口是展开区里那只「安装/更换组件包」（`#btn-phone-package`，打开导入弹窗）——补装入口不能因为没有第二个按钮位就被藏掉；开不起来的原因（隧道自己断开、端口被占）写在标题行下面那条红条里——它和「下载没完成」是同一种红条（粉底、`role=alert`），因为两者都是「这次出错了」；标题行下面那行小字只描述持续的状态（需要更新、坏了、读不到）。
- 颜色照原型分两层：状态句用深一档的绿、琥珀、红（对比度都在 6 附近），圆点仍用亮色；标题行下面那行小字用更深的红（`#8a2a20`）。这类写在样式表里的东西测试环境看不到，改样式后用证据目录里的 `shots.py` 在 Edge 里读真实字色核对。
- 给样式与下一小批用的挂点：标题行外层是 `adv-s` 加颜色档（`blue`、`green`、`amber`、`red`、`dotamber`，等手机连接时另加 `blink`），小字是 `adv-n` 加颜色档，元素上带 `data-state`、`data-link`、`data-probe`。

**手机连接状态**（2026-11-15 落地）：设置抽屉的手机 chip、顶栏的手机标识与手机详情卡共用同一份推导——`features/phone-access/state-link.js` 的 `phoneLinkView`（纯函数，不碰 DOM、不发请求、不用定时器、不读时钟）。它只管「现在连着没有」；「配过对没有」仍由 `features/phone-access/state.js` 的 `phoneLinkedNow` 判断，配对码、二维码、绿条、「再配一台」与详情卡的配对行一处没换。

| 状态 | 触发 | 去向 | 屏上显示 |
|---|---|---|---|
| off 没开 | 手机访问没在跑 | 打开 → waiting | 顶栏标识收起；抽屉 chip「未开启」；详情卡小 chip「未开启」、大字「手机访问未开启」 |
| waiting 等手机连接 | 开着，手机还没来过 | 手机一来 → connected | 抽屉 chip 与顶栏标识「等手机连接」（顶栏是琥珀底、手机图标慢闪）；详情卡小 chip「等连接」、大字「等手机连接」 |
| connected 已连接 | 最近一次来访距今不到 2 分钟 | 手机 2 分钟没来 → disconnected | 抽屉 chip 与顶栏标识「手机已连接」（顶栏绿底）；详情卡小 chip「已连接」（ok 语气）、大字「手机已连接」 |
| disconnected 已断开 | 最近一次来访距今满 2 分钟 | 手机又来了 → connected | 抽屉 chip 与顶栏标识「已断开 · N 分钟前」（中性）；详情卡小 chip「已断开」（不加颜色档）、大字「已断开 · N 分钟前」 |

两条新转移就是上表里的两行：已连接 → 手机 2 分钟没来 → 已断开；已断开 → 手机又来了 → 已连接。秒数是空的（服务端还没记到过来访）时只写「已断开」，不留一个空的「· 」。

顶栏标识还有一种与连接无关的样子：手机访问正在开启或正在停止时，标识写「正在开启…」/「正在停止…」，灰底、前面挂一个转圈（`#phone-badge-spin`），不带任何颜色档——这时说的是过程，不是连接状态。读屏名称随样子变（`aria-label` 写成「正在开启…，查看详情」「手机访问已开启，等手机连接，查看详情」这类），元素上写 `data-link` 给样式与测试用。

手机详情卡：小 chip（`#phone-pop-chip`）按上表，右上小标（`#phone-pop-cap`）写「长期地址」或「临时地址」，大字写同一个标题；副句按状态写（等连接「用手机扫码打开页面，再输入配对码」、已连接「在手机上能看活动、开始和停止计划」、已断开「手机一段时间没来访问，不算出错；手机回来会自动变成已连接」）；行分通道、地址（去掉协议头）、配对（已配过写「N 台手机」，只有活动会话而没配过对写「有手机连着」；没配过对写配对码「m:ss 后换新」或「在设置里看配对码」）与「手机最近访问」（`last_contact_ago_s` 的人话，没有数字写「—」）；底部提醒随通道走（临时地址会变，程序退出手机就打不开）。

后端没给 `link`、给 `unknown`，或开着却给了 `off` 时退回旧的两档规则（配过对或有活动会话就是「手机已连接」，否则「等手机连接」），老快照下界面一字不变。

两台状态机各在自己的文件里导出一份冻结的状态清单：`componentState` 这台导 `COMPONENT_STATES` 与 `COMPONENT_PROBES`，手机连接这台导 `PHONE_LINK_STATES`；测试拿一份输入网格断言推导只会返回清单里的值，看一处就知道这台机有哪些状态。

**已知未落地**（UI-B b-amendment）：
- 手机页第 10 节整页视觉重排（顶栏菜单、点阵屏卡、页签、弹层化、结果分类计数）
- 待核对卡片"打开活动页"按钮（后端无接口）
- 刷新核对只刷新列表看 signed，不走 getJoinInfo（架构方案定）
- 密码错一次就停只部分落地（login_relay.py 禁改）
- 筛选空态标题沿用旧说法（测试已钉住）
- 条款正文里 3 处"直发"（条款正文必须与 docs 一致）

## 5. 接口契约（权威，按此实现）

页面通过 `window.pywebview.api.*` 调后端，通过 `window.onBackend.*` 收事件。
**数据类调用是异步的**：方法立刻返回 `{ok:true, queued:true}`，结果由事件推回。

### 5.1 方法

| 方法 | 参数 | 立即返回 | 结果从哪来 |
|---|---|---|---|
| `bootstrap()` | — | `{version, prefs, help, login:{session_present, session_expired, hours_left}, busy, terms:{version, accepted_version, accepted_at}, migration:{moved, login_failed, other_failed} 或 null}` | 直接返回（同步，别当异步用）；`terms` 缺 `version` 即条款状态未知。`migration` 只在本次进程启动时真发生过旧数据迁移才有 `{moved, login_failed, other_failed}`（`moved` 为搬入文件数，`login_failed` 为 session.json / storage_state.json 是否有迁移失败的，`other_failed` 为 ui.json / grab.log 是否有迁移失败的；每个文件单独尝试，一个失败不影响其余），没迁移为 `null`；只给桌面横幅与运行记录，不进手机快照 |
| `help()` | — | `{title, subtitle, steps:[{no,title,text}], note}` | 直接返回 |
| `front_ready()` | — | `{ok:true}` | 直接返回（可选调用，冒烟用） |
| `check()` | — | `{ok:true, queued:true}` | `onBackend.check` |
| `list_activities()` | — | `{ok:true, queued:true}` | `onBackend.activities` |
| `login()` | — | `{ok:true}` 或 `{ok:false, text}` | `onBackend.done`（`kind:"login"`） |
| `grab(activity_id, name, at, headed)` | `at` = `YYYY-MM-DD HH:MM:SS` 或空串；`headed` = bool | 同上 | `onBackend.done`（`kind:"grab"`） |
| `start_plan(items, headed)` | `items` 为活动对象数组，至少含 `id/name/sign_start/act_start/act_end`；`headed` = bool | `{ok:true, queued:true, plan_id}` 或 `{ok:false,text,conflicts?}` | `onBackend.plan`、`onBackend.task`、`onBackend.plan_done` |
| `cancel_task(plan_id, task_id)` | 两个字符串 | `{ok:bool, text?}` | `onBackend.task` |
| `cancel_signup(activity_id)` | 一个活动 id 字符串；必须是当前列表缓存里已报名的活动，否则 `not_in_list` | 同步返回（不排队），`{ok, kind, reason?, message?}`：`kind` 为 `cancelled` / `refused`（带学校原话 `message`）/ `unknown` / `precheck_failed`（带 `reason`）/ `busy`（带 `reason` 与 `message`）；条款未同意时为 `precheck_failed` + `reason:"terms_required"` 并带 `ok`/`error`/`text` | 只在界面点「确认取消报名」时调用，一次一场；成功后后端发 `onBackend.activities`（`request_id` 为空）推新快照。电脑端专用，手机页不得调用 |
| `stop_plan(plan_id)` | 计划 id | `{ok:bool, text?}` | `onBackend.task`、`onBackend.plan_done` |
| `stop()` | — | `{ok:bool, text?}` | 兼容旧 UI：停止当前计划或单活动任务 |
| `open_data()` | — | `{ok:true}` | 直接返回 |
| `save_prefs(patch)` | 对象，浅合并写入统一数据根下的 `ui.json`（先确保数据目录存在） | `{ok:true}` | 直接返回 |
| `save_feishu_webhook(url)` | 机器人地址字符串；空串表示清空 | `{ok:true, url, text}` 或 `{ok:false, error, text}`，`error` ∈ `bad_url` / `config_unreadable` / `write_failed` | 直接返回；只写 `config.json` 的 `feishu_webhook`，其他键原样保留；源码运行写 `local/config.json`，安装版与独立 EXE 写数据目录里的 `config.json`，升级不丢，启动时会把旧版本目录或程序旁的地址迁过来 |
| `test_feishu_webhook(url)` | 同上 | `{ok:true, text}` 或 `{ok:false, error, text}`，`error` ∈ `empty_url` / `bad_url` / `send_failed` / `rejected` / `bad_reply` | 直接返回；走既有 webhook 适配器发测试消息，核对飞书业务码（`code`/`StatusCode` 为 0 才算发出），失败原因不回显地址 |
| `accept_terms(document_version)` | `document_version` = 用户实际读到的内嵌全文版本（`#dlg-terms-document-version`，如 `2026-11-03-r4`） | `{ok:true, terms:{version, accepted_version, accepted_at}}` 或 `{ok:false, error:"terms_version_mismatch", text, terms}` / `{ok:false, text}`（如 prefs 锁竞争） | 直接返回（本机桥接，不进学校 API） |
| `withdraw_terms()` | — | `{ok:true, terms:{version, accepted_version:null, accepted_at:null, withdrawn_at}}` 或 `{ok:false, text}` | 直接返回；后端会检查 `terms_withdrawn_eligible()`（计划 running/ready 时拒绝） |
| `relogin_begin(source)` | `source ∈ {"manual", "auto", "phone"}` | `{ok:true}` / `{ok:false, text}` | `onBackend.done`（`kind:"login"`），`source` 会附在 done 事件里 |
| `relogin_cancel()` | — | `{ok:true}` / `{ok:false, text}` | 停止当前自动登录尝试 |
| `check_update()` | — | `{ok:true, queued:true}` | `onBackend.update_status` |
| `open_release_page()` | — | `{ok:true}` | 直接返回（打开固定 Release 网页） |
| `set_close_action(action)` | `action ∈ {"minimize", "quit", "hide"}` | `{ok:true}` / `{ok:false, text}` | 直接返回，写 ui.json `close_action` 字段 |
| `set_hide_window(value)` | `value: bool` | `{ok:true}` / `{ok:false, text}` | 直接返回，写 ui.json `hide_window_on_start` |
| `get_update_status()` | — | `{state, version, checked_at}` | 直接返回（读后端内存快照，不触发新检查） |
| `get_terms_status()` | — | `{version, accepted_version, accepted_at, withdrawn_at}` | 直接返回（只读查询，不进学校 API） |
| `window_visibility()` | — | `{hidden: bool}` | 直接返回（只读：窗口是否藏在托盘里，界面自动刷新活动列表前问一次；不带别的字段、不进学校 API） |
| `autostart_state()` | — | `{enabled, status, mode, feishu}`：`status` ∈ `off` / `ok` / `rewrite`（启动项指错，后台启动会自己改回）/ `moved`（独立版被挪走）/ `unsupported`（源码运行）；`mode` ∈ `installed` / `standalone` / `source`；`feishu` 是有没有配飞书提醒 | 直接返回（读偏好与启动项，不进学校 API） |
| `set_autostart(on, confirmed)` | `on` = bool；`confirmed` = bool（用户已在确认框里点过「打开自动启动」） | `{need_confirm: true}`（第一次打开且未确认）或 `{ok:true, state:{...}}`（同 `autostart_state`）；不支持时 `{ok:false, text}` | 直接返回，写 `ui.json` 的 `autostart`；源码运行固定拒绝，文案「源码运行时不支持」 |
| `fix_autostart_entry()` | — | `{ok:true, state:{...}}` 或 `{ok:false, text}` | 直接返回（`status` 为 `moved` 时才由界面给入口；源码运行同样拒绝） |
| `unfinished_plan_notice()` | — | `{rows:[{id, name, sign_start, open_text}], count, text}` | 直接返回（读数据目录的 `plan_unfinished.json`；没有记录时 `rows:[]`、`count:0`） |
| `dismiss_unfinished_plan()` | — | `{cleared: true}` | 直接返回（清掉记录，横幅不再出现） |

> `bootstrap()`/`help()`/`get_*()` 系列是唯一可以同步返回的；其余异步。
> `relogin_begin` 仅在 `login.result ∈ {valid, expired}` 时可用（有真实会话才自动登录）；`source="auto"` 由后端自动发起（等开放前 100 秒内或开放时），前端只显示胶囊"自动登录中"，不弹浏览器。
> 关掉「重新登录」对话框时，`relogin_cancel` 只取消用户自己发起的那一场，或电脑自动登录已转人工（等用户输验证码）的那一场；对话框接上的是电脑自己正在做的静默自动登录（中继 `origin=auto`、`live`、未转人工）时，关掉只收对话框，不取消这一场。
> `withdraw_terms()` 在计划 running/ready 时必须拒绝并返回明确原因（计划运行中不可撤回同意）。
> `cancel_signup` 的流程：点「取消报名」只展开确认块（不调接口）；点「确认取消报名」才调用。忙碌（计划运行、正在刷新、有任务在运行、另一场取消中、程序关闭）时不起 worker，直接返回 `busy`。结果以学校复查为准（`getJoinInfo`），回包只作参考；取消期间刷新与开始计划都被挡住（决策 016 X3）。

### 5.2 事件

| 事件 | 载荷 |
|---|---|
| `onBackend.log(line)` | 字符串，脚本原话，可能带 `[X]` `[i]` `▶` 前缀 |
| `onBackend.activities(payload)` | `{ok:true, items:[...]}` 或 `{ok:false, text, items:[]}` |
| `onBackend.check(payload)` | `{ok, hours_left, session_present, session_expired, text, reason, hint, result}`；`reason` 是输出中第一条 `[X]` 来源行（附加字段），`result ∈ {valid, expired, unknown, none}`（附加字段，见 §5.9） |
| `onBackend.done(payload)` | `{ok, code, reason, label, kind}`，`kind` 是 `"login"` 或 `"grab"` |
| `onBackend.plan(payload)` | `{plan_id, status, tasks:[{task_id,activity_id,name,sign_start,sign_end,act_start,act_end,signup_mode,retry_for_s,max_attempts,status,…运行时 detail}]}`；任务快照携带模式、策略与真实 checkpoint（见 §5.10） |
| `onBackend.task(payload)` | `{plan_id, task_id, activity_id, name, sign_start, sign_end, signup_mode, retry_for_s, max_attempts, status, ok?, code?, reason?, detail?}`；提交中/终态另带 `run_started_at/page_opened_at/watch_started_at/retry_deadline/attempts/last_reason/stop_reason` |
| `onBackend.plan_done(payload)` | `{plan_id, status, ok, summary}`；`status` 为 `completed` / `partial` / `failed` / `stopped` |
| `onBackend.relogin(payload)` | `{source, state ∈ {"begin", "done", "auto_done"}, ok?, text?}`；`source ∈ {"manual", "auto", "phone"}`，`state="auto_done"` 时带 `auto_success:bool` 和失败原因 |
| `onBackend.update_status(payload)` | `{state ∈ {"idle", "checking", "up_to_date", "outdated", "prerelease", "no_release", "error"}, latest_version?, current_version, checked_at?, download_url?, text?}`；前端七态推进按钮据此渲染 |
| `onBackend.terms_changed(payload)` | `{version, accepted_version, accepted_at, withdrawn_at}`；撤回同意或同意同版后发出，前端据此更新横幅和所有条款门禁 |
| `onBackend.window_close_ask(payload)` | `{plan_running, default_action, tray_ok, phone_running, phone_live, waiting_count, next_batch_at}`；用户点窗口关闭、后端挡下关闭时推送，界面据此打开关窗三选。`waiting_count` 是还没提交的场数（`queued`/`waiting`），`next_batch_at` 是最近一批开放的北京时间 `HH:MM:SS`。这两个字段**只增不改**：旧载荷缺字段时界面退回不带数字的说法（「还没提交的场次」「正在运行」），业务时钟不可用或拿不到批次时 `next_batch_at` 为空串 |
| `onBackend.second_open(payload)` | `{at}`，`at` 为业务时钟秒或 `null`；第二份启动被挡下、已唤回本窗口时发出。前端显示 note 档横幅「工具已经开着。」直到点「知道了」，并写运行记录「又打开了一次，已切回这个窗口」；界面不用 `at`，记录时刻由本窗口业务时钟盖 |
| `onBackend.phone_state(payload)` | `{mode ∈ {"active", "inactive"}, paired?, url?, error?, message?}`；手机页独立流程状态（配对/核对/重新登录） |

约定：
- **条款同意门**（验收条款，版本 `2026-11-03-r4`；界面规范见 `design/specs/terms-consent.md`）：`bootstrap.terms` 缺 `version` 即状态未知（fail closed，本地不许乐观解锁）；未同意或未知时登录、活动列表与报名计划的学校动作停用——后端 `_terms_gate` 与前端横幅双重拦截，demo 豁免不变。条款门下的登录详情卡改显示「暂停检查」与「同意条款后才会检查登录状态」，底部只留一只「查看条款」，两只学校动作按钮收起（仍按本清单禁用）；登录过的人才多一行「已保存的登录 / 还在，不会删除」，条款状态未知时标签写「等确认条款」。`accept_terms(document_version)` 只接受与 `TERMS_VERSION` 严格相等的字符串，校验发生在写入之前：无参、空值、非法类型或不同版本返回 `error:"terms_version_mismatch"` 且**零写入**；prefs 锁竞争沿用 `prefs_busy`。条款决定先于首次欢迎与五步引导（延后到同意后只继续一次，绝不写 `tour_version`）；三个条款面（首次说明框、条款更新框、全文阅读器）打开时 document 级 Enter/Esc/Ctrl+F/斜杠/F5 不穿透背景（原生 Tab 与重载保留），保存中的 Esc 被 `cancel` 拦下；已同意同版从「设置 → 条款与隐私」打开为只读查看（只有「关闭」，零写入、零学校加载）。首次说明框、条款更新框与全文阅读器的打开时机及 ×/Esc 语义见 `design/specs/terms-consent.md`。全文阅读器排版为三层 DOM：固定标题区、唯一滚动阅读区（反馈与「重新确认状态」在阅读区内，非空反馈回顶不移焦点）、固定底栏（同意态为勾选＋「暂不使用」＋「同意并继续」，只读态为「关闭」，可点盒 ≥36px）；窄窗顶栏换行不越界同属本契约——**结构与具体尺寸只写在 `design/specs/terms-consent.md`**，本文件不复制数值。
- **登录四态**（验收条款，2026-10-26 起取代旧的「三态/校验失败即过期」口径）：「没有登录」= `session.json` 不存在、无法解析或缺少 `token`（`session_present:false`，按钮显示「登录」，胶囊「未登录」）；只有学校接口明确返回 4001/失效才是「登录已过期」；网络异常、超时、组件缺失与认不出的失败一律「暂时无法确认」，不得诱导重新登录，也不得撤销已保存的会话。`hours_left=0` 不能单独代表首次未登录；缺 token 时 `hours_left` 必须为 `null`，不得按 `saved_at` 报假的小时数。四态由 `login_state()` + `_check_result()` 统一产出，`bootstrap` 与 `check` 载荷口径一致。
- **check 归因看来源行**（验收条款）：`reason`/`hint`/`result` 都基于输出中第一条 `[X]` 来源行判定，失败输出末尾的「请重新登录」指引不得参与归因——HTTPError、URLError、超时、接口异常和认不出的失败一律 `unknown`，只有 4001/明确身份验证失败是 `expired`；网络异常不得转化为重新登录提示。`_do_check` 捕获 worker 启动/解析异常并保证发出一次 `unknown` 结论。
- `grab` 的 `ok` 由后端从输出里判断（含「报名成功」且退出码 0），`reason` 已去掉 `[X]` 前缀的来源行。
- `login` 的 `ok` 只看退出码；成功后**前端自己调一次 `list_activities()`** 刷新列表。
- `reason` 里可能已经带「没抢到：」这种前缀，展示前请去重（`^\[X\]\s*`、`^没抢到[：:]`）。
- `start_plan` 在后端再次校验活动 id、报名开放时间、活动举办区间和重复项；前端预检只用于即时提示，不能代替后端校验。
- `sign_start` 只决定提交批次：完整时间戳相同的任务归为同一批并发启动；不同批次按时间顺序等待。
- `act_start` / `act_end` 只决定活动举办冲突。按半开区间 `[act_start, act_end)` 比较：
  `a.start < b.end && b.start < a.end` 才算重叠；起止相接暂不算重叠。字段缺失、非法或结束不晚于开始时，活动不能进入可执行计划。
- 冲突检查覆盖整个计划，不因活动属于不同报名开放批次而跳过；冲突时保留已有选择并返回冲突双方，不能自动替换。
- 每个任务都有稳定 `task_id`；单项失败、已报名或取消只更新该任务，其他任务继续。停止计划只取消尚未提交的任务。

### 5.3 活动项字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `index` | int | 后端序号，**不要拿来定位** |
| `id` | string | 活动 id，抢报名用它 |
| `name` | string | 活动名，可能 20+ 字 |
| `place` | string | 地点，可能为空 |
| `sign_start` / `sign_end` | string | `YYYY-MM-DD HH:MM:SS`，可能为空 |
| `act_start` / `act_end` | string | 活动举办起止时间；完整本地日期时间，任一缺失或非法都不能通过计划校验 |
| `signed` | bool | 是否已报名 |
| `cancel_allowed` | bool \| null | 详情 `qxbm` 映射：true 报后可退、false 报后不可退、null 没查到（决策 016）。列表接口不带，由详情补齐 |
| `can_sign` | bool \| null | 详情 `sfkybm` 映射，只映射不展示，不作冲突依据 |
| `checkin_required` / `checkout_required` | bool \| null | 活动是否要求签到/签退；接口字段未识别或无法归一化时为 `null`，不得当作无需 |
| `checkin_start` / `checkin_end` | string | 签到时间段（`YYYY-MM-DD HH:MM:SS`），来自详情接口 `qdkssj` / `qdjssj`；明确无需或未知时为空 |
| `checkout_start` / `checkout_end` | string | 签退时间段（`qtkssj` / `qtjssj`）；明确无需或未知时为空 |
| `attendance_source` | string | `list`（列表已带同等信息）/ `detail`（详情补充）/ `none`（都没有） |
| `attendance_state` | string | `ready`（详情已返回）/ `pending`（详情请求失败，下次刷新重试）/ `unknown`（未查询） |
| `sync_pending` | bool | 报名已确认但学校列表尚未同步；行内显示「报名已确认，学校列表正在同步」，该场不可再次选择 |
| `state` | string | 后端给的中文状态：`未开放` / `开放中` / `已报名` |
| `seconds_to_open` | int \| null | 距报名开放秒数；正数=未开放，≤0=已开放，null=时间未知 |
| `type` | string | 活动类型，来自 `hdlx`；缺失或空白时归一化为 `其他` |
| `description` | string \| null | 活动简介正文纯文本，来自详情 `hdms`（去首尾空白）；`""` 表示学校未提供，`null` 表示详情未同步 |
| `audience` | string \| null | 面向范围显示文字，来自详情 `mxfw`（去首尾空白）；`""` 表示学校未提供，`null` 表示详情未同步 |
| `audience_code` | int \| null | 面向范围类型代码，来自详情 `hdmxfw`（可转非负整数时保留，`0` 全校 / `1` 限分公司 / `2` 限年级 / `3` 年级+分公司，其余非负整数原样透传）；详情缺失或不可解析时为 `null` |

### 5.4 计划和任务状态

计划状态：`ready`（已校验）/ `running`（至少一个任务等待或提交）/ `partial`（有成功也有失败或取消）/
`completed`（全部结束且无失败）/ `failed`（全部任务失败）/ `stopped`（用户停止，未提交任务已取消）。

任务状态：`queued`（排队）/ `waiting`（等待报名开放）/ `submitting`（提交中）/ `success`（报名成功）/
`already_signed`（已经报过）/ `failed`（报名失败）/ `canceled`（已取消）。

活动可以同时满足“报名开放批次相同”和“举办时段不重叠”；前者允许并发，后者决定是否允许共存。
二者不能互相替代。

**报名结果的回写（2026-10-27 真实证据）**：任务终态为 `success` 或 `already_signed` 时，
活动列表的 `signed`、已报名计数、分组、行状态、复选框与冲突基线必须同时更新；成功场次从
下一次可执行选择集合移除，但任务卡、运行记录和计划结果保留。`unconfirmed`、`auth_unavailable`、
`failed`、`canceled` 一律不写 `signed`。学校列表返回 `signed=false` 时，本地已确认的成功在
120 秒同步窗口内保留并显示「报名已确认，学校列表正在同步」；超过窗口以学校列表为最终权威。

**已报名活动是冲突基线**：`signed=true` 的全量活动与本次选择按 `act_start`/`act_end`
半开区间比较，重叠阻止开始并提示「与已报名活动的举办时间重叠」；已报名活动缺少举办时段时
保守阻止（`signed_activity_time_unknown`），不静默放行。报名开放时间 `sign_start` 不参与冲突。

### 5.5 本地偏好（`data/ui.json`）

| 键 | 含义 |
|----|------|
| `welcome_seen` | 首次说明弹窗是否已看过 |
| `filter` | `{q, status:"all"\|"free"\|"signed", time:"all"\|"today"\|"week", sort:"open"\|"name", checkin:"all"\|"yes"\|"no", checkout:"all"\|"yes"\|"no"}` |
| `log_open` | 日志是否展开 |
| `headed` | 计划内任务是否显示浏览器窗口 |
| `retry_policy` | `{retry_for_s, max_attempts}`（§5.8） |
| `tour_version` | 已完成/跳过的引导内容版本（§5.11） |
| `tour_completed_at` / `tour_skipped_at` | 引导完成/跳过时刻（ISO 文本，立即落盘） |
| `last_started_at` / `last_heartbeat_at` / `last_closed_at` | 应用生命周期元数据（§5.11）；与界面偏好共用同一把持久化锁做原子读-合并-写 |
| `score_goals` | 「我的二课」按学期记的学校要求与我的目标：`{by_term: {"<学年> <学期>": {school: {total: 数字或 null, categories: {八类 key: 数字或 null}}, target: 数字或 null}}}`；键是学期下拉里的文字（如 `2026-2027 第一学期`），数值 0–200、最多一位小数，留空即不设；只用来算「还差几分」与画刻度，不参与任何学校判断（§6） |
| `autostart` | 登录后自动启动：`{enabled: bool, confirmed_at: "YYYY-MM-DD HH:MM:SS"}`（§5.26）；开关状态与启动项由后端核对，界面不自己记 |

### 5.6 签到/签退筛选与未知值边界（验收条款）

签到/签退是**活动要求字段**，不是「本人是否已签到/签退」；字段语义按下列条款验收，字段名与代码一致（`checkin_required` / `checkout_required`，取 `true` / `false` / `null`）：

1. **归一化只认明确别名**：`grab.py` 的 `CHECKIN_FLAG_NAMES` / `CHECKOUT_FLAG_NAMES` 命中且可解析才归一化；字段缺失、空值、未知字符串、未确认别名一律 `null`。`null` 表示「接口还没说」，不得降级为无需。
1a. **详情补充（2026-10-27 真实契约）**：列表接口的签到/签退字段全部为 `null`；`GET /rjyHd/getInfo/{activity_id}` 才返回 `sfxyqd` / `qdkssj` / `qdjssj` / `sfxyqt` / `qtkssj` / `qtjssj`。`grab.py` 在**单次列表加载内**按活动 id 去重、并发上限 4 读取详情（每次刷新是一次新的 list 进程，进程内缓存只保证同一场不重复请求）；列表原始字段若已含同等信息优先使用；单场详情失败只标 `attendance_state=pending`，不影响整张列表。`sfxyqd`/`sfxyqt` 明确为 0/1 时优先；标记缺失但时间段存在才推导 `true`；两者都缺失保持 `null`，不推导 `false`。明确无需时清空对应时间段，避免出现「无需签到 19:00」。
1b. **缓存边界**：详情只读、不写学校，缓存按 `activity_id` 去重，不保存 token / cookie / storage_state；请求失败不缓存，下次刷新可重试。
2. **三态透传**：`list --json`、`demo_items`、`activities` 事件载荷原样携带两项 tri-state 字段；报名请求参数不因此改变。
3. **筛选语义**：`全部` 保留 `null`；`需要` 只显示 `true`；`无需` 只显示 `false`。`null` 在需要/无需两个筛选里都不可见，防止未知被误判。
4. **行内文案**：需要签到/签退且有真实时间段时显示「签到 19:00–19:40」「签退 21:00–21:20」；明确无需显示「无需签到」「无需签退」；详情尚未返回显示「签到信息同步中」/「签退信息同步中」；详情已返回但确实没有数据才显示「签到时间待确认」/「签退时间待确认」。`null` 不得显示成「无需」，有文字不只靠颜色。
5. **偏好保存**：`filter.checkin` / `filter.checkout` 随其他筛选一起保存到 `data/ui.json` 并在下次启动恢复。
6. **筛选隔离**：筛选只影响时刻表可见行。全局「下一场开放」、已选计划集合、冲突校验（含跨开放批次）、任务执行与结果全部基于全量数据计算，不得被筛选结果污染。
7. **静态回归**：`local/tests/test_ui_contract_*.py` 用 UTF-8 直读 `index.html` / `app.js` / `grab.py` / `app.py` 核对控件、字段名、unknown 保留规则、保存键与桥接方法名；改丢任何一条测试必须失败并指出缺口。

### 5.7 原型未覆盖的真实业务边界（验收条款）

原型是单活动状态机，以下边界以运行时代码为准，页面不得为截图伪造状态：

1. **接口失败**：`activities` 事件失败时保留 `{ok:false, text, items:[]}` 原话；界面空态区分「没登录 / 登录失效 / 连不上 / 其他」，给出的下一步是「重试 / 登录」，不写技术词。连点「刷新」不会堆起多个 check/list 子进程（`app.py` 刷新去重）。
2. **未知字段**：签到/签退见 §5.6；其余学校侧文案（失败消息等）没有真实样本前按原话展示，界面只做关键词归因，归因不命中时显示学校原话。
3. **计划恢复**：`bootstrap()` 在计划运行中附带 `plan` 快照（`{plan_id, status, tasks[]}`）；页面重载/锁屏回来后据此恢复任务列表与「停止」按钮。恢复只回放显示，不重新提交——提交只发生在 `start_plan`，旧任务结果不会被当成新结果重播（`plan_done` 不重发）。
4. **冻结 worker**：PyInstaller 冻结后 `app.py` 调**资源根里的** `grab-worker.exe`（onefile 为运行期 `_MEIPASS`，onedir 为 `<exe>/_internal`；2026-10-25 起不再取 EXE 旁文件，见 §5.13.3），与普通 Python 调 `grab.py` 使用同一 `worker_command` 构造器和参数序（`--activity-id/--name/--at/[--headed]`），事件顺序一致。
5. **登录/计划互斥**：登录、单活动 grab、计划共用一个「忙」判定（子进程存活、计划 ready/running、计划任务进程任一存活）；互斥期间 `login()` / `start_plan()` 返回 `{ok:false}` 与人话原因，停止计划后即解除。
6. **已开放场次的提交窗口**：报名开放时刻已过去时（无论 UI 计划路径还是 `grab.py` 命令行路径），`--at` 一律换成「现在」——重试窗口从现在起算 120 秒，避免一次都不试就误报「名额已满」。
7. **结果复核**：任何一场失败后，界面自动静默复查一次登录态与列表（不改写已展示的结论）；用户手动刷新/F5 走同一通道。成功结果的最终确认永远是「去活动页看一眼」，界面不代学校作保。
8. **停止时限与顺序**（验收条款）：`stop_plan` 幂等（重复调用不报错不挂起）；顺序固定为「先置停协调器（等待/排队任务标 canceled），再对仍存活的 worker 按进程树终止（`taskkill /F /T`，覆盖 onefile 引导进程的孙进程：真实 worker、Playwright node、chromium）」。从用户确认停止到 worker 终止 ≤1 秒，不等 Playwright 自然超时。取消路径的监控循环只等进程死透、不等输出管道 EOF；任务收尾为 `canceled`，计划发出唯一一次 `plan_done`。界面在确认停止后立即显示「正在停止…」并保持 busy 锁定直到 `plan_done` 落地。
9. **重试窗口是进程级硬截止**（验收条款）：`at + window` 秒之外进程不得再发起提交尝试；循环内所有阻塞等待（`reload` / `expect_response` / `click` / 确认 sleep）都按剩余窗口钳制，窗口耗尽立即收尾。退出码契约：成功 0 / 登录失败 3 / 报名失败 2 / Ctrl+C 中断 130；`cmd_grab` 的 `finally` 只负责关闭浏览器，不得用 `return` 覆盖退出码。

### 5.8 报名截止与用户重试策略（验收条款）

报名窗口由 `sign_start` / `sign_end` 决定，自动重试由**持续时长**与**最大提交次数**共同限制，任一先到即停；`sign_end` 永远是绝对硬上限。

1. **策略控件**：计划操作区提供「重试」下拉（2 分钟 / 10 分钟 / 30 分钟 / 1 小时 / 自动延长（最多 25 分钟，-1） / 直到报名截止）与「最多次数」数字输入（`0=不限`）；默认 2 分钟 + 不限，随偏好保存恢复（`prefs.retry_policy`）。长窗口不会默认跨天运行——只有用户明确选「直到报名截止」才允许持续到 `sign_end`。
2. **有效截止**：`effective_deadline = min(起算点 + retry_for_s, sign_end)`；未来活动从 `sign_start` 起算，已开放活动从启动计划起算；`retry_for_s=0`（直到截止）但 `sign_end` 缺失时回退 120 秒，绝不无限运行。
3. **载荷链路**：`start_plan(items, headed, retry_policy)` → `TaskSpec(sign_end, retry_for_s, max_attempts)`（计划快照携带，重载不丢）→ worker `--sign-end / --retry-for / --max-attempts`；脏策略值在后端回落默认（120 / 0）。
4. **attempts 计数**（验收条款）：只有真正发起 `signUp` 请求的点击计数（worker 输出「第 N 次提交：原因」行）；页面刷新、等待与 `is_joined` 查询一律不计，也不得把刷新/查询次数显示成提交次数。界面显示「第 N 次提交 / 最近原因 / 重试截止 / 报名截止」，不显示虚构的 N/N 总数。
5. **可重试原因与提交节奏**（2026-10-28 修订）：报名人数已满、未开放、无响应、网络错误按可重试处理；提交节奏由黄金风暴状态机驱动——**开放瞬间 0~1.6 秒最多 10 轮、间隔 90ms（黄金风暴）；随后每 180ms 一轮（常规全速）；连续 3 次 HTTP 404 视为接口未就绪/限流，只把有效窗口自动扩到起点起 25 分钟（不切退避相位）；连击中出现 429 才进入 1.6 倍指数退避（上限 3 秒）并同样扩窗；收到任何非 404/429 真实应答立即切回全速**。每次等待受重试时长与 `sign_end` 共同钳制；`sign_end` 永远硬截止，扩窗不得越过。「登录失效」「已报名」「成功」是立即终态；「结果未确认」在停止时如实保留未决笔数，不伪造成失败。多笔未决合法：应答可乱序结算，每笔有唯一 `request_id`，不隐藏重复提交。
6. **终态与停止原因**：任务终态携带 `stop_reason ∈ {success, already_signed, login_invalid, max_attempts, retry_duration, sign_end, user_stopped, process_error}`；失败终态保留最后一个学校原话并追加到达的停止条件（达到最大提交次数 / 重试时长到了 / 报名已截止）。worker 结构化行 `[retry] kind=done attempts=N stop_reason=X retry_deadline=<epoch> sign_end=<epoch> pending=N streak_404=N phase=<阶段> last_reason=<原文>` 是 telemetry 唯一来源；进度行 `[retry] kind=submit` 带 `request_id` 与 `phase`，`kind=not_ready` 带 `streak_404`。界面显示「第 N 次提交 / 最近原因 / 重试截止 / 报名截止」以及当前阶段（黄金风暴 / 常规全速 / 404 自适应），不显示虚构的 N/N 总数。
7. **路线图**：时间线同时保留学校原定开放时间和本次实际执行时间：`本次启动`、`活动页已打开`、`盯按钮` 使用 worker 真实事件时间，`原定开放` 使用活动的 `sign_start`（已过去的时间显示完整日期），最后一站使用 telemetry 的真实重试截止（策略时长或报名截止截断后的值），不再用 `sign_start + 120` 冒充。

### 5.9 登录态持久化与启动校验（验收条款）

1. **统一数据根**：开发/绿色版沿用脚本旁 `local/data`；冻结 EXE（主程序与 grab-worker）默认 `%LOCALAPPDATA%\TianSoftActivityPreRegistration\data`，环境变量 `CAMPUS_DATA_DIR` 可覆盖（相对路径先 resolve）。主程序通过 `_env()` 把解析好的数据根传给 worker，两侧读写同一份 `session.json` / `storage_state.json`。
2. **旧数据一次性迁移**：冻结进程首次使用新数据根时，只把旧 EXE 旁 `data/` 中目标缺失的 `session.json` / `storage_state.json` / `ui.json` / `grab.log` 以「临时文件 + `os.replace`」原子搬入，**不覆盖已有新文件**；迁移失败不阻断启动。会话文件不含账号密码。
3. **构建不删登录态**：`build_exe.py` 清理输出目录时保留 `OUT/data`（旧版 EXE 旁数据留给迁移），`rmtree` 不得作用于整个输出目录。
4. **启动校验状态**（界面验收）：无 session → 「未登录 + 登录」；有 session → 先显示「正在检查登录状态」，不得提前写成「已登录」；真实校验（`check_token` 访问学校接口）成功 → 「已登录 · 上次校验 HH:MM」，**不显示剩余时间**；接口返回 4001 → 「登录已失效 + 重新登录」；网络/接口异常 → 「暂时无法确认登录状态」，保留已有会话与「刷新」重试，**不得**误报成首次未登录或强制重新登录。`check` 事件附 `result ∈ {valid, expired, unknown, none}` 附加字段。登录详情卡的「检查登录」与顶栏「刷新」走同一轮（原型如此）：点击先收起详情卡，再带新请求号检查登录并重拉活动列表；检查期间进入「检查中」——还没有有效结论时胶囊显示「检查登录…」，已有有效结论时保持「已登录」并标「正在确认」；有效结论回来记一条运行记录（最近记录里已有同一句时不重复写）。按钮在计划运行中、检查中、条款未同意或组件故障时禁用（规则不变）。
5. **寿命口径**（架构计划已删剩余时间常量）：`saved_at` 仍存本机，但**顶栏胶囊不再显示"约剩 N 小时"或"临近失效"**——只显示上次校验时刻（决策 014 修订）。不得用估算剩余时间作为放行或拦截依据；登录有效性只由学校接口真实校验决定。
6. **开始按钮门禁**（验收条款）：`updateControls()` 只有 `S.login.result === "valid"` 或 demo 模式（`bootstrap` 带 `demo:true`）允许「开始报名计划」；checking / unknown / none / expired 一律禁用开始，刷新与登录按钮保持可用。`refresh()` 的 check 调用失败（桥接/脚本异常）必须清除「检查中」、落 `unknown` 并更新胶囊与按钮，不得停留在「正在检查登录态」。后端 `start_plan` 是最终防线：非 demo 且最近一次 check 结论不是 `valid`（含尚未检查、checking、unknown、none、expired）一律拒绝并返回下一步提示；demo 模式继续可运行演示计划。
7. **取消/失败的重新登录不清旧状态**（验收条款，2026-10-28 收口轮）：点「登录 / 重新登录」只是开始一次异步尝试，`doLogin()` 必须先存下完整登录结论快照（`S.login.preLoginSnapshot`：`hours/ok/present/expireAt/savedAt/result`）。取消、窗口被关掉、10 分钟超时或登录校验失败时，`handleDone` 必须把整份快照回滚——胶囊、剩余时间、锚点与按钮文字保持尝试前原样，只多一条这次失败的说明（这条说明在随后一次登录检查确认登录有效时自动收起，其他结论与其他来源的结果条不受影响）；**不得**把仍有效的旧会话画成「登录已失效」（旧实现的缺陷就是失败分支 `setLogin(null, false)` 把「这次没登成」写成了「登录结论失效」），也不得清掉旧锚点。`session_timing_v2` 只在登录 worker 真实成功路径换新，失败/取消零写入；成功后旧锚点立即作废，等随后的校验事件带新锚点回来。
8. **登录结论的统一收口**（验收条款，2026-10-28 收口轮）：一次 check 终态（成功、100 秒超时、桥接/脚本异常、条款回绝、旧轮迟到被拒）必须同时刷新登录胶囊、剩余时间、时钟、大屏、路线、列表倒计时/空态与按钮，统一走 `syncLoginDependentView()`（= `paintLogin` + `paintClockStatus` + `refreshLoginEmptyState` + `render`），不允许只更新胶囊而留下旧倒计时。收口只重画、不改结论，且只在 `request_id` 代次校验之后执行：旧轮迟到事件不得覆盖新一轮的登录状态。

### 5.10 双模式与真实时间线（验收条款）

预报名与立即报名/抢名额是两个正式产品模式，加上已截止共三种状态；活动举办时间 `act_start`/`act_end` 只用于冲突检查，**不参与报名资格判断**，不因举办时间已开始或结束改变模式与门禁。

1. **模式三分类**（验收条款）：`signup_plan.classify_signup_mode(sign_start, sign_end, now)` 是唯一口径——`sign_end` 能解析且已过去 → `closed`；`sign_start` 在未来 → `pre_register`；其余（已开放，含 `sign_end` 缺失/非法）→ `instant_signup`。缺失截止沿用 worker 的安全回退，不误当成已截止。前端 `modeOf()` 只做展示与即时门禁，后端 `start_plan` 是最终权威；`TaskSpec` 在计划创建时定格 `signup_mode`，之后时间推移不改写快照。
2. **已截止门禁**（验收条款）：已截止活动保留在「全部」列表查看，但复选框、整行点击、前端 `validateSelection`、后端 `validate_plan`（`sign_end_passed`）与 `start_plan` 一致拒绝，拒绝信息带具体活动名与报名截止时间；可报名统计（状态胶囊、大屏指标、`isEligibleForPlan`）排除已截止。
3. **开放优先**：`nextOpen()` 同时返回 `openId`/`futureId`；存在未报名的开放活动时，大屏目标场与快捷「选这一场」优先 `openId`，只有没有开放活动才指向未来最近一场。混合计划中已开放批次先于未来批次执行（`group_by_sign_start` 按时间从早到晚）。
4. **载荷链路**：`start_plan` 的 items 显式携带 `sign_end` 与 `signup_mode`（后端仍以自身活动快照为权威）；`plan`/`task` 事件与 `bootstrap().plan` 快照携带 `signup_mode`、原定 `sign_start`、`sign_end`、`retry_for_s`、`max_attempts` 与运行时 detail；混合计划允许 `pre_register` 与 `instant_signup` 共存，每场任务卡显示自己的模式。
5. **运行时 checkpoint 字段**（验收字段）：`run_started_at`（本次任务实际启动）、`page_opened_at`（详情页实际加载完成）、`watch_started_at`（实际开始盯按钮）、`retry_deadline`（本次实际重试截止）、`attempts`/`last_reason`（最近提交）。时间戳取事件实际到达时刻；worker 的「详情页已加载」「开始盯按钮」事件只在对应 checkpoint 真正发生后输出。协调器持久化 detail：checkpoint 字段先到先得（迟到/重放事件不得改写已发生的节点，空值不落库），`attempts`/`last_reason` 跟随最新一次提交。
6. **预报名提前准备**（验收条款）：协调器按每场准备时刻调度——`pre_register` 在原定开放前 `lead_s`（默认 100 秒，快照携带）启动 worker，worker 立即打开详情页、开放前 5 秒进入盯按钮、开放后才提交；`instant_signup` 在计划启动后立即执行；同一准备时刻的任务同时启动。**一场在重试中不得阻塞其他场次按各自准备时刻启动**（不做批次间 join）；单场取消、计划停止与唯一一次 `plan_done` 语义不变。
7. **页面重载恢复**（验收条款）：`bootstrap()` 的 plan 快照 = 静态 TaskSpec + 动态 timeline detail；前端 `handlePlan`/`handleTask`/`ingestBootstrapPlan` 必须经 `mergeTask` 合并，快照缺运行时字段时不得用空值抹掉已收到的 checkpoint。恢复只回放显示，不重新提交。
8. **统一有效截止**（验收条款）：路线图、任务卡、LED、终态文案共用 `effectiveRetryDeadline(task)`——telemetry 的 `retry_deadline` 优先；否则按 §5.14.8 的**稳定锚点**推导（有启动参考点时固定为 `max(原定开放, 启动参考点)`，跨过开放时刻不换锚；未知时显示待定），按任务 `retry_for_s`（0=直到 `sign_end`，缺 `sign_end` 回退 120 秒）推导，`sign_end` 永远截断。worker 侧重试起算点在打开页面前固定（`retry_anchor`）：已开放场次从 worker 启动时刻起算，**慢页面不得把用户配置的重试窗口整体后移**。登录到期检查同口径：未来场次比较「原定开放 + 重试窗口」，已开放场次比较「本次执行窗口」。
9. **路线图只显示真实 checkpoint**（验收条款）：五个站点（本次启动 / 活动页已打开 / 开始监测 / 原定开放 / 本次重试到）各自按真实 checkpoint 与时间判断 done/now/todo；前三个站点的站点时间只来自真实事件，未发生时显示「待启动 / 待打开 / 待开始」，**不得**用 `armedAt`、`open-100`、`open-5` 生成估算时间冒充事件时间；历史「原定开放」是参考节点（照常标 done），不得抢占当前执行节点；历史时间显示完整日期。
10. **命令行双时间**：`grab.py grab` 对已开放场次同时输出「原定开放」（学校原定 `sign_start`）与「本次执行」（替换后的 `at`），并标明按立即报名/抢名额执行；**已开放场次不得再输出「提前 N 秒打开页面」或「开始等待开放」**，执行起点就是 worker 入口时刻。重试逻辑、`sign_end` 硬截止与退出码契约（0/2/3/130）不变。

### 5.11 应用生命周期提示与五步可重播引导（验收条款）

1. **生命周期元数据只写 `ui.json`**：进程启动在同一原子写入里完成「冻结上一运行周期 → 记录本次 `last_started_at` + 首个 `last_heartbeat_at` + `run_open=true`」；运行中每分钟原子写 `last_heartbeat_at`；窗口正常关闭先置停（锁内核验停止标记，迟到的 heartbeat 直接放弃），再原子写 `last_closed_at` + `run_open=false`，且不得持锁 join 心跳线程。生命周期字段绝不写入 `session.json` / `storage_state.json`；心跳与界面偏好（`save_prefs`）共用同一把进程内锁，做原子读-合并-写，互不覆盖。同一 `ui.json` 路径的「读-核验-合并-写」还必须在跨进程短时排他事务内完成（标准库区域锁，锁文件 `ui.json.lock`；事务内绝不联网或等待子进程）：文件中 `lifecycle_v2.run_id` 已属于其他实例时，旧实例整份放弃本次生命周期写入；拿不到锁也放弃本次元数据写入，绝不写回未核验归属的旧快照。F5 / 页面重载不重置进程级生命周期（重复 `bootstrap` 返回同一快照）。
2. **关闭时长口径**（运行周期以 `run_open` 标记区分）：上一周期 `run_open=false` 且关闭时刻不早于该周期启动、心跳不晚于关闭 → `clean` 精确值；`run_open=true`（没走正常关闭）→ `abnormal`，参考点取最近有效心跳（不可解析退该周期启动时刻）——**绝不能拿更早周期的关闭时间冒充本周期正常退出**；`run_open=false` 但时间自相矛盾（`last_closed_at` 早于可解析的该周期 `last_started_at`，如系统回拨后关机）→ `unknown` 且不给时长——正常关闭标记不能覆盖时间顺序矛盾，同一秒关闭与启动允许等号；旧格式 `ui.json`（无标记）按时间戳兼容，`last_closed_at` 早于 `last_started_at` 时必须降级 abnormal；首次运行 / 时间不可解析 / 系统时钟回拨给 `unknown`，不编造时间。启动即写首个心跳：短启动就崩溃的周期也有存活参考点；同一秒「关闭→重开」由标记区分。v2 记账：初始化/心跳/正常关闭只要**本次**取不到可信业务 epoch，`quality=unknown`，不沿用旧 `heartbeat_epoch` / `closed_epoch` 凑新的可信事实；生产时钟路径缺 `lifecycle_v2` 或质量不足一律 unknown，旧墙钟文本不迁移、不猜偏移；正常关闭文本事实仍如实落盘。
3. **登录估算同一来源（决策 012 返修轮口径）**：`bootstrap.login` 与 `check` 事件携带同一份
   `login_state()` 锚点；估算锚点 `session_timing_v2`（`credential_id`=token 摘要、`saved_epoch`、
   `time_source`、`uncertainty_s`）**只在登录 worker 的真实成功路径**建立且要求当时有可信北京时间，
   `estimated_expires_at` 按业务北京时间推算（绝对时刻，关闭期间照算）。界面把锚点存进唯一登录
   显示状态，胶囊、时钟浮层、计划检查条都按业务时刻现算并随每秒走字递减。窗口内重新登录成功 →
   旧锚点立即作废（清空），随后的校验事件带新锚点回来；同一凭证反复「刷新」/复用**不续期**
   （锚点是绝对时刻，不是 now+hours）；无锚点/凭证不匹配/时钟不可用 → `hours_left=null`，
   胶囊不报数、详情写「未知（以学校校验为准）」，不编 17 小时。估算到点但学校校验 `valid`
   时仍显示「已登录」（估算降为提醒文案）；估算不得参与 `start_plan` 放行/拦截、不得强制过期、
   清理会话或续期。时钟浮层的离线行写「上次退出至本次启动 N」（`lifecycle_v2` 业务 epoch 推导，
   abnormal 带「约」）——固定离线间隔，不用「N 前」冒充持续计时。
4. **五步引导**（验收条款，2026-11-08 按实现）：步骤固定为「活动时刻表 → 勾选活动 → 核对计划 → 运行与结果 → 出问题看顶部」，五处目标用稳定标识（`list/row/select/run/login`；`row` 由代码现找时刻表第一行可勾选活动，其余对应 `data-tour-target`）；自动开始只按**内容版本**判定——`tour_version >= TOUR_VERSION` 即不弹，完成/跳过时间戳只描述当时那版，**不得挡住更新的内容版本**，软件版本变化不提升 `TOUR_VERSION`；重播唯一入口是帮助面板的「重看引导」（决策 011 单入口；历史上的「更多/说明」两处并列与旧 `#settings` 已删除）——共用同一处理函数：先确认非忙、关掉帮助、把焦点还回 `#btn-help`，再 `startTour(0)`；完成/跳过状态（`tour_version`/`tour_completed_at`/`tour_skipped_at`）立即落盘。
5. **引导行为边界**：中性遮罩 + 琥珀高亮，说明卡片含步骤号、进度点、上一步/下一步/跳过/完成；引导**可见且未暂停**时：Esc=跳过，Tab/Shift+Tab 在卡片按钮（跳过/上一步/下一步）间首尾循环，背景 Ctrl+F、`/`、Enter 被隔离（不移焦点、不开始计划；卡片内 Enter 放行按钮原生激活）；关闭/跳过/完成时恢复引导开始前的焦点；主界面 `render()` 重画导致目标挪动时重新定位现有高亮（不重开、不自动点击）；窄窗口（≤980 视口）或目标缺失/隐藏时退回底部静态说明条，不伪造定位；计划运行中自动暂停（暂停期间键盘约束全部放行，不挡「停止」）、结束后从原步骤继续；引导绝不代替用户点登录、选活动或开始报名（引导代码不得调用 `login/start_plan/check/list_activities`）；Chrome 登录窗口是系统窗口，只能文字说明不能高亮。
6. **版本与发布页（决策 011 单入口口径，2026-11-08 按实现）**：版本只在设置抽屉「版本与更新」行显示（`bootstrap.version`，不写死候选号）；底注「打开发布页」是句内链接钮——用户点击时经既有 `open_latest_release()` 用系统默认浏览器打开固定 `releases/latest` 常量地址；启动时不自动联网、不在 WebView 内跳转、不收任意 URL；打开失败只在设置抽屉内给局部反馈并把固定地址摆成可选文本。帮助面板不再显示版本、更新或发布页入口。（历史上的「更多」弹窗与「查看发布页」措辞已由决策 011/文案规范取代。）

### 5.13 辅助入口、组件失败闭环与独立 EXE 验收（验收条款，决策 010 / 现行入口见 design/specs/assistance-panels.md）

> 本节「说明 / 更多」分入口、旧 `#settings`、两处重播与版本显示位置已被 **§5.15** 取代；组件、关闭与独立 EXE 条款继续有效。§5.11 的旧辅助入口描述也以 §5.15 为准。

1. **辅助入口**（验收条款，2026-10-25 返修轮现行口径）：顶栏并列两个入口——「说明」（三步快速帮助 + 「重看引导」快捷入口）与「更多」（内联省略号 SVG + 文字，`aria-label` 写全用途）。两者在未登录、组件出错、列表失败、计划运行中都**可打开**，且**不得同时以模态叠开**（打开一个即关闭另一个）。「更多」dialog 复用现有 `dlg` 样式与 `#settings` 内部 id，只有一块浅琥珀引导区（左 3px 琥珀短线）承载「重看引导」，版本（`bootstrap.version` **唯一**显示位 + 「查看发布页」走既有 `open_latest_release`）与本机数据（「打开数据目录」复用既有 `open_data`）是普通行 + 细分隔；**不得**新增清凭证/重置/自动更新等未确认功能，也不得扩成设置页/侧栏/标签页。计划运行中两处「重看引导」都禁用，并在按钮上写明「计划结束后可重看引导」（不只靠 title），点击不得打断计划；重播先关当前弹窗、把焦点还给对应顶栏入口再 `startTour(0)`，退出引导时焦点回到该入口。版本位不再写在各处旧 id 上，旧引用不得残留。
2. **弹窗键盘隔离**（验收条款）：任意 `dialog`（说明/更多/停止确认）打开时，全局 Enter/Esc 不穿透到背景——不开始计划、不清空选择、不误触引导；停止确认弹窗的 Esc/「继续等待」=不停止 的原生语义不变，引导可见时的焦点循环不变。2026-12-13 起 Enter 在任何地方都不再开始计划（只能点「开始报名计划」），帮助里的快捷键表随之删掉这一行；其余快捷键的隔离范围不变。

   **右上角 ×**（2026-11-08 定稿，照原型）：只有阅读型面板放 ×，即设置抽屉和条款全文阅读器。帮助、重新登录、关窗确认、取消报名确认这类要看完或要做决定的弹窗不放 ×；首次说明框与条款更新框是做决定的弹窗，也不放 ×，用底部按钮和 Esc 关闭，免得 × 到底算取消还是确认说不清。条款全文从两个小框进来时，×/Esc 只回原来的小框，不记同意也不记拒绝。
3. **worker 唯一来源**：`resolve_worker_path` 集中解析——源码态 `HERE/grab.py`、冻结态 `RESOURCE_ROOT/grab-worker.exe`（onefile 为运行期 `_MEIPASS`，onedir 为 `<exe>/_internal`）；**不依赖 cwd、绝不静默借用 EXE 旁旧 worker**。启动与每次 worker 动作前过 `worker_problem()` 三码自检：`worker_missing` / `worker_permission` / `spawn_failed`；`Popen`/`run` 异常经 `_component_error` 归类。主文案固定人话「程序组件缺失，请重新下载完整版本」，技术细节只进运行记录。
4. **组件失败收尾**（验收条款）：`check` 捕获启动异常后发**恰一次**终态事件——`result` 强制 `unknown` 并附 `runtime_error` 字段（运行完整性失败与登录四态分离：不清会话、不指导重登）；`_do_list` 任何异常（含 `FileNotFoundError`）也必须发恰一次 `activities` 失败终态——此前异常从线程泄出导致前端骨架永远加载（WinError 2 的真相）；`login` 同步组件失败返回 `{ok:false, text, error}`，不留 busy/子进程占位；`start_plan` 保留真实登录门禁并新增组件门禁（demo 模式不起 worker，跳过组件检查）。所有异步路径 `finally` 清 `_checking`/`_listing`。
5. **前端消费**（验收条款）：`runtime_error` 优先于登录/网络文案——一条坏色横幅（标题 + 恢复动作「重新检查」= 完整刷新），不满屏重复；缺组件时禁用登录与开始、隐藏快捷登录，「更多」与「说明」始终可用；列表异常必定退出骨架，数据未加载时**不得**把「近期没有要开放的活动」当事实显示（加载中显示加载中文案）；正常登录四态、已加载列表、任务结果与停止链不改，不得用无限重试掩盖缺组件；check 事件字段缺席即视为组件恢复。
6. **关闭收尾**（验收条款）：窗口正常关闭先停本实例协调器，再按既有树终止机制（`taskkill /F /T /PID`）结束**仅本 Api 登记**的 worker（登录/单活动 `_proc`、计划任务 `_plan_procs`、check/list `_aux_procs`），然后才 finalize 生命周期；禁止按映像名扫杀或终止其他实例的进程。
7. **`--runtime-check` 离线探针**（验收条款）：`app.py --runtime-check --report <绝对JSON路径>` 在 `ensure_data_dir`/生命周期/GUI **之前**分发；缺 `CAMPUS_DATA_DIR` 拒绝运行（验收必须显式指定临时数据根）；只按真实解析路径启动内置 `worker --help`，限时（`RUNTIME_CHECK_TIMEOUT_S`，60 秒）树终止收尾；写脱敏 JSON（`version/frozen/worker/ok/exit_code/error/component`），退出码 成功 0 / 失败 1 / 报告写不出 2；窗口版无控制台也必须可读 JSON 与退出码；不访问学校、不读凭证。
8. **实包验收门禁**：完整验证必须有**真正冻结程序**在仅含单 EXE 的空目录（cwd 也设该目录、`CAMPUS_DATA_DIR` 指定临时目录）实际启动内置 `worker --help` 且退出 0 的证据（即上述探针实跑）；单测全绿与主窗口截图**不能替代**该证据。
9. **关闭/创建原子门禁**（验收条款，2026-10-25 收尾轮）：`Api` 的关闭屏障与一切 worker 创建/登记共用同一把锁——`shutdown()` 在锁内**先置关闭标记并取登记快照**：关闭先发生则 check/list/login/start_plan 及排队任务、计划调度一律拒绝创建新 worker，拒绝话术是「正在关闭/已取消」，**不是**组件错误码（不诱导重新下载或重新检查）；创建已开始则 `shutdown` 必等登记完成才能取快照，已登记进程必被收走，不留「已创建未登记」的孤儿（onefile 退出后运行期资源根消失，孤儿会握着旧资源继续跑）。`plan.stop` 与树终止在**锁外**调用（协调器回调与任务线程的登记/清理需要同一把锁，锁内等待会互相等死）；重复/并发 `shutdown` 幂等，只真正收尾一次；主程序正常退出先等本次收尾完成再 finalize 生命周期；只收本 Api 登记的进程，外部实例原样存活。
10. **错误说明唯一归属**（验收条款，2026-10-25 收尾轮）：一个错误只有一个主要说明与恢复入口，不清除真正报名结果——组件错误的完整原因与「重新检查」**只在顶部横幅**；大屏只留短状态（「组件缺失」+一句指向横幅的说明），列表空态只留未加载占位并隐藏按钮（不得出现第二个「重新检查」），不得再生成同义结果框。普通列表失败的完整原因与「重试」**只在列表空态**（用真实失败原话归因），大屏只留短状态；`applyActivities`/`refresh` 不再为同一列表错误额外弹结果框。真正的登录结果/报名任务结果与各自按钮独立保留，不靠全局清空 result 去藏重复；组件故障解除（check 无 `runtime_error`）后横幅撤下、按钮解禁、列表与大屏恢复原状态。
11. **组件码只来自组件自检/进程创建**（验收条款，2026-10-25 收尾轮）：`worker_*` 错误码只对应 `worker_problem()` 自检与**进程创建阶段**的 OSError（文件缺失/权限/其他 OS 层）；check/list 内部数据/解析异常仍给**恰一次**失败终态与「检查/列表没跑完」人话，**不设** `runtime_error`、不诱导重新下载或重新登录（数据坏了不是组件坏了）；未知类型异常不得因空错误码取字典二次抛错；所有异步路径 `finally` 清标记且终态恰一次；技术细节只进日志；真实 4001/网络 unknown/未登录四态与既有业务门禁不变。
12. **计划接纳至多一次与关闭完成信号**（验收条款，2026-10-25 边界轮）：`start_plan` 在最终接纳点（设置 `_plan` 的同一临界区）重新核对关闭标记与忙碌态——两个开始请求无论在校验边界如何交错，**至多一个**预留到唯一协调器，未接纳请求返回既有 busy/正在关闭人话且不启动、不覆盖；`coordinator.start` 在 Api 锁外执行（协调器 emit 回调需要同一把锁），启动异常只撤销本请求仍持有的预留、不清别的计划、不残留忙碌。前端「正在提交…」只是即时按钮反馈（成功/拒绝/异常均释放），后端原子接纳是唯一权威。`shutdown` 分离「已开始」与「已完成」：后到调用在 Api **锁外**等待首次收尾的完成信号，返回即代表收尾真正完成；完成信号在收尾 `finally` 发出，主正常退出不会先于收尾完成 finalize；stop 与每个本实例登记 PID 恰处理一次。
13. **check 终态与后端判定一致**（验收条款，2026-10-25 边界轮）：check 的**外层兜底**（结论构造阶段的意外异常）必须先在锁内把 `_last_check` 同步为 `unknown`（当前时刻、清旧组件结论），再锁外发一次相同 unknown 终态——旧 `valid` 不得留作 `start_plan` 放行依据；随后正常校验恢复 `valid` 时按既有规则重新接纳。内层分支与登录四态分类（valid/expired 4001/网络 unknown/none）不变，不改写凭证与估算锚点。
14. **四入口组件码唯一展示与同轮恢复次序**（验收条款，2026-10-25 边界轮）：`check.runtime_error`、`activities.runtime_error`、`login` 同步返回 `error`、`start_plan` 同步返回 `error` 四个来源走**同一接收规则**（只认可知三码，未知 error 保持既有业务失败路径）；组件完整说明与「重新检查」唯一归顶部横幅，同步组件失败**不生成**同义结果框；同一刷新轮内**任一分支**报组件故障立即挂横幅，另一分支的成功/普通 unknown **不得撤掉**（两种到达顺序语义一致），本轮两分支都完成且无组件故障才撤旧横幅并恢复控件；同步拒绝（正在关闭）与桥接异常也必须有轮次终态，pending 不得悬挂；真实业务结果（登录/报名/计划结论）与组件横幅**并存保留**，不用清空掩盖重复。

### 5.12 版本单一来源与 Release 资产（验收条款）

1. **VERSION 唯一来源**：仓库根 `VERSION`（`major.minor.patch`）是 GUI（`bootstrap`/`help`）、`build_exe.py`、`make_portable.py`、`tools/release/release.py` 的唯一版本来源；运行时读取顺序为冻结资源根 → 脚本旁（绿色版）→ 仓库根，不依赖启动 cwd；文件缺失或格式非法直接启动失败并给开发者可读错误，不静默回退旧版本。
2. **版本线口径**：实际已发布基线是 **v1.0.2**；当前待发布候选是 **v1.1.0**（累计功能增强，minor）（历史口径，现行版本以 VERSION 为准）。内部 3.x 只是未发布草案编号，不构成对外版本历史；同一候选的返修/测试/验收轮次**不升版**（开发证据用 commit/时间/哈希区分）；正式发布后 bug 用 patch、累计功能用 minor、兼容性破坏才评估 major。完整口径见 [design/specs/versioning-and-release.md](../design/specs/versioning-and-release.md)；引导内容版本 `TOUR_VERSION` 独立管理（见 §5.11）。
3. **构建**：`build_exe.py` 构建前校验 VERSION 并打印；`--add-data` 把同一份 VERSION 放进冻结资源根；`make_portable.py` 的应用清单包含 `runtime_paths.py` 并把根 VERSION 复制到应用目录。
4. **发布三阶段互斥**：`tools/release/release.py` 默认 `--check`（只读零副作用，报告版本/资产名/白名单/已有候选来源/发布门禁预演）；`--prepare` 在本地构建 onefile 主 EXE 并按白名单组装资产（可在 feature 分支执行，产物仅供预览）；`--publish` 才打 tag 并 `gh` 上传。**tag 只能由 VERSION 推导**：位置参数 tag 只作校验输入（不一致即拒绝），不再单独触发发布。publish 的门禁顺序：干净 `main`（返回完整 HEAD）→ tag==VERSION 推导 → **资产逐项核验**（manifest 存在且为对象、版本/tag 一致、`source_dirty` 必须是**显式布尔 false**（缺失/null/0/字符串都算来源未知，拒绝）、来源=当前完整 HEAD、EXE/ZIP 齐全、大小与 SHA-256 与 manifest 一致、ZIP 成员恰为白名单）→ 人工确认 → **确认后复核** → tag → 上传；任何一项不符都在副作用之前拒绝并提示显式 `--prepare`，**绝不静默复用旧候选或现场补构建**——「当前在干净 main」不构成绕过理由。
5. **确认后来源绑定与远端 tag 事实**（人工确认可能等待很久）：确认返回后、第一次 Git 写入前必须重验「同一干净 main、同一完整 HEAD、同一 VERSION、同一批资产（EXE/ZIP/manifest 指纹）」——期间任何变化都中止并要求重新核验确认；上传前再比对一次指纹。新 tag 用 `git tag -a <tag> <已核验完整提交>` **显式绑定**（不靠执行当时 HEAD）；origin 上的同名 tag 用只读 `git ls-remote` 独立核验最终提交（附注 tag 取 peeled 值优先，轻量 tag 取其值；**查询失败按错误拒绝，不当成不存在**）：本地或远端指向不一致都在写入前拒绝、不 force；远端已正确则复用，远端缺失且本地正确则显式 push 已核验 tag，两边都缺才创建绑定 SHA 的新 tag 并 push，push 完成后再查一次远端指向确认落地。`gh release create` 必须带 `--verify-tag`——禁止 gh 在远端缺 tag 时从默认分支自动补一个未经核验的 tag。已有 Release 默认拒绝覆盖附件，覆盖必须显式 `--clobber`。绿色版/服务器版打包与分发分支同步是**另行授权**的兼容流程，publish 不得隐式触发；check/prepare 不发起任何远端请求。
6. **资产形态**（2026-10-25 收尾轮更新，取代五成员/同目录旧口径；详见 §5.13.8 与决策 010）：`campus-activity-watch-vX.Y.Z-win-x64.zip` 为完整便携包（成员白名单：主 EXE、`README.md`、`启动说明.txt`、`LICENSE`——worker 已内置进主 EXE，ZIP 不再携带外置 `grab-worker.exe`；`OUT/data` 等任何 data/config/log/缓存不得进入）；`campus-activity-watch-vX.Y.Z-win-x64.exe` 为**独立可用单文件**（内置 worker，拷到空目录即可用）；发布资产名一律用 ASCII（`tools/release/release.py` 的 `exe_asset_name`/`zip_asset_name`/`installer_asset_name` 三函数是唯一推导，:129-147——GitHub 会把非 ASCII 前缀规范化成别的形式，v1.1.0 曾人工补救；安装版资产名 `campus-activity-watch-installer-vX.Y.Z-win-x64.exe`，本地 Inno 产物是中文名、上传前统一改名）；publish 核验新增「ZIP 内主 EXE 与单独 EXE 字节一致」层；prepare 产出 manifest（版本、tag、分支、**完整 HEAD**、`source_dirty`、构建时刻、每文件 SHA-256/大小），构建前后来源必须一致（中途改代码的产物不能当候选），启动说明生成器输入统一 LF 再输出 CRLF（防 CRLF 检出环境产生 CR CR LF）。
7. **状态分项记录**：构建成功、资产准备完成、GitHub 上传、用户验收分别记录，不得合并为一个「完成」状态；未上传前不得在任何文档声称 Release 已存在。证据按轮次记录：首轮 153 单测/3.1.0 候选构建、返修后 179 单测 + 14 文件编译 + 1.1.0 脏预览（manifest `source_dirty=true`）均为**已执行轮次的历史证据**；2026-10-25 发布收尾轮（FG1–FG3）的新增回归**未运行**，待授权执行，不沿用旧通过数字。

### 5.14 运行目标、整屏终态与清筛选（验收条款，2026-10-25 返修轮）

1. **运行目标唯一模型**（验收条款）：计划运行且存在计划时，同屏的标题、摘要、路线图、LED 点阵与批次数必须来自同一个只读执行模型（`executionView()`）——它只从计划任务快照里挑 `queued/waiting/submitting`，输出 `{phase, display, task, item, count, openAt, retryUntil}`。`phase ∈ {idle, preparing, waiting, arming, submitting, settling}`（计划未运行 `idle`；已接管还没有任务 `preparing`；逐任务阶段映射见第 9 条；全部终态、`plan_done` 未到 `settling`），`display ∈ {idle, preopen, preparing, retrying}`。目标优先级：真实重试 > 已开放待提交 > 未来预热；**真实重试取「已知且最早」的有效截止（未知排最后）**，准备与预热取较早开放时刻；同一优先级内并列一律保持快照顺序。**已取消/已成功/已报名/已失败都是终态，不得参与倒计时、批次数或当前目标**；也不得为了修好显示去删除用户的选择（原选择继续服务草稿与重开）。
2. **批次数与倒计时口径**：提交中时 `count` = **非终态且有真实提交证据（`attempts > 0`）** 的任务数，不按原始 `submitting` 状态计；等待/准备时 `count` = 与当前目标同一 `sign_start` 的非终态待执行数。等待显示「本批 N 场待执行」与目标真实开放时刻；已开放未提交显示「已开放 · 准备提交 N 场」；提交显示「正在提交 N 场」与当前场重试截止（截止未知时显示「等待结果」，不给 0 秒）。LED 标注必须直接格式化真实时刻，**不得**用「当前时间 + 已取整剩余」重拼（会差 1 秒）。
3. **未知输入不回落**：没有任务 → `preparing`（「正在准备报名」）；任务全部终态但 `plan_done` 未到 → `settling`（「正在汇总结果」），这两种都**不得**提前显示计划成功。活动列表项缺失时用任务自带的 `name/activity_id/sign_start/sign_end` 现构显示项；字段缺就显示「待公布」，**绝不回退到另一场活动**。选择为空（页面重载后的快照恢复）也必须从任务快照得到同一目标。
4. **整屏终态**（验收条款）：大屏用显式 `data-plan-state`（`idle/running/completed/failed/partial/stopped`）驱动整屏视觉——运行中与准备中保持运行色，只有计划级终态才整屏绿/红/警示/中性；选择集合变化后回到 `idle`（与 LED 留屏口径一致）。**单场结果只染自己的结果框与任务卡**，不得让整屏看起来已经结束；禁止用按结果框内容无条件染色的选择器（如 `.board:has(.result.is-ok)`）。
5. **任务级与计划级结果分层**：`handleTask` 的单场终态只更新该任务反馈（任务卡 + 运行记录），计划运行中不写结果框；计划级结论只由 `plan_done` 给出。失败后的登录态复查副作用必须保留，不得因提前返回丢失；组件横幅、同轮故障累计与迟到成功保护不变。
6. **清筛选不得改策略**（验收条款）：列表空态的「清除筛选」只重置 `q/status/time/sort/checkin/checkout` 六个键与对应控件，`save_prefs` 只写 `filter` 差量。**不得**用「半个 prefs」回调 `applyPrefs()`——那会把 `retry_policy`（重试时长/最多次数）、`headed`、`log_open`、`tour_version`/`tour_skipped_at` 及未识别偏好一起重置。清筛选后再次开始计划，`start_plan` 载荷里的策略必须仍是用户设的值。
7. **已知零与未知分开**：列表成功返回 0 场时，列表计数与大屏「列表/可报名」指标写 `0`；只有还没成功拉到（`idle`/首次加载）或失败时才用未知占位（`—`）。有旧缓存快照时保留缓存口径，不把网络失败伪装成「学校零活动」。
8. **截止回退锚点必须稳定**（2026-10-25 边界轮）：没有 `retry_deadline` 遥测时，界面推导的锚点固定为 `max(原定开放, 启动参考点)`；启动参考点优先 `run_started_at`，其次稳定的 `submitSeen`；缺 `sign_start` 时只用启动点；只有「未来场且还没启动」才拿原定开放作计划参考。**「直到报名截止」且 `sign_end` 已知时，截止就是 `sign_end`，与启动点/开放点无关**——排队中或快照字段还没齐时正会出现「有绝对截止、没有启动参考点」，这时不得判未知。除此之外，已开放又没有任何启动参考点才返回未知（显示「待定」），且不得逐帧用当前时刻重锚。跨过开放时刻**不得让截止倒退**——预报名提前 100 秒开页，界面不能提前 100 秒归零。遥测一旦到达即优先采用；界面参考点不等于 worker 的实际停止时机。时长 0（直到报名截止）、缺 `sign_end` 回退 120 秒、`sign_end` 硬截断都不变。
9. **原始工作状态与显示阶段分开**（2026-10-25 边界轮）：后端在拉起 runner **之前**就把任务置 `submitting`，其中包含开放前 `lead_s` 秒打开活动页的预热，因此 `submitting` 不等于已提交。显示阶段由纯函数 `taskDisplayPhase(task, now)` 解释：`preopen`（还没到原定开放，哪怕 worker 已在开页）说「等待开放」并走向开放的倒计时；`preparing`（已开放但还没有真正发起的提交）说「准备报名」，不给 0 秒倒计时；`retrying`（`attempts > 0` 且非终态）才说「正在提交」并显示第 N 次/重试截止。映射固定为：计划外 `idle`；没有任务 `preparing`；逐任务 `preopen → waiting`、`preparing → arming`、`retrying → submitting`；全部终态等待汇总 `settling`。目标优先级 `retrying > preparing > preopen`；`retrying` 取已知且最早的有效截止（未知排最后），`preparing`/`preopen` 取较早开放时刻，并列一律保持快照顺序；提交计数只取非终态且 `attempts > 0` 的任务，不按原始工作状态计。标题、LED、路线、任务卡与每秒 `tick`（含阶段标签）必须用同一份解释，不得初次渲染正确、下一秒又被原始 `submitting` 文案改回。此解释只影响展示，不写回 `task.status`、不改取消条件与调度。
10. **非空但无可执行目标**（2026-10-25 边界轮）：`listState=ready` 且 `items.length > 0`、但没有可执行目标（全已报名/全已截止/报名时间待公布）时，大屏说「没有可报名的场次」，列表数据原样保留；**只有 `items.length === 0`** 才是「学校这次没有返回活动」。没有可信当前时间时不适用本条的断言口径，见 §5.15.13（只说「时间待校准」，不断言没有可报名场次）。
11. **检查中不宣布有效，后到结论要更新空态**（2026-10-25 边界轮）：`loginEmptyState()` 先判 `checking`；只有「不在检查中且结论为 `valid`」才返回 valid，结论缺失或无法判定一律 unknown。`check` 事件与 `check` 调用失败后都要刷新依赖登录状态的列表空态（有缓存数据或骨架在场时不插手），不得把「正在检查」留成「登录是有效的」。组件横幅唯一归属、同轮故障累计、真实结果与开始门禁不变。
12. **空态动作按意图分派**（2026-10-25 边界轮）：`paintEmpty` 每次渲染把当前动作写进 `#empty-action` 的 `dataset.action`（`refresh` / `clear-filters`），点击只按该键分派。**不得**按 `items.length` 或按钮文字推断——「有缓存 + 列表桥接失败」显示的是「重试」，必须真的再发 check/list，而不是清筛选把错误藏起来。清筛选仍只写 filter 差量。

### 5.15 统一帮助与手动检查更新（现行验收契约，决策 011）

1. **一个入口一个模态**：顶栏只留 `#btn-help`「帮助」，内联问号 SVG，可访问名称为「帮助：使用说明、快捷键、重看引导」。只有原生 `#help` dialog；移除旧更多按钮、`#settings` 及专属绑定，不保留隐藏兼容节点。帮助面板为三步使用说明（确认登录 / 选活动并开始 / 看结果）与页脚「重看引导」「知道了」，没有适用范围尾注，也没有条款入口（条款只在设置 → 条款与隐私）；版本与数据入口在设置抽屉。`Api.help()` 与 `DEFAULT_HELP` 的标题「使用帮助」、副标题「三步完成一次报名」、三步载荷逐字段一致；软件正式名不变。
2. **主题与窄窗**：黑底低对比点阵标题、琥珀短线、白纸正文、路线式三步与浅灰工具行，沿用主界面字体和按钮，不用大面积黄色卡片。宽 `min(680px, 100vw - 32px)`、高不超过视口减 32px；固定头尾，仅正文滚动。746×512 与 680×512 无越界；按钮换行、长发布地址可换行；局部反馈到达时滚到可见位置。主界面、大屏、LED、时间线与停止确认视觉不变。
3. **帮助不打断业务**：未登录、组件错误、列表失败、运行中都能打开帮助；运行中仅重播禁用并写「计划结束后可重看引导」，版本检查与数据目录可用。重播先关帮助、焦点还给 `#btn-help`，再从五步第一步开始；退出返回该入口。`TOUR_VERSION=3` 与既定锚点、窄窗降级、暂停机制不变。Enter/Esc 不穿透到背景开始、清空或停止；停止弹窗 Esc 仍是不停止。
4. **手动、只读、有限查询**：只在点击「检查更新」时调用 `check_update(request_id)`；启动、打开帮助、活动刷新、重开帮助与 F5 不查版本。后端后台线程对固定 GitHub `releases/latest` API 发一次 GET；8 秒超时，最多读取 256KiB，无自动重试、学校凭证、学校请求、下载或安装。发布页始终使用既有固定 URL，不消费远端任意地址。
5. **数字比较与准确反馈**：当前版本唯一来自 `bootstrap.version`。严格解析三段整数（可有 `v` 前缀）；远端较大 →「发现新版本 X。」、相等 →「已是最新正式版。」、较小 →「当前是预览版本，最新正式版是 X，不建议换回旧版本。」，不提示降级。404 →「还没有正式发布的版本。」；草稿、预发布、非法版本、非对象、畸形或超大响应均不得当最新版。超时、断网、限流或接口错误显示「暂时无法检查更新。」与分类原因，恢复「重试检查」和「打开发布页」；结果附本次检查时间（`MM-DD HH:mm`），不把历史结果当持续监控。
6. **单飞与重载**：点击前前端登记 `request_id`、禁用按钮，事件即使先于 ack 也可收；重复点击不重复查询，其他旧请求结果不覆盖当前状态。后端 `_lock` 下单飞并拒绝关闭期新请求，`finally` 收口。`bootstrap.update_check` 只恢复内存中的在途请求和最近结果；新实例初始未检查。桥接拒绝、异常和丢事件都结束检查中，前端最多 15 秒兜底恢复按钮；不冒充检查成功。
7. **局部反馈唯一归属**：更新状态只在设置抽屉「版本与更新」行，不写登录态、组件故障、报名结果或运行记录；数据目录和发布页失败只在设置抽屉局部说明，发布页失败附可复制固定地址。`open_data`、`open_latest_release` 沿用既有方法。不得因更新失败阻止或停止报名。
8. **版本与证据**：此轮仍为未发布候选 `1.1.0`（历史口径，现行版本以 VERSION 为准），不因返修轮升版。单测、隔离浏览器、独立预览 EXE 离线探针与用户有效登录验收分开记录；更新真实 HTTP 测试用 mock，不访问学校，不提交真实报名。当前截图必须注明模拟数据、生成环境与候选身份，不能替代 EXE 用户验收。

### 5.16 运行可靠性、时间契约与失联对账（现行验收契约，2026-10-26 返修轮）

对应用户台账 R01–R20。以下条款以**行为**验收，不以源码里出现某个字符串验收。

1. **次数只认真实提交**：`attempts` 只在监听本场目标 `signUp` 请求**发起**时递增；
   点击按钮、点「确定」、刷新页面、`getJoinInfo` 查询一律不计数。开放前按钮提前
   可见也只等不点；同一轮动作里重复观察到的同一请求只计一次，下一次合法提交仍可计数。
   请求发出即上报进度，不等响应；响应丢失仍算一次。
2. **结果未确认单独成态**：最后一次请求已发出但没有拿到响应/查询也确认不了时，
   终态必须是「结果未确认，请到活动页核对」，不得显示成「没抢到（名额已满）」。
3. **固定策略起点 + 单调预算**：计划接纳时只取一次 `accepted_at`；未来场起点
   固定为 `sign_start`，已开放场固定为 `accepted_at`，随 `TaskSpec` 快照携带并作为
   `--retry-start` 传给 worker。鉴权、校时、开页、查询、刷新、确认、`expect_response`
   与等待全部消费同一预算（`RetryBudget`：绝对截止与单调时长取更紧者）；
   阻塞超时必须 ≤ 剩余预算；预算到点**抛 `BudgetExhausted` 并拒绝发起动作**，
   不把 0 剩余缩成 1ms/50ms 去「尽力试一次」（动作已发起就不是拒绝了）。
   墙钟回拨不得延长用户选择的时长；`sign_end` 仍是独立硬上限；窗口已过则不启动浏览器。
4. **学校时间恒为 UTC+8，且业务时刻来自独立北京时间**（决策 012，2026-10-26）：
   前后端都按东八区解析 `YYYY-MM-DD HH:MM:SS`；非法日历日期（2 月 30 日、非闰年
   2 月 29 日、13 月、24:01）两端都返回不可用，界面显示「时间待确认」且不能开始；
   学校时刻展示固定 `Asia/Shanghai`。顶栏时钟显示的是**工具的独立北京时间**
   （公共 NTP 锚点 + 应用内经过时长），未校准时显示「待校准」，不回退本机时间；
   本工具不读取、不修改系统时间设置。本机 `saved_at`、生命周期文本不走学校时区。
5. **节点时间来自源事件**：worker 输出 `[checkpoint] {"kind","at"}`，父层按 `at`
   记账并另存 `worker_spawned_at`（Popen 时刻）；`run_started_at` 只来自 worker
   入口事件。日志转发慢多少都不移动节点；未发生的节点显示「待启动/待打开/待开始」。
6. **接纳以本进程缓存为准**：`start_plan` 按活动 ID 从缓存取权威 `signed` 与
   起止时间；前端只表达「选了哪一场」。时间/资格与缓存不一致时返回
   「活动信息已变化，请刷新后重新确认」，不静默换成另一个时间；未知 ID、
   列表未加载、坏项、重复 ID 都返回可恢复错误且不创建协调器。
7. **粗校时可解释**：`clock` 结构化载荷含 `source/checked_at/rtt_s/offset_s/
   uncertainty_s/state`；HTTP Date 只有整秒分辨率，差值区间跨过 3 秒阈值时为
   `unknown`，不得断言「本机慢 N 秒」；每轮 check 整份替换旧结论，正常/未知
   都清除旧告警；不自动把差值加到报名时刻，也不改系统时间。该粗测只是诊断，
   与独立北京时间的 NTP 校准（下条）是两回事。
8. **失联可恢复且不重复报名**：check/list 携带每轮 `request_id`，旧轮迟到事件
   被丢弃；同步拒绝立即离开「检查中/骨架」；100 秒无检查终态落 unknown，
   130 秒无列表终态转可重试。`start_plan` 带 `request_id` 幂等：15 秒无响应
   转「正在确认是否启动」，只调 `start_request_state` 对账；accepted 恢复任务与
   停止入口，rejected 如实报错，pending 继续等，unknown 明说「请勿重复启动」
   并保留重新确认入口——绝不清掉开始标志放行第二次提交。每次对账查询有 5 秒本机
   响应期限和独立查询代次：永不返回的 Promise 也会退出查询态，旧代次的迟到回复
   不得落到后来的计划上。check/list 的旧 owner 终态先有界暂存（最多 16 项、130 秒、
   按分支与请求 ID 区分、不含凭证），skipped ack 接续回原 ID 后重放一次；
   同一终态重复到达只生效一次，旧 ack 不得重绑新一轮。
9. **次数上限可见**：有限次数显示「已提交 N/M 次」，0 明确「不限次数」；
   次数真实递增与最近原因共存，终态保留真实计数。
10. **空闲目标同源**：没有选择时标题、元数据、快捷选择与 LED 使用同一个
    `nextOpen` 目标；当前目标已开放就显示「已开放，可立即报名 / 现在」，
    绝不把另一场未来活动的倒计时配给这个标题。
11. **演示模式离线**：`--demo` 的 bootstrap/check/list/start 只用内存样例，
    不读 `session.json`/`storage_state`、不起 worker、不访问学校；登录动作只给
    演示说明；界面明确标「演示模式」，不伪装登录有效。
12. **下载名固定 ASCII**：`campus-activity-watch-v<版本>-win-x64.exe/.zip`；
    中文产品名只用于 Release 标题与说明，manifest/说明/校验共用同一命名函数。
13. **独立北京时间（决策 012，2026-10-26 最终边界轮口径）**：`BusinessClock` 以公共 NTP
   （ntp.aliyun.com / ntp1.aliyun.com / time.cloudflare.com，UDP 123）有界校时：
   一轮三源共享 5 秒期限、每源至多一次；64 位随机请求标识 + 8 字节 originate 全回显
   对应、已解析 endpoint 的 connected UDP（peer 校验）、DNS 后真实发/收 tick 计 RTT、
   15.625ms 保守分辨率、有符号根延迟取绝对值。
   **一致组（CB01）**：≥2 源先对齐到同一 tick，按「组内任意两人一致」枚举两两一致子集
   （每对差 ≤ 双方误差和 + 0.25 秒），去掉真子集后只比较极大组；最高支持数对应多个
   互相矛盾的极大组时拒绝发布，不按 RTT、枚举顺序或三源排列任选；取组内最小 RTT。
   **网络半程（CB02）**：服务器处理耗时 = `T3 − T2`，网络往返 = 本地 RTT − 处理耗时，
   收包中心 = `T3 + (RTT − (T3−T2))/2`；容差内（处理耗时超过 RTT 不超过 50ms）负网络
   时长夹到 0（不早于 `T3`），超容差拒绝。误差界仍为
   `RTT/2 + 根延迟/2 + dispersion + 计时分辨率`，不因扣除处理耗时缩小。
   不确定度 ≤0.5 秒才 ready。sync 单飞 + 轮次围栏：新轮发布后旧轮永不再发布；
   300 秒后台重校，holdover 计 100ppm 漂移，>900 秒或超阈值 → unavailable。
   任何失败有原因、**绝不回退系统墙钟**。快照合同：`epoch_s` 只对应 `tick_s`，
   `sampled_tick_s` 是快照生成时刻，`age_s = sampled_tick_s − tick_s`；
   `uncertainty_s` 是**采样时**误差（已含锚点到采样的漂移），客户端只补
   `sampled_tick_s` 之后的单调漂移（CB04）；重写快照不重置持有期与误差。
   bootstrap 带 `business_clock` 快照；`clock_snapshot` 供界面 10 秒轮询；
   快照 `sync_status` 区分 pending/syncing/succeeded/failed；收到 bootstrap 不等于
   首轮校准完成。没有可读锚点且首轮仍在进行时显示「校准中…」，尝试结束未成功才
   显示「待校准」。已有可读锚点的后台重校不抹掉当前时间。
   `sync_round` 是校准尝试编号，失败也递增；授时 `generation` 只在取得新锚点时递增。
   手动校准按本次尝试编号收口，失败不等待成功代次；结果早于 ack 时不重新挂超时。
   同代次失败在详情及时说明，仍有效的旧时间可继续使用，不把失败说成「没有返回结果」。
   `sync_clock` 去重重校并推 `business_clock` 事件（更高 generation 才可更新界面锚点；
   同代「不可用」不抹已建立锚点）。
   界面：顶栏唯一时间入口五态（已校准/校准中…/使用上次校准结果/待校准/演示时间），
   360px 详情卡与登录、手机卡同一套深色头：左上状态小标签（语气与顶栏同源——失败/等待警告色、
   已校准成功色、演示中性色）、右上「北京时间」（演示态「演示时间」），点阵显示时分秒
   （可用琥珀、校准中暗、取不到时间写 `--:--:--` 灭灯；另存视觉隐藏文本，点阵脚本缺席或读屏时回退该文本），
   点阵下一行日期；明细恒有最近校准与估计误差，下一次重试、最近失败来源、最近失败原因三行只在实际有记录时出现；
   说明句＝状态说明后接「不会修改电脑时间。」（演示态只写状态说明）；「校准来源、学校 HTTP 时间、上次退出」收进
   「时间来源」折叠，末尾写「差值只用于诊断，报名按北京时间执行。」；不再有右上 ×；
   按钮「重新校准时间」（校准中禁用；失败与重试态「重试校准」）；每秒走字与顶栏共用同一份时间与色调；
   卡片顶边小三角对准顶栏时间入口，页脚悬停写「点一下可以固定」、固定后写「Esc 关闭」。
   顶栏/现在线（含每秒 tick 重绘）/分类/倒计时/LED/登录剩余/日志统一业务时刻，
   前端日志使用业务北京时间；worker 已带真实源时间的日志不重复添加接收时间。
   缺可信时间的前端日志标「待校准」；「今天」筛选使用北京自然日，不随 OS 时区改变。
   `nextOpen` 在无可信时间时仍返回完整空目标（best/bestId/openId/futureId=null，
   openNow=false），避免 undefined 被误判成有效倒计时，LED 同样显示待校准。
   未校准显示「待校准」。**年龄与误差（CB04）**：`age_s` 只用于 300/900 秒门禁与
   「最近校准」展示；最近校准由权威 `age_s` 加接入后的经过时长推导，F5/bootstrap/
   同代轮询都不续期；采样后漂移只按接入后的单调经过时长计一次，不把采样前漂移
   重复叠加到可用性判断。门禁：时钟不可用时开始按钮禁用（单一可见原因
   「北京时间未校准」）、后端拒绝启动；运行中失去校时停止自动动作（恰一次 plan_done：
   canceled + 原因）——已提交未决保留 unconfirmed/次数，零提交不算失败。
   **未知文案（CB05）**：只有学校确实没给 `sign_start` 才说「报名时间待公布」；
   有已知 `sign_start` 但本机暂时没有可信当前时间时，保留绝对日期/时间并标
   「待校准」，不得整体分进「待公布」或断言没有可报名场次；大屏只显示
   「时间待校准」+ 一个恢复入口（打开现有时间详情），依赖时钟的下一场/可报名计数
   显示「待确认」而不是伪 0/6；学校已报名等静态事实保留。恢复校准后原地重算
   分组/计数/倒计时，选择与重试策略不丢。
   **单调经过时长（CB06）**：请求超时、对账期限、暂存终态 TTL、桥接等待等期限一律
   使用 `performance.now` 同域单调读数，OS 墙钟前移/回拨不得提前或延长；
   `request_id` 唯一性与 OS 诊断差值仍可用 `Date.now`。
   登录估算用 `session_timing_v2`（凭证摘要+saved_epoch+time_source+uncertainty，
   仅登录成功路径建立），生命周期跨关闭时长用 `lifecycle_v2` 业务 epoch（晚校时倒推
   启动 epoch；本次取 epoch 失败时 quality=unknown，不拿旧心跳凑可信关闭事实；
   run_id 归属与写回在同一跨进程事务内核验）；旧墙钟文本不迁移、不猜偏移。
   用户偏好和生命周期共用跨进程事务；线程锁与文件锁共享单调期限，拿锁超时不绕锁
   写入。保存失败回执 ok=false，界面保留本会话设置并最多自动重试一次；新值优先，
   最终失败只记一条提示，不声称已落盘，不无限重试。
   demo 完全离线并标注「演示时间」。**这些规则不得在旧矛盾条款后追加互斥文本，就地生效。**


### 5.17 进程监督、结果分类与界面证据（现行验收契约，2026-10-26 最终收口轮）

对应复审 F01–F09。以下每一条都必须有行为证据，不以「源码里有这个字符串」代替。

1. **真实列表入口可独立成功**：`cmd_list` 用独立入口的 `fetch_activities()`（作用域内没有
   重试预算，保留既有有界网络超时）；`resolve_target` 按 ID（缺 `--at`）、按名称、按序号
   三条路径都把调用方传入的同一个预算对象传到网络层。学校零行输出 `[]`；4001 归因
   「登录态已失效」；网络错误归因「拉取活动失败」，不得说成登录过期。
2. **创建前归属 + 有界监督**：worker 以 `CREATE_SUSPENDED` 创建，建 Job（`KILL_ON_JOB_CLOSE`）
   → 归属 → `ResumeThread`，**归属成功之前 worker 主体一步都跑不了**；创建/设置/归属/恢复
   任何一步失败都结束仍挂起的自有进程、关掉全部自有句柄并抛启动失败，**不降级成
   「父进程活着才 taskkill」**。进度回调与日志一律移到所有权确定且锁已释放之后。
   父进程先退出、孙进程仍握着 stdout 时，到达「有效截止 + `SUPERVISE_GRACE_S`（5 秒）」
   必须结束监控并收走整棵树——退出条件不得以父进程仍存活为前提。监督等待用可取消
   `Event.wait`；释放 Job 句柄前必须先撤销并有界 join 监督线程，防止迟到的 watchdog 使用
   已关闭/已复用的句柄；读线程 join、`proc.wait`、清理各有上限，禁止在另一线程持读锁时
   同步 `close`。监督余量只做清理，不延长 worker 的提交预算。
3. **提交计数双通道归并**：`observed.attempts` 同时消费人话行
   `第 N 次提交：…` 与结构化 `[retry] kind=submit attempts=N`，按已承认的最大值归并，
   不重复累加，且不依赖 `status` 回调是否存在。
4. **结果分类贯穿界面（含停止与整屏视觉）**：`unconfirmed` 与 `auth_unavailable` 必须
   穿过 runner 返回、task 事件、`plan_done` 与 bootstrap 终态快照。任务卡标签分别是
   「待核对」「未提交」，配色中性，不画失败叉；计划总结按「已报名 / 报名未成功 / 待核对 /
   未提交 / 已取消」**逐项分列**（success 与 already_signed 合并为「已报名」，
   本次抢到与已报过的区分可另行增强），不得用 `unknown` 总数冒充「待核对」；两种未知同时存在时
   标题写「有 N 场需确认」；大屏与 LED 用同一份 `unknownLabel`。
   **停止只终止本地执行**：已确认的成功/已报名不被改写；已发出但没回应的保留
   `max(遥测次数, 已观察次数)` 并记 `unconfirmed`；只有一次都没提交才是普通取消。
   计划级主结论仍按用户停止显示「已停止」，未知场次**并列**说明。
   整屏边框由展示状态决定：含未知的计划用中性琥珀（`data-plan-state="attention"`），
   只有**确认失败**才用失败红；`paintBoardState`、标签、LED、结果框同源。
   琥珀色的例外（用户 2026-11-12 定）：点阵倒计时的琥珀只表示时间，不表示警告；其余「要你留意」的场合照用琥珀。
   含未知时禁止「都没抢到」「XX 场都没抢到」这类全失败断言；`auth_unavailable`
   不得出现「登录失效 / 请重新登录」，只给「检查网络后刷新」。
5. **单场信息不重复**（R18）：单场计划不在标题、摘要、任务卡三处复读
   「本批 1 场 · 每场独立结果」；任务卡只承载次数/最近原因，大屏承载当前阶段。
6. **地点全文可达**（R19）：大屏 `#selected-meta` 的地点默认最多两行，可聚焦按钮
   原生支持 Enter/Space 展开与收起（`aria-expanded`），展开后行高随内容增长、
   不覆盖下一条；表格 `.c-place` 同为 `role="button"` + `tabindex="0"` + `aria-expanded`，
   聚焦或 Enter/Space 都能展开全文，且展开/点击地点**不得改变勾选或开始计划**；
   不使用只靠 hover/title 的方式。
7. **可复用的离线 QA 证据**：`tools/qa/qa_runtime_reliability.py` 只绑定 `127.0.0.1`，
   原样读取 `local/ui` 四文件，只在 `app.js` 之前注入
   `local/tests/fixtures/runtime_bridge.js`；桥的未实现方法直接抛错，结果类方法必须
   两阶段（立即回执 + `onBackend` 事件）。外部请求全部拦截且必须为 0；端口占用报错
   退出、不杀占用者；无 Playwright/Edge 时标 blocked，禁止安装依赖。
   **用户可点击的动作必须用真实指针/键盘**（Playwright `locator.click`、`keyboard`），
   不许用 `element.click()` 调处理器冒充；`--ui-root` 只能指向对照副本，用来证明修复前
   的缺陷确实被断言抓住，正式场景永远读生产 UI。每个场景报告要记录动作、可见矩形、
   `elementFromPoint` 命中目标与 DOM 计数。
8. **视口与键盘实测**：常规 720×800、768×800、960×800、980×760、1120×800、1280×900，
   压力 746×512、680×480；720/768/960 是电脑最小宽与 100%/125% 缩放下贴半屏的中档实测点；
   覆盖首次未登录、检查中、未知、有效零活动、筛选空态、混合计划、未确认/鉴权未知、
   停止后未确认、同 owner 跨轮、完整 F5 终态、组件横幅恢复；键盘覆盖 Tab/Esc/Ctrl+F、
   引导跳过/重播、地点展开；弹窗开启时背景快捷键不穿透。截图必须非空且逐场景落到报告。
   **短窗验收判据是「可达」不是「在 DOM 里」**：`#rows` 必须有可操作高度，并且
   要么落在视口可见带内、要么整页可纵向滚动；每行要能滚到定位后由真实指针点中
   （命中目标必须是本行复选框，不是表头或分组标题），点完选择确实改变。
   禁止靠截断大屏结论、线路/停止、重试策略或帮助入口来换空间。
9. **筛选胶囊的选中语义**：`#chips` 的按钮用 `aria-pressed`（`true`/`false`）表达当前筛选，
   不得使用 `aria-selected`（对 button 非法）；`paintChips` 每帧同步 `aria-pressed` 与计数。

10. **完成态先提交、再发布；F5 恢复完整呈现**：`plan_done` 发出之前，必须在同一临界区
   提交 `_plan` 清空、`_last_plan` 终态快照与 request_id 对账记录，再释放锁调用外部
   `_emit`——同步回调里读到的完成状态必须是已提交的（`Api._lock` 非可重入，回调里再取锁
   会当场死锁）。旧计划迟到的 `plan_done` 不得清空/覆盖后来计划与它的终态快照。
   bootstrap 在同一临界区取「活动计划 / 最后快照 / busy」。界面侧
   `ingestBootstrapPlan` 对终态必须走与 `plan_done` 相同的呈现入口，恢复结果框、卡片
   次数与原因、LED、整屏边框、停止后动作与选择签名；恢复不置 busy、不重发
   `start_plan`、不重复写失败日志。同一 plan_id 已在屏上时也要推进状态，不能直接 return。
11. **跨轮次幂等只约束副作用**：请求身份与刷新轮次分成两层。`markRoundApplied` 的键含
   「消费代次」，同一代次内同一终态只生效一次；新一轮刷新允许用同一个 owner 的既有结果
   收口（否则页面会干等 100/130 秒）。日志/提示等一次性副作用按 `branch:request:tag`
   幂等，重放不再刷屏；旧轮的 ack/catch 不得收口新一轮的 pending。
12. **计划事件与终态快照按接纳代次归属**（P1，2026-10-26 归属轮）：Api 在最终接纳的同一
   临界区内维护单调递增 `plan_generation` 与「最近接纳计划」，**槽为空（`_plan=None`）
   不等同于「迟到回调属于最新计划」**——较新的计划可能已经结束；归属以代次判定，不随
   `_plan` 清空遗失。内部桥接事件与 bootstrap 快照携带 `plan_id`、`plan_generation` 与
   `request_id`。旧计划的 `plan/task/plan_done` 迟到时：可以完成它自己 request_id 的历史
   留档并按 request_id **只读对账**，但**不得**清运行中计划的槽、覆写较新计划的终态快照，
   也**不得**向当前界面广播。界面侧 `handlePlan`/`handleTask`/`handlePlanDone` 共用同一
   归属路由：事件只有属于屏上计划、或携带比已接纳更大的 `plan_generation`（新计划的事件
   **可能早于 start_plan 的 ack**）才可改当前状态；后到 ack 按同 plan_id 合并，不得清掉
   已收任务、不得把已收提交次数抹回；同计划重复终态只补详情，不把已定结论改成另一状态；
   被拒绝/取消的开始请求不得被旧事件复活成运行态；F5 以 bootstrap 权威快照建立归属后，
   旧事件不得覆盖。停止按钮的实际调用必须指向屏上当前计划的 `plan_id`。
   **开始 ack 不得复活终态**（终态早于 ack）：ack 只证明「已接纳」，不证明「此刻仍在
   运行」。`startPlan` 成功回执与 `adoptPlan` 对账在该计划已通过 `plan_done` 到达终态
   （completed/partial/failed/stopped）时，只清开始请求与计时器、幂等合并缺失信息，
   **不得** `setBusy(true)`、不得把任务从终态回写成旧 running/queued 进度——此时没有
   第二个 `plan_done` 会再来解锁；「提交中早到事件 + ack」的忙态路径保持不变。

### 5.18 完整安装器更新七态（现行验收契约，2026-10-28）

设置抽屉「版本与更新」区在 §5.15 的手动检查之上，增加**完整安装器下载并安装**流程。七态
（检查 / 可用 / 确认 / 下载 / 校验 / 安装 / 失败）是验收口径，**不是**把「打开发布页」
说成自动更新成功——发布页按钮仍是打开固定网页，永不等于已更新。

1. **状态集与唯一动作**：`idle → checking →（current | preview | unavailable | error |
   available | no_installer）`；有安装器时 `available → confirm → downloading → verifying →
   ready_to_install → launching`，任一步可 `failed`。每个状态**只留一个可做的动作**（2026-11-08
   按实现）：`available` 出「下载并安装」，`failed` 出「重新下载」（`error` 是检查失败、没有
   安装包可重下，出「重试检查」），`confirm` 出「确认下载」+「取消」，`downloading` 出
   「取消下载」，`verifying` 出禁用的「校验中…」，`ready_to_install` 出「启动安装程序」
   （计划运行中改「仍然启动安装程序」），`launching` 出「启动中…」、启动成功后换
   「关闭本工具…」；`checking/downloading/verifying/launching` 禁用「检查更新」，其余态只留
   「检查更新」（`checking` 写「检查中…」、`error` 写「重试检查」）。按钮多于一个可点即不合格。
2. **检查不自动下载**：只有用户点「下载并安装」**再点「确认下载」**才发 `update_download`；
   启动、打开设置、F5、重开设置都不下载、不安装、不启动安装向导。
3. **可用分两种**：`available` 表示 Release 里有可校验的安装包（名字、HTTPS Release 资产地址、
   `manifest.json` 的字节数与 SHA-256 全部对齐）；`no_installer` 表示没有安装包或清单对不上，
   此时只提示「前往下载页手动下载」并只保留底注的「打开发布页」链接钮——**绝不**给出无法校验的下载。
   草稿、预发布、非法版本、超大响应仍按 §5.15 归入 `error`，不进下载流程。
   - **实际下载类型与体积展示**：当更新检查结论附带 `download`（`kind` 为 `delta`、`full` 或 `installer`，`bytes` 为对应资产大小）时，新版本块与确认问句按实际将要下载的包分别显示「增量更新」「完整更新包」或「完整安装包」（确认问句为「安装包」）及对应体积；缺少 `download` 时退回安装包体积，无有效体积时省略体积说明与括号段。
4. **下载与校验**：`update_download(request_id)` 单飞后台执行；HTTPS、超时、大小上限、
   流式写 `<tmp>` 临时目录的 `.part` 半成品、边下边算 SHA-256。进度按 1 MiB 步进回推
   （`downloading` 左「已下载」、右「X / Y MB（N%）」，数字只来自后端回推，不用估计值；
   进度条 `role="progressbar"`，`aria-label` 为「安装包下载进度」，`aria-valuenow` 与填充宽度
   取同一百分比）；`verifying` 左侧写「下载完成，正在校验」、状态行写「正在比对大小和
   SHA-256…」。大小不符、哈希不符、断流、超限、取消一律**删除半成品**并保留旧程序与用户数据；
   `error_code="hash_mismatch"` 的错误框固定写「下载内容的哈希校验没通过，已放弃并删掉临时文件。
   旧版本和你的数据都没动。」，其余错误显示后端原话。
5. **取消**：`confirm` 阶段取消直接回 `available`；`downloading` 阶段点「取消下载」调
   `update_cancel`，后端置取消标记，下载线程在下一块之间停下、清理后回 `available`
   （`error_code=cancelled`），**不是**失败态，不显示红色错误。
6. **启动是最后一个用户确认**：`ready_to_install` 才出「启动安装程序」；`update_launch`
   先回推 `launching`（「正在启动安装程序…」）再启动，成功后状态行写「安装程序已启动。
   请先关闭本工具，再按向导完成安装。」，动作钮换「关闭本工具…」（启动中写「启动中…」并禁用）。
   **工具不自动退出、不自动重启**——关闭主程序由用户自己控制。启动器失败归 `failed`
   （`error_code=launch_failed`），旧程序与用户数据不变。
7. **局部归属与单飞**：更新状态只写设置抽屉「版本与更新」行（`#update-status` /
   `#update-progress-box` / `#update-flow`），不写登录态、组件故障、报名结果或运行记录。检查、下载共用一个单飞槽位，
   互斥不重入；`bootstrap.update_check` 用 `checking`（任一更新动作在途）+ `result` +
   `installer_path` 恢复在途与最近结论，新实例初始未检查。桥接拒绝、异常、丢事件都结束
   进行中状态（检查兜底 15 秒、下载/校验 60 秒续期看门狗），不冒充成功。
8. **数据与程序边界**：更新流程只写 `<tmp>` 临时目录；程序目录、`session.json`、
   `storage_state.json`、`ui.json` 全程不被读写。下载路径由检查阶段选定并由后端保管，
   启动只接受临时目录里已校验的产物，拒绝任意路径。
9. **首版范围**：只支持完整安装器；差分补丁、静默安装（`/VERYSILENT` 一类）、自动重启
   都不在本期。完整 ZIP 与独立 EXE 继续只提供发布页手动下载。

### 5.19 计划栏：草稿、运行、结果与停止确认（现行验收契约，决策 014，2026-11-06）

> 本节按实现写，文案逐字取自 `features/plan/state-draft.js`、`features/plan/view-draft.js`、`features/plan/state-led.js`、`features/plan/view-led.js`、`features/plan/view-controls.js`、`features/plan/view-dock.js`、`features/shell/view-band.js`、`features/shell/view-banners.js`、`features/plan/view.js`、`features/plan/state-board.js`、`features/plan/state-task.js`、`features/login/view.js`、`features/plan/actions-start.js`、`features/plan/actions-run.js`、`features/plan/actions-events.js`、`features/login/actions-browser.js`、`index.html`，
> 并与 `design/specs/copywriting.md` §6.1 / §7.1 / §9.1 同步；与旧小节冲突时以本节为准：
> §5.13 第 2 条里「停止确认」是原生 dialog 且以「继续等待」收口的写法已过时（现为下面的整窗遮罩，按钮「继续计划」），
> §5.14 第 4 条 `data-plan-state` 在 `idle/running/completed/failed/partial/stopped` 之外还有 `attention`（含待核对的警示终态）。

**结构**：计划栏 `#board` 自上而下是标签行（`#board-tag`，右侧「清空」与中窄档的「返回列表」，均为 28px 高小按钮、不带下划线）→ 点阵屏（`#led-box`）→ 大数字（`#plan-stats`）→
标题（`#selected`）→ 副行（`#selected-meta` / `#board-text`）→ 冲突框（`#plan-conflicts`，完整显示、不限高）→ 票区（`#plan-tickets`；已选少于 3 场且不在修改中时，清单末尾有不可点的虚线空位「在左边继续勾选」）→
开始前提醒分组卡（`#plan-prewarn-card`，卡头左「开始前提醒」、右「只提醒，不拦你」；每条左侧 3px 色条、条目间 1px 细线，原有按钮在行内右侧）→ 尝试设置行（`#policy-line`，「修改」同为小按钮）→ 路线图（五站竖排：左侧节点连线、中间站名、右侧右对齐等宽时间，站名与时间都不截断）→ 运行提醒 → 任务卡（`#plan-tasks`）→ 结果 → 页脚按钮；
页脚主按钮上方依次是提醒跳转按钮（有提醒时「有 N 条提醒，开始前先看一眼」，点击把分组卡滚进可见区）与检查条（`#plan-checks`）；
停止确认遮罩 `#plan-stop-ask` 在 `</main>` 之后（2026-12-13 起盖住整个窗口，不再是 `#board` 的子元素）。草稿、运行、结果是三个互斥分支，由 `S.busy` 与 `resultMode()` 决定：
运行中只留标题下一行说明和任务卡，结果页另有独立分支，不再借用草稿的「下一场 / 已选 N 场」。中窄档底部计划条（dock）与计划栏同四态：草稿按「还差一步 > 提醒 > 摘要」取副行，修改中与运行中沿用计划栏文案，结果态与结果页同源且不给「开始」。

**结果页状态机**：`S.resultOpen` 显式标记，`plan_done` 打开，下列情形关闭：完成 / 重新选择 / 新计划被接纳 / 用户改了勾选（靠选择签名比对识别）/ 进入修改。
成功场次被自动移出选择集合时只同步记下的选择，不关结果页。`resultMode()` 还要求：不在运行、不在修改、有任务、计划状态为终态。

**计划栏标题区状态机**：标签、标题、副行与地点时间这一块由 `local/ui/features/plan/state-machine.js` 的 `boardPhase` 认状态，
`local/ui/features/plan/view.js` 的 `BOARD_STYLE` 按阶段取样子。阶段共十九个，按下面的先后命中第一个：

- `first_use` 首次使用（没在跑、从没登录过、组件没坏）；
- `logging_in` 登录中（浏览器登录窗口等用户登完）；
- `result` 结果页（标签、标题、副行都来自 `resultView()`，不写地点时间）；
- `terms_hold` 条款没同意且没选活动（已暂停，副行说停用了哪些功能）；
- `broken` 组件缺失（不可用）；
- `list_error` 列表加载失败且手上一场也没有（需重试）；
- `list_loading` 列表加载中且没选活动（加载中）；
- `run_target` 在跑且执行阶段是等开放 / 已开放未提交 / 提交中（标签取 `runTagText`，标题是目标场名，副行取 `runCaption`）；
- `run_settling` 在跑且任务都结束（汇总中）；
- `run_preparing` 在跑且没有可执行任务（准备中）；
- `next_open` 没选活动、有下一个目标且此刻已开放（开放中，地点时间写在副行位置）；
- `next_upcoming` 同上但还没开放（下一场）；
- `school_empty` 列表就绪而学校返回 0 场；
- `clock_pending` 列表就绪、没有可信现在、不是演示（时间待校准，副行带「查看时间详情」按钮）；
- `none_eligible` 列表就绪但没有可执行目标；
- `none_upcoming` 列表没就绪也没有目标；
- `selected_paused` 选了活动且条款没同意；
- `editing` 选了活动且正在修改；
- `selected` 选了活动的其余情形（报名计划）。

先后：首次使用最先，但要求没在跑且组件没坏；登录中压过结果页与后面一切；结果页压过条款暂停、组件坏、列表态与草稿态；
条款暂停只压「没选活动」这一侧，选了活动落到 `selected_paused`；组件坏、列表失败、加载中三支都要求没在跑，后两支还要求手上一场也没有；
在跑的三支压过所有空态与草稿态；没选活动时「有下一个目标」压过四种「暂时没有」；选了活动时条款暂停 > 修改中 > 报名计划。

浏览器登录窗口开着时（`S.login.loginPending` 为真）`S.busy` 也为真，但那时没有计划在跑：整屏外框按没在跑画，标题区写「登录中」，两者一致（用户 2026-11-16 定）。
画板上的新转移已按现状接上：停止没成功见本节「修改计划停止没成功」；开始请求的确认中与结果未确认、修改中的几条退出按现状呈现，不再单列。

#### 草稿

**空选（草稿，标签 / 标题 / 副行）**，按下表自上而下第一个命中的为准：

| 情形 | 标签 | 标题 | 副行 |
|---|---|---|---|
| 从没登录过 | 首次使用 | 登录后开始 | 活动会在登录完成后自动加载。 |
| 登录窗口等待中 | 登录中 | 正在打开登录窗口 | 在浏览器里登完再回来；中途关掉窗口会保留原来的登录状态。 |
| 条款没同意 | 已暂停 | 同意条款后才能报名 | 登录、活动列表和报名计划都停用了。帮助和设置照常可用。 |
| 条款状态没能确认 | 已暂停 | 重新确认条款后才能报名 | 登录、活动列表和报名计划暂时停用。帮助和设置照常可用。 |
| 程序组件缺失 | 不可用 | 暂时不能报名 | 程序组件缺失，处理办法在顶部提示里。 |
| 列表加载失败 | 需重试 | 活动暂时没加载 | 具体原因看左边列表的提示。 |
| 列表加载中 | 加载中 / 北京时间校准中 | 活动列表正在加载 / 北京时间校准中，稍后加载活动 | 先等这一次加载结束；校时在几秒内就绪时会先显示校准提示再出列表。 |
| 有下一场 | 下一场（已开放时「开放中」） | 活动名 | 地点与举办时间；票区下面有按钮「选这一场」 |
| 学校返回 0 场 | 暂时没有 | 学校当前没有活动 | 稍后刷新再看。 |
| 时间没校准 | 时间待校准 | 时间待校准 | 校准北京时间后才能判断哪些场次可以报名。+ 按钮「查看时间详情」 |
| 列表有活动但没有可执行目标 | 暂时没有 | 没有可报名的场次 | 列表里的活动已报名、已截止或还没公布报名时间。 |
| 其他 | 暂时没有 | 近期没有要开放的活动 | 可能还没公布报名时间，也可能都报过了。过一会儿点「刷新」看看。 |

「选这一场」只在：没选活动、有下一场、列表已加载、条款已同意、不在结果页时显示，位置在票区下面。

**选了活动（草稿）**：标签「报名计划」（修改中为「修改中」，条款没同意为「已暂停」）；标题一律「已选 N 场」；
副行一句汇总「X 场立即报名，Y 场预报名等开放」，为 0 的一半不写；地点、时间和场名都在票里，不再复读。
票按开放批次分组，批次头写「现在」（说明「立即报名 N 场」）或 HH:MM:SS（跨天加「明天 / 后天 / N 天后」，说明「预报名，同时提交 N 场」，单场「预报名 1 场」）。
尝试设置一行概括「尝试 <时长>，<最多 N 次 / 不限次数>」，按钮「修改」（展开后「收起」），只在草稿显示。

**检查条**（`✓` / `!` 小标记）：
- 程序组件缺失：只列一条「程序组件缺失」；条款没同意：只列一条「还没有同意使用条款」/「还没有同意新版条款」/「条款状态没能确认」。
- 其余只列没满足的：「登录状态待确认」（登录 unknown 或 checking）/「登录已失效」/「正在登录」/「还没有登录」，以及「北京时间待校准」。演示模式不查这两项。
- 全满足时：有开始前提醒就不显示检查条；没有提醒就只留一条 ✓，选了活动写「登录、北京时间和举办时间都没问题」，没选写「登录和北京时间都没问题」。

**开始前提醒**（只提醒不拦；有提醒时主按钮改叫「仍然开始报名计划」）：
1. 断网：「现在连不上网。到开放时间还没恢复，就提交不出去。」
2. 沿用上次校准：「北京时间在用上次的校准结果，误差<…>，工具正在自动重试校准。」（拿不到误差就去掉「，误差<…>」一段）
3. 仅在登录有效时出现，最晚一场要等 1 小时以上又没开全自动登录：「要等到<[明天 / 后天 / N 天后 ]HH:MM>，<原因>。中途登录失效要你<输验证码 / 重新登录>；开放前 100 秒内失效，那场就结束。」
   原因三选一：「验证码识别没装」（按钮「去安装」，此时写「输验证码」）/「保存的密码学校不认」/「自动登录没开」（这两种按钮「去保存」，写「重新登录」）。
4. 「直到报名截止」但有场次没给截止时间：「「<第一场名>」[等 N 场]没给报名截止时间，“直到报名截止”对它只会尝试 2 分钟。」
5. 最晚一场在 24 小时以后：「有场次在 24 小时以后才开放，计划要一直运行到那时。这段时间电脑不能关机或睡眠。」

**还差一步**（开始按钮禁用时写「还差一步：<缺什么>」，能就地解决的带一个按钮）：
- 程序组件缺失：「程序组件缺失，看顶部提示」；条款：「先重新确认条款」/「先同意新版条款」/「先同意使用条款」+ 按钮「查看条款」。
- 「还没有登录」+「去登录」；「登录已失效」+「重新登录」；「登录状态还没确认」+「刷新」（学校接口正在校验时不给按钮）；「正在自动登录」/「正在登录」。
- 「北京时间还没校准」+「重新校准」（直接触发重新校时）；「活动列表还没加载」+「刷新」。
- 「先在时刻表勾选活动」；学校没有可选活动时「学校还没有可选的活动」+「刷新」；「已选场次有问题，看上面的提醒」。

**主按钮**：「开始报名计划」/「仍然开始报名计划」/ 修改中「重新开始计划」/ 时钟不可用「北京时间未校准」/
「正在确认是否启动…」/「正在提交…」/ 运行中「计划运行中」。

**修改中说明**（`#edit-note`，三句拼成）：「计划已暂停，重新开始前不会自动报名。」+ 有已结束场次时「已结束的 N 场不受影响。」+
离最近一场开放不到 300 秒时「离最近一场开放只剩 <时长>。」。按钮「放弃修改，按原计划继续」。

**修改计划停止没成功**：由「修改计划」发起的停止没成功时，运行记录先写原因（后端拒绝时用后端给的说明，没有就写「当前没有这个计划」；桥接异常时写「[X] 停止计划失败：<错误>」），再按快照对账补一句：快照说计划还在跑写「停止没成功，计划继续运行」；快照说已不在写「计划已经结束，修改作废」（新拟）；拿不到快照时也写「停止没成功，计划继续运行」，不替后端下结论。计划栏回到运行中，不留「修改中」。

**草稿 LED 小字**（点阵下一行）：「同意条款后才能报名」/「重新确认条款后才能报名」/「时间待校准」/「正在加载」/「活动未加载」，均灭灯；
有倒计时时「下一批开放 <时刻>」（最后 10 秒点阵转红）；全已开放时倒数勾选里最早的报名截止「离截止 <截止时刻>」（最后 10 秒转红），勾选里都没有截止时间就收起点阵、只写「已开放，可以立即报名」；开放时间没公布「开放时间 待公布」；
没选活动时「最近开放 <时刻>」，目标已开放时同上按它自己的截止倒数或收起；什么目标都没有「暂时没有目标」。

#### 运行中

**运行中（标签 / 标题 / 一行说明）**：标题是执行目标的活动名；标题下只留一行说明，不写地点时间。

| 阶段 | 标签 | 说明 |
|---|---|---|
| 提交中，多场 | 正在提交（红） | 正在提交 N 场，每场结果单独显示。 |
| 提交中，单场 | 正在提交（红） | 已提交 N 次，最近：<原因>（没有原因则不写「，最近：<原因>」） |
| 已开放、还没真正提交 | 准备报名 | 已开放，正在准备提交。（多场：已开放，正在准备 N 场，每场结果单独显示。） |
| 等开放，多场 | 等开放；离开放 5 秒以内「即将开放」 | 这一批 N 场同时提交，到点自动开始。 |
| 等开放，单场 | 同上 | 这一场等开放，到点自动开始。 |
| 还没有任务 | 准备中 | 标题「正在准备报名」，说明「计划已经接管，正在核对每一场的开放时间。」 |
| 任务都结束、结果还没汇总 | 汇总中 | 标题「正在汇总结果」，说明「每一场都结束了，正在汇总这一轮的结果。」 |

**运行 LED**：提交中整块红色，小字「本次尝试到 <HH:MM:SS>」，截止未知写「待定」；已开放没提交「已开放，准备报名 N 场 准备中」；
等开放「开放时间 <HH:MM:SS>」（最后 10 秒转红），没公布「待公布」，没校准「待校准」；准备中 / 汇总中「计划状态 准备中 / 汇总中」。时刻跨天时前面加「明天 / 后天 / N 天后」。

**运行提醒**（`#run-warn`，登录失效时才出现）：
- 电脑在自动登录：「登录失效了，电脑正在自动登录。计划照常等开放，不用你管。」；正在提交时「登录失效了，电脑正在自动登录（最多约 20 秒），成功后接着提交。」
- 来不及（有场次在提交，或最早一场离开放不到 100 秒）：「登录失效了。<正在提交 / 离开放不到 100 秒>，来不及重新登录，<正在提交的场次 / 这一批>会以“登录失效”结束。」，后面还有场次时加「后面的场次等它结束后重新登录就行。」
- 来得及：「登录失效了，计划还在等。只要在 <时刻> 前重新登录，计划照常继续；否则 <时刻> 开放的那批会以“登录失效”结束。」+ 按钮「重新登录」。前一个时刻是最早一场开放减 100 秒。
- 来得及且登录胶囊是「要你输验证码」（用户 2026-11-14 定的第 13 条原文）：「登录失效了，电脑认不出验证码。只要在 <时刻> 前输完验证码，计划照常继续；否则 <时刻> 开放的那批会以“登录失效”结束。」+ 按钮「输入验证码」（`data-act="login"`）。两个时刻的取法与上一句相同；来不及时不分要不要输验证码，照旧写来不及那句。
- 停止没成功（桥接异常，计划照常进行；登录提示优先）：由「修改计划」发起时写「没能暂停，计划照常进行。」（画板），否则写「没能停止，计划照常进行。」（新拟）。说明留在运行提醒里，修改说明随修改态一起消失，运行记录仍写原因和「停止没成功，计划继续运行」。后端回「当前没有这个计划」时不写这两句：按 `bootstrap` 快照对账，快照里没有计划就收掉忙态与「正在停止」。窗口重新可见时若快照 `busy` 为假，也收掉残留的「正在停止」。

**底部**：说明「可以最小化窗口，但不要关闭工具或让电脑睡眠。」（从手机开始的计划追加「这个计划是从手机开始的，在电脑和手机上都能看进度、停止。」）；
按钮「修改计划」「停止计划」（停止中「正在停止…」）。

**修改计划说明**：有场次在提交「有场次正在提交，现在不能修改。」/ 有场次 100 秒内开放「有场次 100 秒内开放，工具已在准备，现在不能修改。」/
其余「还没提交的场次可以放回草稿，改完要重新开始。」；没有还没提交的场次时按钮同样禁用。

**任务卡**（运行中和结果页）：名称 + 标签同排，说明在下，按钮另起一行。

| 状态 | 标签 | 说明 |
|---|---|---|
| 排队 / 等开放，开放时间没公布 | 等待开放 | 提前准备，开放时间待公布 |
| 等开放，还没准备好 | 等待开放 | 提前准备，等到 <时刻> 开放 |
| 等开放，页面已准备好 | 等待开放 | 已准备好，<时刻> 开放时提交 |
| 已开放，还没真正提交 | 准备报名 | 已开放，正在准备提交 |
| 提交中 | 提交中 | 已提交 N 次（上限 M 次 / 不限次数）。最近：<原因>，重试到 <时刻>；截止未知写「等待提交结果」；不写阶段名 |
| 等电脑自动登录 | 同阶段标签 | 电脑正在自动登录，换上新登录态后接着提交 |

运行中的任务说明前带模式前缀（「预报名 · 」/「立即报名 · 」）。「已准备好」要求记下的准备时刻已到，按提交方式取（直接提交看监测开始，页面点击看活动页打开）。
排队和等待中的卡片有按钮「取消这一场」。提交方式另起一行小字：「直接提交，不经过活动页」/「改用页面点击[：<原因>]。活动页已提前打开」。

**登录胶囊（计划运行中）**：学校没明确说失效时保持「已登录」（说明「登录状态保持不变；计划进度见报名区域」，停止中「正在停止计划；已报名的场次不受影响」）；
学校明确返回失效（`expired`）时改走「登录已失效」，电脑在自动登录时走「自动登录中…」，这样计划栏运行提醒和顶部「登录已失效」横幅才出得来；
网络原因的「登录待确认」运行中仍保持「已登录」。

### 登录状态机

顶栏胶囊的认结论由 `local/ui/features/login/state-machine.js` 的 `loginPhase` 统一产出，阶段先后与原判断一致。

- `plan_running` 表示计划运行中仍沿用学校确认的登录结论，胶囊显示「已登录」或「未登录」。
- `demo` 表示演示模式，胶囊显示「演示模式」。
- `auto` 表示电脑正在自动登录，胶囊显示「自动登录中…」，圆点转成蓝色圆环并转动。
- `logging_in` 表示浏览器登录窗口等待用户完成，胶囊显示「登录中…」。
- `checking` 表示正在向学校校验，胶囊显示「检查登录…」。
- `never` 表示没有登录过，胶囊显示「未登录」。
- `unknown` 表示学校暂时没有给出结论，胶囊显示琥珀色「登录待确认」。
- `expired` 表示已登录过且学校确认失效，胶囊显示「登录已失效」。
- `valid` 表示学校确认登录有效，胶囊显示「已登录」。
- `unset` 是没有任何分支命中的初始结论，胶囊沿用「未登录」。
- `terms` 表示条款未同意，覆盖除演示、自动登录和登录中的其他结论，胶囊显示「等同意条款」。
- `rechecking` 是有效登录收到新的校验请求时的确认中，映射为 `view.state=checking`，胶囊保持绿色「已登录」，圆点转成绿色圆环并转动，副句「正在确认」；详情卡按阶段覆盖为绿色标签「登录有效」。新拟说明为「正在向学校确认登录状态；确认之前先不开始新的报名」，开始报名仍等学校结论。
- `needs_code` 是后端 `auto_state=handoff` 或 `blocked` 且原因是识别缺失，映射为 `view.state=bad`，胶囊显示新拟文案「要你输验证码」。详情卡按阶段覆盖为琥珀标签「要你输验证码」。说明分两种：识别缺失时为新拟文案「电脑这边认不了验证码，输入验证码就能重新登录」，转人工时为新拟文案「电脑没认出验证码，输入验证码就能接着登录」。横幅标题为新拟文案「要你输验证码。」，计划运行时正文为用户定稿「报名计划还在等，开放前 100 秒以前输完就照常继续。」，计划不运行时正文为「电脑需要你输入验证码才能继续登录。」，并提供「输入验证码」。`blocked` 的其他原因仍按 `expired` 显示「登录已失效」和重新登录横幅。
- `retry_later` 是后端 `auto_state=backoff` 且还有剩余等待时间，映射为 `view.state=bad`，胶囊显示「登录已失效」，副句按剩余秒数向上取整为新拟文案「N 分钟后再试」，说明为新拟文案「电脑自动登录这次没成功，N 分钟后会再试；也可以现在重新登录」。
- 验证码步点击「改用浏览器登录」时，已存在用户发起的登录场会先显示新拟文案「正在切换…」，取消返回后再关闭对话框并打开学校登录页；保存的密码不对和电脑自己的自动登录场仍直接关闭。

`S.login.view.state` 仍只有 `ok`、`none`、`demo`、`pending`、`checking`、`unknown`、`bad`、`terms` 八个取值。`S.login.view.phase` 承载上述 14 个阶段，横幅据此区分「要你输验证码」。前端只接受后端 `auto_state`，`S.autoLogin` 是 `auto_state=running` 的镜像。

**「自动登录中…」何时退出**：只有后端 `auto_state=running` 时成立。`handoff` 显示「要你输验证码」，`blocked` 且 `auto_block=ocr_missing` 也显示「要你输验证码」，`backoff` 且仍有剩余时间显示「登录已失效」和「N 分钟后再试」，`idle`、`manual` 或剩余时间到点后都不显示「自动登录中…」。载荷没带自动登录字段时保持上一次，只有结论为 `valid` 或演示模式时收回成 `idle`；前端自己判出的「暂时无法确认」（100 秒超时、请求失败、条款回绝）没有后端字段，胶囊保持后端上一次给的样子，后端状态一变一秒内会推 `login_auto`，下一次校验也会带新值。`login_auto` 事件变化时立即按同一套规则重画。

**手机页登录行**依据 `login.session_present`、`login.session_expired` 与最近一次学校校验（`login.last_check_state`）按四态呈现前半句：`valid` 写「电脑上的登录有效。」，`expired` 写「电脑上的登录已失效。」，`unknown`（含缺字段或非对象）写「电脑上的登录状态还没确认。」，`never`（`session_present === false`）写「电脑上还没有登录。」。电脑这一场静默自动登录还在进行（中继 `origin=auto`、`live`、未转人工，或快照 `login.recovering` 为真）时，登录行整句写「电脑正在自动登录。」（`never` 态）或「电脑正在自动重新登录。」（其余态），不出失效横幅；转人工后失效提醒回来。电脑把这一场交给用户输验证码以中继 `handoff` 为准（`live === true && handoff === true`），交接后重登面板引导句统一写「电脑没认出验证码，换你来输。账号密码由电脑自动填写。」。

#### 结果页与停止确认

**进出时机**：计划结束（`plan_done`）进结果页，计划栏变成独立分支，直到下面任一情形才离开：点「完成，回到活动列表」（回到空草稿，
中窄档回时刻表）；点「重新选择未成功的场次」；开始新计划；用户自己在时刻表改了勾选；进入修改。成功场次被自动移出选择集合**不**会关结果页。
结果页不显示票区、尝试设置、检查条、开始前提醒、还差一步、选择提醒与冲突框、「清空」；只有计划结束且有任务时才有结果页。

**大数字**（最多六格，只显示不为 0 的，自左至右顺序固定）：已报名 / 名额已满 / 报名未成功 / 错过了 / 待核对 / 已取消。
- 已报名含报名成功、已报名，以及「刷新核对」后学校列表已显示报名的场次。
- 报名未成功含学校明确失败的场次，以及没提交的场次（登录状态无法确认）；名额已满、待核对分开数。
- 不数还在排队 / 等待 / 提交中的场次。

**标题与副行**，按顺序判断：

| 情形 | 标签 | 标题 | 副行 | 外框 / 小 LED |
|---|---|---|---|---|
| 用户停止 | 已停止（有待核对时「已停止，需确认」） | 报名计划已停止 | 已提交的场次保留原状态，还没提交的场次已取消。 | 有待核对时警示框，否则中性 |
| 每场都已报上（且每场都已有终态） | 报名成功 | 报名计划完成 | 每场结束时都向学校核对过。 | 绿框，小 LED ✓ |
| 有报上的，也有别的 | 部分完成 | 报名计划部分完成 | 有待核对：有 N 场需要到活动页核对，结果以学校为准。／否则有名额已满：有 N 场名额已满，不是工具出错。／其余：结果以学校活动页为准。 | 警示框 |
| 没报上的，有待核对 | 需确认 | 计划已结束，有 N 场需确认 | 工具不会自动重发，到学校活动页核对。 | 警示框 |
| 电脑睡眠盖住了开放时刻，且没有提交过 | 错过了 | 电脑睡眠，错过了开放 | 运行计划时别让电脑睡眠：在 Windows 电源设置里把睡眠改成“从不”，并保持插电。 | 红框，不画小 LED |
| 只有名额已满 | 名额已满 | 这次没报上：名额满了 | 学校的名额在开放后被报满了，不是工具出错。 | 警示框 |
| 其余 | 未成功 | 报名计划没有成功 | 每场的原因都列在下面。 | 红框，小 LED ✕ |

只有全部报上和全部没成功才显示小 LED（缩小、没有下方小字），其余结果页不显示 LED。「错过了」只在没有报名未成功的场次时作结论；全部报上与只有名额已满的判断都要求没有错过了的场次。

**页脚**：「重新选择未成功的场次」（有能重选的场次时才显示）、「完成，回到活动列表」。可重选的是报名未成功、错过了和已取消的场次，
不含名额已满和待核对（工具不自动重发），并且要还能加入计划（没截止、没报上、不和已报名冲突）。

**结果页任务卡标签与说明**：
- 待核对：标签「待核对」，说明「已提交 N 次，没拿到确定回应；结束时向学校核对也没查到结果。去活动页看一眼，或稍后刷新核对。工具不会再自动重发。」，只有按钮「刷新核对」。
- 点过「刷新核对」后学校列表已显示报名：标签「报名成功」，说明「刷新核对：学校显示已报名」；还没显示：「刷新核对：学校列表还没显示已报名，可能有延迟，去活动页看一眼；本工具不会再自动重发」。
- 名额已满：标签「名额已满」，说明「学校说报名人数已满，这一场到此结束，不再提交。不是工具出错。」，已提交过再加「已提交 N 次」。
- 已取消：计划被停止时「计划已停止，这一场没有提交」，逐场取消时「你取消了这一场」。
- 报名成功：说明「学校回“<原话>”，结束时向学校核对过：已报名」，没有原话则「结束时向学校核对过：已报名」；标签「已报名」表示之前就报过。
- 错过了：标签「错过了」，说明「电脑睡眠期间到了开放时间，没有提交。」
- 没提交（登录状态无法确认）：标签「未提交」，说明「登录状态无法确认，本场没有提交 · 检查网络后刷新重试」。
- 其余失败：「提交了 N 次（<结束结论>）」，结论用后端的结束标签，没有则用停止原因的同义词（如「报名已截止」「达到最大提交次数」）。

**停止确认遮罩**（不是原生对话框；2026-12-13 起盖住整个窗口，确认期间列表点不到）：标题「停止报名计划？」；正文「工具会停止后续尝试。已经发出的提交仍可能成功，停止不会取消已成功的报名。」；
按钮「继续计划」「停止计划」。
- 点计划栏「停止计划」打开，焦点落「继续计划」。
- Esc 和「继续计划」只关遮罩、不停止，并把焦点还给计划栏的「停止计划」按钮（按钮不可用则不还）。
- Tab / Shift+Tab 只在两个按钮之间循环；Enter 交给当前按钮；Ctrl+F 和 / 不抢焦点；Esc 不会穿透去清空选择。
- 点遮罩里的「停止计划」：关遮罩（不还焦点），随即按钮变成「正在停止…」；若此时计划恰好已结束或已在停止，只关遮罩，不再发停止请求。
- 遮罩开着时计划结束，遮罩自动收起；焦点原本在遮罩里就移到「完成，回到活动列表」（不可见则落到计划栏本身）。


### 5.20 活动列表后台自动刷新（现行验收契约，2026-11-12）

活动列表每 10 分钟在后台自动刷新一次，等于替用户点一次顶栏「刷新」，但画面不能闪。实现在 `controllers/refresh.js` 末尾（`autoRefreshDue` / `autoRefreshTick` / `startAutoRefresh`），`app.js` 只在启动流程里起一次，并在窗口变为可见时补看一拍。

1. **周期**：距上一次列表刷新满 10 分钟才刷。「上一次」取列表成功与刷新尝试（成功或失败、手动或后台）中较晚者；手动刷新、登录成功后的刷新、取消报名后的刷新都会重新计时。由一个 30 秒的 `setInterval` 逐拍判断条件，不用 10 分钟的长定时器；刚尝试过的同一时刻不会被第二个 tick 连发。间隔用单调钟 `_monoMs`，「离开放多久」用业务钟 `bnowS` 与 `toTs`，不读本机墙钟。
2. **跳过条件**（任一成立这一拍不刷新，下一拍再看）：演示模式；没连上本机程序；条款未同意；已知断网；登录结论不是 `valid`，或登录窗口还开着；刷新按钮当前不可用（加载中、条款门、取消报名进行中，同 `updateControls` 对 `#btn-refresh` 的规则，直接读按钮本身）；开始请求正在提交（`S.starting`）；正在检查登录或正在拉列表；计划里还没终态的场次离开放不到 5 分钟、已过开放时刻、开放时间读不出来或业务钟不可用。计划运行中本身不拦（手动刷新也可用），只按场次时间判断；已终态的场次和已有终态的计划不算。
3. **窗口不可见**：`document.hidden` 为真，或后端 `window_visibility()` 返回 `hidden:true`（pywebview 隐藏窗口时 WebView2 是否把 `document.hidden` 置真无法离线验证，所以两个都问；老后端没有这个接口时当作可见）。不可见期间不刷新；从不可见变可见时，若已满 10 分钟，立即补刷一次（`visibilitychange` 里在原有 bootstrap 同步之后调一次 `autoRefreshTick`；那一步刚刷新过的话会因「正在拉列表」自己跳过，不连刷两次）。
4. **后台不闪**：`refresh(true, {background:true})` 不置 `S.listState="loading"`（不出骨架）、不置 `S.login.checking`（不进「检查中」）、不 `render()`、不开条款弹窗、不开结果框或横幅；兜底计时器（100 / 130 秒）改看内部 pending 标志收口。成功时走既有 `applyActivities` 成功路径：勾选保留仍在列表里的场次，筛选与滚动容器不动；「N 分钟前更新」照常显示上次成功时刻。
5. **后台失败**：保留原有列表与勾选，不切错误空态、不挂横幅、不写失败日志。回包失败、桥接异常、入队被拒、130 秒无回应四条路径统一累计次数，**连续 3 次**才在运行记录写一条「活动列表自动刷新连续 3 次没成功，列表还是 HH:MM 的；可以点「刷新」重试」（HH:MM 是最近一次列表成功的北京时间，不可得时写「列表还是上次的」），之后继续失败不再刷屏；任何一次列表成功（手动或后台）都把计数清零，要重新连续 3 次才再写。手动刷新失败的老行为不变（清空列表并显示错误空态；*2026-11-24 起补充：已有旧列表时的手动刷新失败由 §5.25 替代，改为列表上方内联提示并保留旧行与勾选，无旧列表失败仍走原空态*）。
6. **验收**：`local/tests/screens/test_ui_reliability.py::AutoListRefreshTests`（node 沙箱，逐条跳过条件都有「单独成立不刷、撤掉立即刷」的对照）与 `local/tests/desktop/test_application_services.py::WindowVisibilityTests`。真实窗口里隐藏到托盘时 `document.hidden` 的取值、10 分钟后台刷新是否无闪烁，需要真机确认。

### 5.21 设置抽屉「飞书提醒」（2026-11-24）

程序组在「本机数据」上方多一节「飞书提醒」，说明写「建一个只有你自己的群，加一个自定义机器人，把地址贴在这里。报名结果和登录失效都发到这个群。」

1. **控件**：地址输入 `#feishu-url`（`aria-label="飞书机器人地址"`，占位 `https://…`）、两个按钮 `#btn-feishu-test`「发测试消息」与 `#btn-feishu-save`「保存」、一行就地反馈 `#feishu-note`（`role="status"`，平时 `hidden`）。
2. **校验**：只认 `https://` 且带主机名的地址；`http://`、含空白、认不出主机的都不保存。空串是「清空」，不是非法地址。
3. **保存**：写回 `config.json` 的 `feishu_webhook`，其他键原样保留；文件位置：源码运行用 `local/config.json`，安装版与独立 EXE 用数据目录（`%LOCALAPPDATA%` 下）的 `config.json`，升级换版本目录不丢；启动时数据目录里还没有合法地址，会把旧版本目录或程序旁的地址迁过来，不删旧文件；现有 `config.json` 读不出来（权限、占用、不是合法 JSON）时拒绝保存、不覆盖原文件，提示「这次没有保存」。成功写「已保存，飞书提醒会发到这个群。」，清空写「地址已清空，不再发飞书提醒。」。
4. **测试消息**：走既有 `feishu_webhook` 适配器并核对飞书回包的业务码（`code` 或 `StatusCode` 为 0 才算发出）；成功写「测试消息已发出，去群里看看。」，网络失败写「测试消息没发出去（<异常类别>）：检查网络，或确认地址是从群里复制的。」，业务码非零或响应非 JSON 也算没发出去并给出原因——均不回显地址。
5. **反馈样式**：成功与提示用 `ph-note`，失败用 `ph-note ph-err`；只在保存或发测试之后出现，不写大屏、不进运行记录。输入框只在打开抽屉时对齐已保存的地址，之后的输入不被重画覆盖。
6. **推送口径不变**：报名结果与登录失效沿用现有通道（`grab.py` 结果卡片 + 基础设施里的 webhook 适配器），本设置只改地址，不另写发送。
7. **原型**：`design/prototype/workbench-2026-11/Main.dc.html` 的设置画板同节（地址、两个按钮、说明文字），实现与它同布局；交互是本地演示，不发真请求。

### 5.22 时间轴四层卡片、活动类型标签与筛选（2026-11-24，决策 014）

活动列表（桌面主窗口与手机页 `local/ui/m/`）改版为竖线时间轴 + 固定四层卡片，分组、排序、冲突检查与错过的判定一律沿用现有逻辑，原型对比见 `design/prototype/workbench-2026-11/`（`TimelineWide`、`TimelineCompact`、`TimelineMed`、`TimelineNarrow`、`TimelineShort`、`TimelineFilters`、`PhoneTimeline`）。

1. **时间轴节点与「现在」线**：每个开放时刻一个节点，同一时刻多场挂同一节点；尚未开放的节点下挂 2 场及以上时写「同时开放 N 场」（已开放、已报名、已截止分组不写）。节点四态：已开放（实心橙）、下一批（琥珀带光圈）、等待（空心灰）、待公布（虚线）。「现在 HH:MM」为一条细橙线加浅橙标签。
2. **四层卡片结构**（日期一律用 `MM-DD` 格式）：
   - **第一层**：勾选框、活动名、「ⓘ」简介按钮（仅桌面第一阶段，悬停写「活动简介」）、右侧一枚汇总奖励标签（学分与工资合在一枚内，同步中与未公布沿用现有 `rewardChips` 口径）。
   - **第二层**：活动类型标签（小方点加文字，不带外框；文字取 `type`，过长省略并提供完整悬停提示）、报名模式（立即报名 / 预报名）、退报规则（报后可退 / 报后不可退，`cancel_allowed` 为 `null` 时不写）、「MM-DD HH:MM 截止」、右侧倒计时或已开放时长与「下一场」标签。倒计时与「已开放」默认中性灰，只有下一批与 10 分钟内用琥珀色；选中态为浅蓝底。
   - **第三层**：固定列宽四格（举办、地点、签到、签退）。列表容器宽度大于 `45rem` 时一行四格并排，否则两行两格（通过 CSS 容器查询 `@container` 切换，不按窗口档位切换）。
   - **第四层（按需出现）**：琥珀底的时间重叠冲突提示、淡红「电脑在 HH:MM 开放时睡着了，没有提交 · 还能报 / 已截止」、以及既有的同步中与取消报名区。「不可加入」「错过了」「可取消至」「取消报名」现有行为全部保持（「错过了」自 2026-11-28 起只在第四层红字出现，第二层小标签已移除，见第 6 条）。
3. **窄档适配（< 720px，含手机页）**：时间轴竖线贴左、开放时刻挪到节点上方一行；卡片第二层不换行，放不下时省略截止时间，不显示「下一场」标签；第三层固定两行两格。
4. **筛选胶囊条与排序按钮**（2026-11-28 起，照原型 `FilterBar`）：「更多筛选」按钮、计数与折叠面板删除；搜索行下常驻一行胶囊条（`role="group"`），依次是开放时间（全部 / 今天 / 7 天内）、签到（全部 / 需要 / 无需）、签退（全部 / 需要 / 无需）、活动类型四个胶囊，各写「名称 + 当前值 + 小箭头」，点击在胶囊下方弹小菜单（圆角 12px、二档阴影、120ms 淡入）。开放时间、签到、签退是单选：点选项即生效（照旧走筛选状态并写偏好）并收起；活动类型是多选：选项固定先列学校的四类（思想成长、实践学习、就业创业、宿舍文化，按此顺序，列表里没有也显示），再列列表或已选里出现的其他类型（按名称排序），「其他」只在出现过时放最后，点选项切换且不收起，菜单底部一行左写「已选 N 类，可以多选」（没选时「可以多选」）、右为「清空」；一项都不选等价于不按类型筛选，筛选为空仍走现有「没有符合的活动」引导。条件生效（非默认值）的胶囊变蓝底蓝字、当前值加粗，右侧多一个 ×（可访问名「去掉条件：<名称> <值>」），点 × 只把这一项恢复默认（活动类型的值没选时写「全部」，选 1 类写类型名，选多类写「<第一个> 等 N 类」）；任一条件生效时行尾出现「全部清除」，只把这四项恢复默认并写偏好，搜索词、状态分段与排序不动。偏好不再写 `filter_open`（读到旧值忽略，不报错、不删键）。同一时刻只开一个菜单；再点同一胶囊、点菜单外、Esc 都收起，Esc 后焦点回到胶囊，Esc 的逐层关闭里菜单先于详情卡与对话框；键盘上胶囊可 Tab 聚焦，Enter / 空格开菜单与选中，上下键在选项间移动。宽度不够时胶囊条整行换行，靠右的胶囊菜单改为右对齐、不超出列表区。
5. **排序切换按钮**：排序不算筛选，从筛选中拿出；列表右上角计数与新鲜度后面放一个小按钮，写当前排序（「按开放时间」或「按活动名」）加双箭头图标，点一下在两种之间切换，取值与排序规则照旧并写偏好。
6. **已报名与已截止记号、分段计数与错过去重**（2026-11-28 起，照原型 `TimelineWide` 滚到底）：「已报名」「已截止」两组的行第一层不再画禁用勾选框，换成 15px 状态记号——已报名为绿色描边圆加对勾、已截止为灰色描边圆加横杠；记号 `aria-hidden`，行的可访问名称照旧含状态；待公布、不可加入、运行中与提交中的行仍是禁用勾选框。状态分段的计数写成「可报名 4」的样子：文字与数字之间留 5px，数字用等宽数字、颜色降一级。有睡眠错过红字（第四层「电脑在 HH:MM 开放时睡着了…」）的行，第二层不再画「错过了」小标签，红字保留（与手机页一致）。

### 5.23 活动简介问号入口与详情浮层（2026-11-24，决策 014）

桌面列表卡片活动名旁提供独立 `button`（「ⓘ」按钮，可访问名称「查看活动简介」，悬停写「活动简介」；2026-12-13 前是 `?`），点击阻止事件冒泡，不得触发行勾选或取消勾选。手机页第一阶段暂不展示简介浮层（2026-11-24 用户定）。

1. **浮层信息顺序**（照 `DescNormal`、`DescLong`、`DescEmpty`、`DescFail`、`DescScope`、`NarrowDesc`）：标题展示活动名称，副标题展示「类型 · 所在分组」；正文前先列关键事实（两列「活动时间」「地点」，及两行整宽「报名时间」「面向范围」）；其后为「简介」小标题与简介正文。
2. **纯文本与防注入**：学校返回的简介 `description` 与面向范围 `audience` 仅使用文本节点或 `textContent` 写入，绝不传入 `innerHTML`；简介正文保留换行，超过 160 字默认限高并给「展开全文 / 收起」切换。
3. **三态回落**：`description` 为空串 `""` 时固定写「学校未提供活动简介」；为 `null`（详情未同步）时写「活动简介暂时没同步下来」并附「重新获取」按钮，点击触发列表刷新，列表刷新进行中按钮禁用。
4. **面向范围解析**（状态层纯函数）：按 `audience_code` 分支：`0` 原样显示文字；`1` 写「分公司」一行，顿号连接名单，超过 3 个默认显示前 3 个加「等 N 个」并给「展开全部 / 收起」；`2` 写「年级」一行；`3` 拆出「年级」「分公司」两行（分公司同样折叠），某段拆不出时写「未写明」；其余代码或 `null` 时原样显示 `audience`，文字也为空时写「学校未公布」。
5. **焦点与关闭**：Esc、点击遮罩、关闭按钮均可关闭；打开时焦点移入浮层，关闭后焦点归还至触发的「ⓘ」按钮。

### 5.24 设置抽屉：登录组「还差 N 步」清单与程序组卡片（2026-11-24，决策 014）

设置抽屉的登录组与程序组与高级功能组统一为「一项一行」行式卡片（照 `LoginStepTwo`、`LoginStepCred`、`LoginStepOcr`、`LoginStepEnable`、`LoginStepReady`、`LoginStepBadPwd` 与 `ProgCard`）。

1. **登录组（「失效后自动登录 · 还差 N 步」）**：标题提示剩余步数，全部就绪时写「失效后自动登录 · 已就绪」。第一步为保存账号密码（未保存 / 已保存 / 保存的密码已失效三态，按钮「填写」或「修改」），覆盖并保留原登录恢复卡全部能力（仅本次运行、保存到本机、清除）；第二步为验证码识别（未安装写「去安装」，已安装未启用写「去启用」，已启用写「查看组件」；2026-12-14 起各档都是文字按钮、只跳到高级功能对应行，不在登录组就地启用）。所有状态直接读取现有凭据与组件状态，不另造判定源。
按钮主次（2026-12-14）：改变状态的用墨色实心（启用、启用手机控制、开启、保存、下载并安装）；打开、查看、跳转用文字按钮（去配置、去保存、去启用、检查更新、打开数据目录、查看条款）；清除账号密码、关闭手机访问用砖红文字按钮。卡片外框保留。

2. **程序组（单卡五项）**：把「关闭窗口时」「版本与检查更新」「本机数据」「条款与隐私」「飞书提醒」收进同一张设置卡片各占一行，每行副标题压成精简短句，细节与表单收进展开区；飞书提醒既有校验（只认带主机名的 `https://`、空串清空）、防覆盖写回、`#feishu-url`/`#btn-feishu-test`/`#btn-feishu-save`/`#feishu-note` 控件契约与测试消息行为保持不变（见 §5.21）。

### 5.25 列表加载/刷新反馈、顶栏状态过渡、可收起横幅与文案口径（2026-11-24，决策 014）

1. **加载与刷新三态**（照 `ListSkel`、`ListRefreshing`、`ListRefreshFail`，替代原「有/无列表统一清空展示空态」）：首次无列表加载时展示时间轴骨架屏；已有列表时刷新保留旧行与勾选，列表顶部显示细进度条与「正在刷新…」；已有列表时刷新失败不出全局横幅、不清空列表与勾选，列表上方显示内联失败条「没连上学校，下面还是 HH:MM 的列表，勾选都还在。」配「重试」按钮；无旧列表时失败仍走原有空态与引导。后台 10 分钟静默刷新（§5.20）保持无闪烁不变。
2. **顶栏状态过渡**：北京时间、登录、手机、刷新四个顶栏元素状态切换采用 `180ms` 淡入/颜色过渡（照 `TopTransitions`），成功打勾反馈约 `1.5s` 后自动褪回平静态。
3. **顶部横幅收起闭环**：横幅优先级照决策 014 第 12 条（同 §4）不变；一次性通知固定单钮「知道了」；可收起持续状态固定「主修复动作 + 收起」；条款未同意与运行环境出错（组件缺失/`runtime_error`）为硬门禁，不给「收起」。收起状态仅记在本次运行内存中，对应顶栏胶囊/按钮保留明显状态提示点（北京时间收起后胶囊文字写「北京时间待校准」），点提示入口可重新展开横幅；问题消除或切换为其他横幅原因时重置收起状态。
4. **设置内联提示关闭与全工具文案**：设置抽屉各子项的行内提示（说明、错误红条、成功提示）右侧提供 `×` 关闭按钮，仅收起该条并在下次结果变化时重新出现。全工具（`local/ui/` 与 `local/ui/m/`）用户可见短句照 [决策 017](../design/decisions/017-workbench-refresh.md) 与 [copywriting.md](../design/specs/copywriting.md) 落库（2026-11-24 起补充 §6；现行文案以代码为准，对照表见 git 历史）。

### 5.26 登录后自动启动与没跑完的计划提示（2026-11-30，决策 021）

照原型 `design/prototype/workbench-2026-11/Autostart.dc.html`，逐字见 [copywriting.md](../design/specs/copywriting.md) §11。

1. **设置抽屉「程序」组新增一行**（排在「关闭窗口时」之后）：「登录 Windows 后自动在后台启动」+ 开关 + 状态句 + 两句说明。状态句四态：关闭态「未开启」、正常「已开启 · 下次登录时在后台启动」、`rewrite`「已开启 · 启动项指错了，下次启动会自己改回来」、`moved`「启动项指向的程序不在了」。`unsupported` 时开关禁用、状态句写「源码运行时不支持」。
2. **第一次打开要确认**：点开关只弹 `#dlg-autostart` 确认框（标题「登录 Windows 后自动启动？」、三条要点、「先不打开」/「打开自动启动」），点「打开自动启动」才调 `set_autostart(true, true)`；回 `need_confirm` 时保持开关不动。
3. **`moved` 时的黄色提示条**：正文「下次登录不会自动启动」+ 按钮「改成现在这个」（调 `fix_autostart_entry`）。
4. **没配飞书时的蓝色提示条**：「工具在后台时你不一定看得到电脑通知，建议配好飞书提醒」+「去配置」（打开设置抽屉的飞书行）。
5. **顶部横幅（次级，排在条款、迁移、更新、组件之后）**：标题「上次的报名计划没跑完。」、正文「重启前这 N 场还没开放，没有替你接着报。」、逐行「<名称> · MM-DD HH:MM 开放」（最多 5 行，多出写「等 N 场」）、按钮「知道了」（`dismiss_unfinished_plan`）与「重新勾上这 N 场」（只把还在列表里、可报且不冲突的场次勾上，**不自动开始计划**）。
6. **隐藏时暂停走字**：窗口藏在托盘（`window_visibility` 的 `hidden`，或 `set_close_action` 返回隐藏）期间，`controllers/tick.js` 的每秒走字与点阵不再重绘，睡眠记账跳过这一段时间，不留一截「睡眠」误伤场次；窗口重新可见或获得焦点时补一拍恢复。

### 5.27 课表页（2026-12-14，决策 023）

照原型 `design/prototype/workbench-2026-11/Schedule.dc.html`，文案逐字见 [copywriting.md](../design/specs/copywriting.md) §13；焦点环沿用决策 014（浅底墨色、深底白色）。

1. **入口与互斥**：顶栏 `#btn-score` 右侧新增 `#btn-schedule`（日历图标、`.lbl`「课表」、`.lbl-s`「课表」，中档保留「课表」二字）。点击展开 `<section id="schedule" class="sched-sheet" role="dialog" aria-modal="true">`，盖住列表与计划栏，顶栏保持可见；打开时焦点移到页内关闭按钮，关上时还给 `#btn-schedule`。课表页与设置抽屉、我的二课抽屉互斥（三者同时只开一个）。
2. **版式与画法**：深色点阵头栏配琥珀点阵周次、上一周 / 下一周 / 点数字选周（1–22 格：本机存过、本周圆点、正在看琥珀底）、更新时刻与「重新查询」。正文一天一条轨道，08:00–21:00 从左往右线性排布：课为灰块（跨午休/晚饭按后端 `spans` 分段并虚线连接）；活动仅画已勾选（实心蓝）、计划里（斜纹）、已报名（绿底带对勾）三种缺口票签，跨天按学校日逐天画段、越出 08:00–21:00 用 `.cut-l` / `.cut-r` 标出，同日重叠分行堆叠；撞课时课块标「撞课」并叠加红色斜纹、票签上方画红线；今天轨道着色并画此刻竖线；每条轨道带读屏摘要；底部常驻说明「撞课只提醒，不拦你勾选；按规则自动加入不看课表。」。点击票签或课块弹小卡，票签小卡的「在列表里找到它」关课表并定位高亮对应卡片（被筛选隐藏时先清筛选）。
3. **卡片第四行**：仅对已勾选、计划里、已报名的活动且本机课表已配置时出现；仅读本机已存课表，不为这一行发桥接查询。该周已存且撞课写「和周X第 first–last 节「课名」重叠 N 分钟」（多门加「，等 N 门」）配「看课表」；该周未存或推不出周次写灰行「第 N 周的课表还没查过」/「这周的课表还没查过」配「查课表」；不撞课不出这一行。点击按钮打开对应周且不触发行勾选。
4. **状态、窄窗口与更新口径**：七种状态（不知道学号带「登录」、正在查、连不上区分该周有/无本机缓存、快开抢区分该周有/无缓存、这一周没课、未配置地址、其余错误码直显后端人话）均保留关闭与周次切换；页内不设学号输入框，也不显示学号。宽度小于 `1100px` 时轨道区横向滚动、星期列 sticky、课块隐藏教室并打开时滚向第一处撞课或此刻线。启动桥接就绪与同意条款后只读 `schedule_cached()`；打开与切周先画本机缓存再静默 `schedule_query([当前周])`，单飞且按递增序号丢弃过期回包；本机已有记录或本次打开过课表后，单调时钟每 5 分钟检查一次，满 6 小时且在线、非演示、已同意条款、已配置、非快开抢、无查询在途、窗口可见（含 `visibilitychange` 与 `focus` 恢复）时静默查本周与下周（第 22 周只查本周）。

## 6. 文案要求

> 2026-11-24 起补充：主界面与手机页短句按 [决策 017](../design/decisions/017-workbench-refresh.md) 与 `design/specs/copywriting.md` §1 执行（现行文案以代码为准，对照表见 git 历史），保留以下全部事实与风险信息点不丢失。

- 中文、第二人称、短句；不用「请」「您」这类客套，不用感叹号堆情绪。
- 不写技术词：不要「token」「接口」「子进程」「退出码」；用「登录态」「活动列表」「脚本」。
- 错误必须回答：**发生了什么 + 现在能做什么**。
- 可以优化措辞，但不能丢信息（下面这些信息点必须还在）。

必须保留的信息点：

1. 空列表按真实原因分派，不许一句话糊住四种状态：登录有效且学校成功返回 0 场 → 「学校当前没有返回活动」+「稍后点“刷新”再看」（**不得**再给登录/重新登录指引）；从没登录 → 「登录后查看活动」；确认失效 → 「登录态失效，先重新登录」；无法确认 → 「暂时无法确认登录态」+ 刷新（**不得**说成过期）。还没成功拉到过一次时显示未加载占位，不谎称学校零活动。
2. 未登录 / 失效：胶囊显示状态，主按钮仍是「登录 / 重新登录」
3. 成功：「报名成功：<活动名>」+ 建议去活动页确认一眼；计划运行中单场结果只落任务卡与运行记录，计划级结论由 `plan_done` 统一给出
4. 失败：「没抢到：<原因>」，原因可能为「名额已满」「页面还没放开」「登录态失效」「连不上学校站点」
5. 使用说明：三步（确认登录 / 选活动并开始 / 看结果）。第二步必须写出「再点「开始报名计划」」——**选择不等于开始**

## 7. 视觉方向（建议，不强制）

- 浅色底 + 白卡片 + 单一强调色（现用深绿 `#1F6F4A`，可换但整体统一）。
- 字号阶梯 12/13/14/16/20/24，行高 1.5–1.7，表格正文 13px。
- 8px 栅格；圆角 8（控件）/12（卡片）/999（胶囊）；阴影最多两层，不外发光。
- 只用系统字体栈（微软雅黑 / PingFang / system-ui），**不要引外部字体或图标库**（可内联 SVG）。
- 对比度按 WCAG AA：正文 ≥4.5:1，已报名的灰字也要看得见。

## 8. 技术约束（硬要求）

1. 纯静态：`index.html` + `styles.css` + `app.js`；无构建、无 npm、无 CDN（离线可用）。界面字体随程序附带在 `ui/fonts/`，不联网加载。
2. 内核是 WebView2（Chromium 110+）：可以用 flex/grid、CSS 变量、`dialog`、`backdrop-filter`；
   不要用需要 polyfill 的语法。JS 不要用 `type="module"`（file:// 下受限）。
3. **窗口分档**（决策 014，UI-B 已落地）：
   - 默认 1280×820，最小 720×680（逻辑像素，pywebview 按缩放换算）；
   - 宽（宽 ≥ 1040）时刻表 + 计划栏并排；中（720–1039）时刻表 + 底部计划条；
   - 窄（< 720）收起北京时间字样；矮（高 < 660）点阵屏缩到 13rem、计划栏内部可滚动。
   - 100% / 150% 缩放都不能错位；QA 额外覆盖 746×512 与 680×480 压力视口。
4. 首屏骨架 300ms 内可见；几百行要能顺畅滚动。
5. 键盘：F5 刷新登录状态和活动列表、Ctrl + F 跳到搜索框、Esc 关闭弹窗和详情卡、Tab 在按钮和活动之间移动、空格勾选或取消当前活动、`:focus-visible` 描边。
6. 入场券标志：顶栏、手机页 bar-logo 用 SVG 三条 path（viewBox 0 0 64 64）；
   `local/ui/brand/app.ico` 提供 EXE/托盘图标；`favicon.ico` 提供标签页图标；
   `apple-touch-icon.png` 提供手机添加到主屏图标。**设计真源在 `design/brand/`，只复制不改**。
7. **两个必踩的坑**（写 `app.py` 时踩过，改界面时别绕回去）：
   - `js_api` 方法里不要做阻塞操作——现有的 `check`/`list_activities` 是「起线程 + 事件回推」；
     前端也必须按事件驱动写，不能假设方法直接返回数据。
   - 不要给 `Api` 实例挂公开属性；也不要试图 `import` `app.py` 里的东西到页面。

**不改的**（架构计划管理，UI 计划不动）：RISK-001 那一行已关闭，保留历史登记。

## 9. 验收清单

> 2026-10-26 最终收口轮补充：新增条目对应 §5.17，旧条目已就地改为五视口口径。
> 历史截图与「385 例」等测试总数只描述当时那一轮，不作为本轮证据。

- [ ] 未登录 / 拉取失败 / 列表为空 三种状态都有明确引导
- [ ] 多选活动后，举办时段重叠项被明确提示并阻止启动；不重叠项可保留
- [ ] 同一 `sign_start` 的非冲突活动同时提交；不同 `sign_start` 的批次依次等待
- [ ] 冲突检查覆盖不同开放批次；缺失/非法活动时段不能静默进入计划
- [ ] 计划启动前后端都做校验，返回稳定 `plan_id/task_id`
- [ ] 单项成功、失败、已报名、取消不会覆盖其他任务；计划能显示部分完成
- [ ] 计划停止只取消尚未提交任务，已提交任务保留真实状态
- [ ] 「距开放」每秒更新，且不重排整表、不闪烁
- [ ] 可按活动是否需要签到、签退筛选；未知字段只在「全部」中保留，不误判为无需
- [ ] 抢报名成功/失败 结果条颜色+文案正确，一眼可见
- [ ] 登录成功后自动刷新列表，且不误报「没抢到」
- [ ] 使用说明可反复打开（不是只弹一次）
- [ ] 日志展开/收起正常，长日志不撑破布局
- [ ] 980×760、1120×800、1280×900 与压力视口 746×512、680×480 均无横向滚动条；100%/150% 缩放不错位
- [ ] 离线 QA 报告记录每个场景的 DOM 断言、截图绝对路径与外部请求；外部请求必须为 0
- [ ] `python app.py --demo` 下能看到已报名/开放中/未开放、同批非冲突并发、同批冲突、跨批次冲突、部分成功和停止
- [ ] 未来场次显示「预报名」并等待原定开放；已开放场次显示「立即报名/抢名额」并立即执行；已截止场次只能查看，不能勾选或开始
- [ ] 存在开放活动时，大屏目标场与快捷「选这一场」优先开放场次，而不是未来场次
- [ ] 混合计划（预报名 + 立即报名）每场任务卡显示各自模式；计划摘要分别说明两种模式的场次
- [ ] 页面重载后路线图仍显示真实 checkpoint 与统一截止，不退回「sign_start + 120 秒」的估算时间
- [ ] 预报名场次在开放前 100 秒启动 worker 并真实打开详情页；「活动页已打开」「盯按钮」未发生时显示待打开/待开始，不显示估算时间
- [ ] 混合计划中，立即报名场次重试期间，预报名场次仍能在自己的准备时刻（原定开放前 100 秒）启动 worker
- [ ] 已开放场次页面加载慢时，重试截止仍从 worker 启动时刻起算且不越过 sign_end
- [ ] 正常关闭后重开：时钟浮层显示精确「上次关闭时长」与「登录预计还剩」；崩溃/断电后重开只显示「约」；首次运行显示「未知」
- [ ] 登录估算到点但学校校验有效时，胶囊仍显示「登录有效」，估算只作提醒；生命周期字段只出现在 `ui.json`
- [ ] 首次打开自动进入五步引导；跳过/完成后不再自动弹；「帮助 → 重看引导」可重播；Esc 等同跳过
- [ ] 单帮助在任何状态（未登录/组件报错/运行中）都能打开；三步说明、快捷键与重播在帮助里，版本、手动检查更新、发布页与数据目录在设置抽屉；运行中重播禁用并写明原因；Enter/Esc 不穿透背景
- [ ] 检查更新只由点击触发，单飞、有限超时、F5 恢复不重查；有新版/已最新/当前预览/无正式发布/错误分别反馈并附检查时间（`MM-DD HH:mm`）；不自动安装、不污染业务结果
- [ ] 缺组件时：横幅明确「程序组件缺失，请重新下载完整版本」、登录/开始禁用、列表异常收尾不卡骨架；「重新检查」可恢复
- [ ] `--runtime-check --report` 在仅含单 EXE 的空目录实跑：JSON ok=true、worker --help 退出 0、主进程退出 0（实包验收必需证据，mock 不能替代）
- [ ] 关闭窗口时：正在创建/已登记的 worker 全部被收走，排队请求得到「正在关闭」取消结论而非组件错误；重复/并发关闭不挂起；外部实例进程不受影响
- [ ] 组件错误时：完整说明与「重新检查」只在顶部横幅出现一次；大屏/列表空态/结果框不再复读；普通列表失败的完整原因与「重试」只在列表空态出现一次；真实报名结果不被清掉
- [ ] 列表/检查的数据异常：得到「没跑完/没能加载」人话终态，不显示「程序组件…请重新下载」、不带 runtime_error、不解禁重登指引
- [ ] 连续两次「开始报名计划」至多创建一个计划（后端最终接纳点原子）；启动异常释放预留后可重试；「正在提交…」有即时反馈且各路径释放
- [ ] 并发/后到 shutdown 等首次收尾完成才返回（锁外等待），每个登记 PID 恰收一次
- [ ] check 外层兜底异常后：前端 unknown、后端判定同步 unknown、开始按钮被拒；随后正常校验恢复 valid 可开始
- [ ] 组件故障经 check/list 任一入口、登录/开始同步失败都能挂上唯一横幅；同轮另一分支成功不撤横幅；下一轮两分支完成才恢复；同步拒绝不卡 pending；真实业务结果与横幅并存
- [ ] 窄窗口（≤980）或目标隐藏时引导退回底部说明条；计划运行中引导自动暂停，结束后从原步骤继续
- [ ] 版本只在设置抽屉「版本与更新」行显示（与 VERSION 一致，不写死候选号）；「打开发布页」点击才用系统浏览器打开，启动时不联网；打不开时设置抽屉内有局部反馈与可复制的固定地址
- [ ] `python tools/release/release.py`（默认 check）零副作用输出资产名与门禁预演；prepare 产出的 ZIP 只含白名单成员并附 SHA-256 清单；publish 未获授权时不创建 tag、不上传
- [ ] 取消同批某一场后，批次数与 LED 目标立即只跟剩下的非终态场次；立即场成功后目标回到仍等待的未来场，LED 不再停在 00:00:00
- [ ] 全终态但 `plan_done` 未到显示「正在汇总结果」；单场成功/失败不会把整屏染成计划结论
- [ ] 登录有效且学校返回 0 场：列表写 0、大屏不重复原因、不给登录引导；无法确认登录态时不说「过期」
- [ ] 先设 10 分钟/3 次，再触发筛选空态并清除筛选：控件、偏好与下一次 `start_plan` 载荷仍是 600/3（引导/日志/浏览器偏好不丢）
- [ ] `cmd_list` 在生产入口可独立成功（无 `NameError`）；按 ID/名称/序号三条路径共用同一个预算对象；零行输出 `[]`
- [ ] 父进程先退出且孙进程握着 stdout 时，监督在「截止 + 5 秒」内收走整棵树；正常完成立即撤销监督，不留睡到截止的线程
- [ ] 任务卡/总结/大屏/LED 对「待核对」「未提交」同一分类同一数字；含未知时不出现「都没抢到」，鉴权未知不出现「重新登录」
- [ ] 对账查询 5 秒退出查询态；旧代次迟到回复不落地；终态先于 skipped ack 时能重放，不再干等 100/130 秒
- [ ] 大屏与表格的超长地点默认两行、Enter/Space 展开全文、不遮挡下一条；单场计划不在三处复读「本批 1 场」
- [ ] worker 主体第一条指令的时刻不早于 Job 归属成功时刻；创建/设置/归属/恢复任一失败时主体零动作、零进程残留
- [ ] 取消前已发过请求：次数保留、结论「待核对」；已确认成功/已报名不被停止改写；零提交取消仍是普通取消
- [x] RISK-001 / C01 已关闭（2026-11-03，依据见 `RETRY_POLICY_GUIDE.md`「页面自发请求不计数（RISK-001，已关闭）」）：直发不监听页面请求、点击一次只发一条；开放那一秒的观测缺口由每场 `getJoinInfo` 终态核对兜住。本条保留为历史登记，不再是发布阻断
- [ ] 同 owner 终态已消费后再次刷新：新轮次立即收口，不干等 100/130 秒；同轮重复只生效一次；旧 ack 不清新轮 pending
- [ ] `plan_done` 的同步回调里 `_plan` 已为 None、终态快照与 request_id 对账记录可读（无死锁）
- [ ] F5 后结果框、卡片次数、LED、整屏边框、停止后动作与选择变化全部与结束当时一致；不重发 start_plan
- [ ] 待核对与未提交分列计数；含未知的整屏是中性边框；确认失败才是失败红
- [ ] 680×480 下活动列表可达（视口内或整页可滚动），真实指针能点中行、开始与停止按钮
- [ ] 旧计划的 plan/task/plan_done 迟到：不清运行中计划的忙态/任务/停止入口（停止实参仍是当前计划）；较新计划已结束后不覆盖终态快照；重复终态不改已定结论
- [ ] 新计划事件早于 start_plan ack 可接纳；后到 ack 不清已收任务、不抹已收次数；被拒的开始不被旧事件复活；F5 恢复后旧事件不覆盖
- [ ] 终态早于 ack：原 start_plan 回执落地后 busy 仍为 false、终态结论/次数/任务不变、不重发开始；提交中早到事件 + ack 的忙态路径保持
- [ ] 顶栏唯一时间入口五态齐全，未校准显示「待校准」、开始禁用原因单一可见；详情给最近校准/估计误差/使用记录/时间来源与重新校准；现在线（含每秒重绘）不回退本机墙钟
- [ ] boot 前 / 运行中注入 ±8 小时 / ±30 天：顶栏、现在线、倒计时、接纳窗口、监督截止全部按业务时钟走；校时不可用时开始禁用且登录校验不受影响
- [ ] 登录剩余只在 v2 锚点匹配时报数；跨关闭时长按 lifecycle_v2 业务 epoch，旧文本不迁移、不猜偏移

## 10. 怎么跑、怎么看

```bat
cd local
python app.py            :: 真实模式（需要登录过）
python app.py --demo     :: 假数据，调样式用
```

- 截图：`Win+Shift+S`，或用脚本 `ImageGrab.grab(bbox=窗口矩形)` 抓窗口本身。
- 想看 DevTools：把 `app.py` 里 `webview.start(debug=False)` 临时改成 `debug=True`
  （这是唯一允许你碰 `app.py` 的情形——改完记得改回去）。
- 改完至少跑一遍（仓库根，获运行授权后）：
  - `python -X utf8 -m unittest discover -s local/tests -p "test_*.py" -v`
  - `python -X utf8 -m compileall local server`、`node --check local/ui/app.js`
  - `python -X utf8 tools/qa/qa_runtime_reliability.py --host 127.0.0.1 --port 8388 --evidence-root <临时目录> --run`
  - 再用当前 EXE `--demo` 做原生点击自查（mock 截图不能代替）。

### 10.1 本轮旧条款对照（旧句 → 新规则 → 代码位置 → 当前证据）

| 旧句 | 新规则 | 代码位置 | 当前证据 |
|---|---|---|---|
| 「阻塞超时不得为 0」 | 预算到点抛 `BudgetExhausted`，拒绝发起 | `local/infrastructure/clock/time_contract.py` `RetryBudget.timeout_s/ms` | `test_worker_boundaries` 预算用例；`test_time_contract` |
| 「旧轮迟到事件被丢弃」（无暂存） | 旧 owner 终态先暂存，skipped ack 后重放一次 | `local/ui/app.js` `cacheRoundPayload/takeRoundPayload` | `test_ui_reliability.RefreshRoundRaceTests` |
| 「unknown 明说请勿重复启动」（无查询期限） | 每次对账 5 秒期限 + 查询代次 | `local/ui/app.js` `reconcileStart` | `StartReconcileQueryTests`；QA `reconcile-hang` |
| 「没抢到」覆盖全部失败 | 待核对/未提交单列，含未知不得全失败断言 | `local/ui/app.js` `planOutcome/unknownLabel` | `UnknownOutcomeUITests`；QA `unknown-outcomes` |
| 「窗口最小尺寸」只测两种视口 | 五视口 + 压力视口 + 键盘 + 顶栏矩阵；窗口现为默认 1280×820、最小 720×680 | `tools/qa/qa_runtime_reliability.py` | 返修轮 `qa-report.json` 39 场景 / 51 图（历史轮 15 场景 / 22 图只作历史证据） |
| 「界面不显示 3/10 这种总数」 | 有限次数显示「已提交 N/M 次」，0 写「不限次数」 | `local/ui/app.js` `submittingDetail` | `AttemptsDisplayTests`；`test_retry_policy` |
| 「worker 一创建就取得所有权」（实为 Popen 后才 Assign，且失败静默降级） | 挂起创建 → 建 Job → 归属 → 恢复；失败即启动失败 | `local/app.py` `spawn_owned_worker` | `WorkerOwnershipTests`（红 10 → 绿） |
| 「停止即取消」（实为取消分支先返回、次数回落 0） | 已获得证据优先：成功/已报名 > 确定失败 > 待核对 > 取消 | `local/app.py` `_run_plan_task` | `StopPreservesFactsTests`（红 4 → 绿） |
| 「旧轮迟到事件丢弃」（无跨轮恢复） | 幂等键含消费代次；同 owner 可收口新轮，副作用按请求幂等 | `local/ui/app.js` `markRoundApplied/firstNotice` | `CrossRoundConsumptionTests`（红 3 → 绿） |
| 「F5 只恢复 tasks/status」 | 终态走同一呈现入口：结果框/LED/边框/次数/动作/选择签名 | `local/ui/app.js` `presentPlanDone/ingestBootstrapPlan` | `BootstrapTerminalViewTests`（红 2 → 绿） |
| 「含未知仍用 failed 红色边框」「待核对=unknown 总数」 | 展示状态 `attention` 中性色；待核对与未提交分列 | `local/ui/app.js` `boardPlanState/unknownLabel` | `BoardStateSemanticsTests`（红 3 → 绿） |
| 「压力视口只查按钮 is_visible」 | 真实指针 + 可见带/可达性几何 + `elementFromPoint` 命中 | `tools/qa/qa_runtime_reliability.py` `_narrow` | `narrow-680/746`（红：可见带 11px、点击被表头拦截 → 绿） |
| 「旧计划的 plan_done 仍转发给界面」「槽为空即归属最新计划」 | 接纳代次归属：旧事件只留历史对账不广播；`_last_plan` 只由最近接纳计划写 | `local/app.py` `start_plan` emit 闭包 / `local/ui/app.js` `planEventOwns` | `PlanDoneCommitOrderTests`（红 5 → 绿）+ `PlanEventOwnershipTests`（红 6 → 绿）；QA `stale-plan-events`/`stale-after-done`/`early-events-before-ack` |
| 「ack 整表替换已收任务」 | ack 快照按 plan_id 合并，提交次数只增不减 | `local/ui/app.js` `adoptPlan` | `test_new_plan_events_before_ack_are_adopted_and_ack_keeps_telemetry`；QA `early-events-before-ack` |
| 「已接纳 = 此刻仍在运行」（终态早于 ack 时置忙复活已结束计划） | 终态先到则 ack 只清开始请求，保持 busy=false 与终态呈现 | `local/ui/app.js` `startPlan` 成功回执 / `adoptPlan` | `TerminalBeforeAckTests`（红 5 → 绿）；QA `early-terminal-before-ack` |
| 「顶栏显示本机时间」「按本机时间执行/建议同步系统时间」 | 独立北京时间：NTP 锚点 + 经过时长；粗测只作诊断；现在线每秒重绘也只认业务时钟 | `local/infrastructure/clock/business_clock.py` / `local/ui/app.js` `businessNowMs`、`tick` | 返修轮 `test_business_clock` 全绿 + `test_business_clock_wiring`；QA `clock-skew-boot-8h`（先红：现在线显示本机时刻 → 修 `tick` 后绿）/ `clock-skew-boot-30d` / `wall-jump-during-plan` / `clock-skew-runtime-minus8h` / `clock-unavailable-start` / `clock-holdover-expiry` / `clock-first-sync-delay` / `clock-status-after-reload` / `clock-sync-failure-feedback` |
| 「登录剩余按 saved_at 墙钟估算」「关闭时长按本机文本」 | v2 可信锚点才报数；未知不判失效不诱导重登 | `local/app.py` `token_hours_left` / `compute_lifecycle_v2` | `test_session_persistence` v2 用例（红 → 绿）；QA `legacy-session-valid-no-estimate` |

### 10.2 本轮边界缺陷（CB01–CB06）验收映射（2026-10-26 最终边界轮）

| 编号 | 根因（复审） | 现行口径 | 代码位置 | 本轮证据（红 → 绿） |
|---|---|---|---|---|
| CB01 | 星形邻接把「A-B、B-C 成立但 A-C 矛盾」合并成三源支持 | 两两一致子集 + 去真子集 + 极大组；同支持矛盾组拒绝 | `local/infrastructure/clock/business_clock.py` `_accept_cluster` | `test_business_clock.ConsistentClusterTests`（0/0.20/0.40、三源 6 置换：红 `ready` → 绿拒绝；正对照三源全一致/唯一 AB/两源） |
| CB02 | `epoch = T3 + RTT/2` 把服务器处理耗时重复算进网络半程 | `T3 + (RTT − (T3−T2))/2`；容差内负网络夹 0，超容差拒绝；误差界不缩小 | `local/infrastructure/clock/business_clock.py` `_one_source` | `NetworkRoundFenceTests`（20ms 处理：红多算 10ms → 绿 1ms 容差；0/近 RTT/负网络/超容差） |
| CB03 | 本次取时失败仍写 quality=ready；外来 run_id 先清空再写成自己；旧文本被当精确值 | 缺本次可信 epoch 即 unknown；初始化/迟到校准缺 v2 一律 unknown；读核验+写回同一跨进程事务 | `local/app.py` `AppLifecycle` / `_prefs_transaction` | `LifecycleTransactionTests`（心跳/关闭失效、旧文本、迟到校准：红 2 → 绿；真实双进程 A/B 接管与 0.4 秒持锁交错：红确认 A 覆盖 B → 绿整份让位） |
| CB04 | UI 把 `uncertainty_s` 与整段 `age_s` 的漂移相加；F5 用接入时刻冒充「最近校准」 | 只补采样后单调漂移；年龄只做 300/900 门禁；最近校准 = 权威 age + 接入后经过时长 | `local/ui/app.js` `clockReading/clockAgeMs/clockLastSyncText` | `ClockModelReliabilityTests`（age400/unc0.47：红判不可用 → 绿可用；F5 600s：红「刚刚」→ 绿「10 分钟前」） |
| CB05 | `stateOf=unknown` 同时承载「缺 sign_start」与「无可信 now」，统一说「待公布」 | 有 sign_start 保留绝对时间标「待校准」；大屏「时间待校准」+ 单一入口；计数「待确认」；已报名事实保留 | `local/ui/app.js` `signStartKnown/leftTextOf/groupTimetable/paintSelected/paintRail` | `UnknownClockDisplayTests`（红 3 → 绿）；QA `clock-unknown-known-open-time`（17 断言，含恢复后选择/策略保持） |
| CB06 | 暂存终态 TTL 与桥接等待用 `Date.now`，随 OS 跳变提前/延长 | TTL 与 15 秒桥接等待改用 `performance.now` 同域经过时长；请求 ID/诊断仍可用 Date.now | `local/ui/app.js` `cacheRoundPayload/takeRoundPayload/waitForBridge` | `ClockModelReliabilityTests`（OS ±8h/30d：红 6 → 绿 3）；QA `clock-cached-terminal-wall-forward/back` |

补充验收：五态 DOM/截图（`clock-five-states`、`clock-state-demo`）、浮层色彩对照（`clock-failure-icon-color`）、顶栏名称单行 980/1120/1280（`topbar-matrix-*`）、746/680 操作可达（`narrow-746/680`）。以上均为**隔离回环**证据，不代表真实学校时钟差异或真实报名已验收。

## 5. 按规则自动加入（决策 019，2026-11-29）

- **设置 → 自动加入**：总开关、活动类型多选、护栏（跳过报后不可退、跳过重叠且不可关、每天上限、实践分下限）、三条前提状态（没同意条款时多列一条）与四句说明；没完成的前提写空心圆「○」，点了直达对应设置；前提缺项时开关禁用，提示条写「还差 N 步」，N 与清单里空心圆的数目相同；没配飞书提醒时给一条建议蓝条。第一次打开先弹确认框，关掉时若还有规则已选先确认作废。
- **通知横幅**：最近一条自动加入通知，`picked` 给「撤掉 / 查看」，`notify` 给「加入计划 / 知道了」，`dropped` / `missed` 只给「知道了」；`login_needed` 给「去登录 / 知道了」，标题「登录已失效，开放前请手动登录。」；「知道了」只记本次运行内。草稿里有和这条 `picked` 撞时间的活动时，横幅正文末尾多一句「和你勾的「Y」撞时间，不选的话按规则报它。」，系统通知、飞书与手机页不加这句。
- **列表卡片**：规则已选的活动蓝描边，第二层写「规则已选 · HH:MM 进计划」与「撤掉」；与它撞时间的卡片点选时先问「报哪个？」，提问里写「不选的话，HH:MM 按规则报它」（拿不到进计划时刻时写「到点」），未选之前「开始报名计划」禁用并写明原因。规则场次到点进计划后，撞时间那张卡自动取消勾选，第四层写蓝字「已按规则报「X」」并留一行运行记录；重新勾上这张卡就清掉这句，之后按时间重叠照常处理。
- **计划栏**：「规则已选 N 场 · 到点自动报」一块，每行给出开放与进计划时刻、类型和「撤掉」；进计划后的场次带「规则加入 · 类型」小标签，等待中的取消按钮写「撤掉这场」。
- **计划在跑时**：不冲突且可报的活动在第二层给「加进计划」，请求在途写「正在加入…」；与计划场次重叠的第四层写黄字，不给按钮。另有一块草稿区「你勾的 N 场 · 还没进计划」，按开放时刻分组列出还没进计划的勾选（每行可移除），下面是琥珀色大按钮「把勾选的 N 场加进计划」和小字「按正在跑的计划的尝试时长报，草稿里另设的不带过去」；点后按钮写「正在加入…」并禁用，逐场加入，没加进去的留在草稿并在该行下面用琥珀小字写明原因。
- **手机页**：任务卡带「规则加入 · 类型」；顶部显示最近一条 12 小时内的自动加入通知与「知道了」；计划区列出「规则已选」并在撤掉前确认；不提供加进计划与自动加入设置。

## 6. 我的二课（决策 020，2026-11-29）

- **顶栏入口**：`#btn-score` 在「刷新」与「设置」之间，柱状图标加「我的二课」；中档与窄档留图标加「二课」两个字（读屏仍读「我的二课」），`aria-controls="score"`，开着时 `aria-expanded="true"`。
- **抽屉骨架**：与设置抽屉同一套 `.draw` 结构，宽 `min(34rem, 100vw)`；头部是深色点阵「成绩条」（标题「我的二课」+ 学期下拉 + 关闭），正文 `#score-body` 自己滚动，脚部 `#score-foot` 常驻。抽屉与设置互斥，同时只开一个。
- **打开即查**：打开抽屉就查本学期；学期下拉的选项来自返回的 `terms`，换学期立即重查；查询在途写「正在向学校查询」并出八类骨架，结果整块替换。
- **成绩条**：总分用计划栏同一套琥珀点阵（复用 `led.js`，运行时补 `.` 字形），一律一位小数（`83.0`），后面跟单位「实践学分」与学校评定单个词（合格 / 不合格）。学校及格线或我的目标至少填了一条就画刻度尺：琥珀填充到总分，蓝刻度是学校及格线、白刻度是我的目标，各自没填就不画；下面一行分开写「学校及格线 60 · 已过线／还差 N」与「我的目标 90 · 已达到／还差 N」，「还差」用琥珀色。满格取总分、及格线、目标三者最大值再放大一成，两条线都没填就不画尺。
- **八类卡**：八类各一行，分数照原型（学校给整数就写整数，带小数才写一位）、共用刻度上的比例、右侧结果列永远先写学校结论：合格只画绿勾（读屏名「合格」），不合格写红字、整名标红、横条转红。填了该类最低分且还差时第二行写「还差 N」：学校合格但低于我的线用琥珀，学校不合格用红色；没填线就只写学校结论。横条合格用中性灰，蓝刻度是学校最低分。表头右侧给「学校最低分」小图例与「编辑要求与目标」。
- **明细与活动**：两个页签「加减分明细 / 我的活动」。明细分加分与减分两组，每行给类型、名称与分值，小计与每条都写一位小数；活动列出每场得分，待认定的标灰写「还没认定」。
- **编辑要求与目标**：点表头「编辑要求与目标」进入编辑态——头部是「学校及格线」「我的目标」两个输入框（刻度尺按草稿实时预览），八类结果列变成「学校最低分」输入框，表头写「照这学期的学校通知填，留空就是不设」；两个头部输入框后跟单位「分」，空着时占位写「不设」；脚部左侧是砖红文字按钮「全部清空」，右侧「取消 / 保存」（2026-12-13）。非 0–200 或多于一位小数就地红字并禁用保存，按 Esc 退出编辑。保存写 `ui.json` 的 `score_goals` 当学期一项，别的学期原样保留，同时重算整屏（§5.5）；这学期还没填过学校要求时，带入最近一个填过学校要求的学期并在头部注明来源，改了只影响这学期，「我的目标」不带入。
- **四种状态**：登录失效与快开抢用琥珀底卡片（标题加粗加一句人话），连不上学校、学期列表为空、没有成绩单与其余失败用中性白底卡片；位置在头部下方、正文开头，抽屉其余部分不画八类与明细，只留「重新查询」，不回显学校原文与任何分数。
- **边界**：分数只在这次运行的内存和这一屏上显示，不写文件、不进手机快照、不进飞书；查询时学号只作请求参数；条款要点与变更清单见 `design/specs/terms-consent.md` 的 r7 五条。
- **文案**：全部句子见 `design/specs/copywriting.md` 的「我的二课」一节。
