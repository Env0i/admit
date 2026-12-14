# 新工作台原型快照（2026-11-28，版本 34）

这是 [新工作台设计](../../../docs/superpowers/specs/2026-11-02-workbench-ui-redesign-design.md) 的原型源码快照（2026-11-02 已批准，待实现），给写代码的人对照状态规则和文案用。上一层目录是 2026-10-22 的旧原型，和这里无关。

- 只用假数据，不连学校、不连网；活动、账号打码、版本号、条款版本号都是编的。
- 原有 83 张画板和 claude.ai 上的私有原型一致，可以在本机打开、点击操作。2026-11-06 在本机分三轮补了 37 张、2026-11-07 补了 9 张、2026-11-15 补了 13 张、2026-11-24 界面翻新补了 26 张，连同补充说明与子状态画板画布现有 174 张；私有原型暂不同步（用户 2026-11-06 定）。
- 2026-11-06 补画板（困难计划 prototype-backfill）：给已有场景补画板（列表加载失败、北京时间没校准、登录已失效、还没选活动）；停止计划前确认、停止后的逐场结果；组件安装位置（下载前写会装到哪，装好后写装在哪并能打开所在文件夹）；组件大小按发布页实际大小、读不到时写以发布页为准；验证码识别“本机已装、还没启用”这一态，以及登录恢复里对应的说明。截图在 [design/evidence/2026-11-06/prototype-backfill/](../../evidence/2026-11-06/prototype-backfill/)。
- 2026-11-06 第二轮补画板：已有交互里够得着、但没单独成画板的状态（更多筛选、搜索没结果、时间重叠、修改尝试时长、运行记录展开、关闭手机访问前确认、再配对一台、清除已保存账号前确认、组件下载失败、验证码认错）；新状态（条款状态没能确认、又打开了一次、旧数据搬迁成功与失败）；窄窗口的结果和设置；手机页的搜索、停止与取消确认、配对码输错、电脑上列表没加载、电脑上北京时间没校准。同时活动列表每场加了两项奖励：实践分和虚拟工资（宽、中窗口在活动名右侧两枚标签，窄窗口和手机页合成一枚放进说明行；详情没回来写“奖励同步中”，没公布写“未公布”）。不做活动详情页。
- 2026-11-06 登录框：点“登录”先弹登录框，“在这里输入”和“用学校登录页”两种方式并列，由用户选自己放心的那种。在这里输入时，表单下面直接写明密码只发给学校、不勾保存就不留；用学校登录页时写明工具看不到密码、代价是不能自动登录。代码里已有工具内登录，但样式不照搬，按这组画板重做。
- 2026-11-07 冲突与取消（计划 20261107-conflict-cancel，用户看效果稿后确认）：与已报名活动时间重叠的行改成灰选框加虚线“不可加入”，悬停整行或 Tab 聚焦弹出原因气泡（双方时段、时间条、解除路径）；跨天时段写绝对日期和天数；未报名行写“报后可退 / 报后不可退”；已报名且能取消的行写“可取消至”并给“取消报名”按钮，点后先出红色确认块，再有“正在取消…”和四种结果；手机页点按展开原因，不放取消按钮。新画板 11 张（ConflictTip 到 PhoneConflict，含取消时间已过、还不知道能不能取消两种原因），冲突和取消的演示数据只在这些场景里用一份精简名单，其余画板不受影响。截图在 [design/evidence/2026-11-07/conflict-cancel/](../../evidence/2026-11-07/conflict-cancel/)。
- 2026-11-09 登录详情卡「别处登录」改为「可能让这里失效…；以实际登录状态为准」：别处登录不一定让本机下线（用户实测）。
- 2026-11-09 登录详情卡「有效多久」改为「预计有效」：按登录后 10 小时估，只作提示，以学校为准（决策 006 修订）；画板本身不变。
- 2026-11-08 冲突气泡改为鼠标停在“不可加入”上约 140ms 才弹（键盘聚焦照旧立即弹），扫过整行不再弹，和代码与决策 016 一致；画板本身不变。
- 2026-11-15 设置抽屉「高级功能」组改成一项一行（图标、圆点加一句状态、一个主按钮、展开看详情），补组件检查中、检查超时、读不到、需要更新、坏了与重新安装失败，手机已断开、正在开启、正在停止，顶栏手机标识的转圈与慢闪；取消下载不再留话。新画板 13 张（AdvCheck 到 PhDownload），截图在 [design/evidence/2026-11-15/adv-visual/](../../evidence/2026-11-15/adv-visual/)。
- 2026-11-24 界面翻新原型第一批（见[决策 017](../../decisions/017-workbench-refresh.md)）：① 桌面与手机活动列表改成竖线时间轴 + 固定四层卡片（`>=1040px` 第三层四格并排，中/窄档及手机页两行两格；「已报名」「已截止」排在时间轴下方）；② 第一层加活动类型标签，「更多筛选」加动态提取的活动类型多选（缺字段归「其他」）；③ 活动名旁加 `?` 按钮打开七字段详情浮层（点击不影响勾选，涵盖正常/长文/空/失败/窄屏）；④ 设置抽屉「登录」组改为「失效后自动登录 · 还差 N 步」步骤清单，「程序」组合成统一一张卡，设置内联反馈带关闭钮；⑤ 补齐 6 种列表加载/刷新形态、顶栏四类状态切换规则（180ms 淡入 / 1.5s 回退）和横幅「知道了 / 收起」规则；⑥ 按精简清单压短桌面与手机原型文案。本轮新增 26 张画板（`TimelineWide` 到 `BannerInlineClose`），截图在 [design/evidence/2026-11-24/ui-refresh/](../../evidence/2026-11-24/ui-refresh/)。
- 2026-11-24 设置抽屉「程序」组新增「飞书提醒」一节（机器人地址、保存、发测试消息，说明写“建一个只有你自己的群”）：地址只存本机 config.json 的 feishu_webhook，报名结果和登录失效都发到这个群；画板仍是 Settings 一张，交互是本地演示，不发真请求。
- 2026-11-28 C2 详情卡与窗口档位定稿（用户确认）：① 北京时间详情卡改成与登录、手机两张卡同一套深色头，时间用点阵显示，下面写日期；状态词、各行事实和按钮文字照代码（`state/clock.js`、`views/clock-pop.js`），不画代码没有的「电脑时钟」一行；失败三行只在有失败记录时出现，「上次退出」收进「时间来源」折叠，「不会修改电脑时间」并进说明句，去掉 ×。② 登录详情卡的按钮照代码叫“检查登录”，标签照代码写“登录状态”，说明句用“报名前还会再确认一次登录。”；三张卡的键值行改左对齐。③ 电脑窗口最小宽度从 1024 降到 720，让 1920×1080 屏贴半屏（100% 缩放 960 宽、125% 缩放 768 宽）时落进中档；窄档（<720）在电脑上到不了，`Narrow*` 画板只留作参考，不再打磨。④ 中档宽度不到 800 时顶栏品牌名只留标志，避免状态胶囊拉满时品牌名折行。新增中档画板 4 张（`MediumFull`、`MediumPop`、`MediumClock`、`MediumLogin`）。
- 2026-11-28 C2 精细化（用户确认「照办，整体精细化」）：⑤ 计划栏的开始前提醒从底栏挪进主体、排在已选清单之后，合成一张分组卡（卡头“开始前提醒 / 只提醒，不拦你”，每条左侧色条、细线分隔），底栏只留一行可点的“有 N 条提醒，开始前先看一眼”，已选场次不再被挤掉（见 `PreWarn`）；⑥ 已选不到 3 场时清单末尾一个虚线空位“在左边继续勾选”；⑦ 已报名、已截止两组的行不再画灰色禁用勾选框，换成绿色对勾与灰色横杠记号（见 `TimelineWide` 滚到底）；⑧ 新增 `Polish` 画板：圆角五档、阴影三档、字号六档、按钮五种状态（含按下）、输入与下拉、分段与小标签、列表卡片状态、动效时长，代码样式按它收档。
- 2026-11-28 筛选定稿为“胶囊条”（用户在 A、B 两版里选 B）：去掉“更多筛选”按钮和展开面板；搜索框下面常驻一行四个胶囊——开放时间（不限、今天、7 天内）、签到、签退、活动类型，点胶囊弹小菜单，单选的点一下即生效并收起，活动类型可多选、菜单底部有“清空”；生效的胶囊变蓝、直接写当前值并带 ×，行尾“全部清除”；排序不算筛选，挪到列表右上角“按开放时间 / 按活动名”一键切换。见 `Filters`（开放时间菜单）、`TimelineFilters`（类型多选菜单）、`FilterBar`（条件生效后）。
- 2026-11-29 「我的二课」（用户选定范围，见决策 020；用户嫌第一版像卡片拼盘，当天重画）：`Score` 静态画板——头部是一张深色点阵底的「成绩条」，实践学分用计划栏倒计时同一套琥珀点阵数字，下面写学校评定与不合格的分类，填了总分线时画一条细刻度尺；八类得分按成绩单的表格行排（分类名、共用一把尺子的横条、分数、学校结果），填了线的类在横条上多一个蓝色刻度，没达标的整行转红并写「还差 N」；「设置及格线」让每一行就地变成输入框、总分线在头部改；加减分明细与我的活动用与列表顶部同款的分段切换；查询中（点阵变暗）、登录失效、这学期没有成绩单、快开抢先不查四种状态共用同一个抽屉。同日精修：合格只画绿色对勾、不合格才写字转红；图例挪到「八类得分」标题右边，说明缩成表格下一句；明细组标题带小计、类型前加小色块，分值一律一位小数；编辑态补填错的样子（红框、红字、保存置灰）；补全部合格且没填总分线的成绩条与窄档只留图标的入口。用户当天定稿。2026-11-30 按用户意见把「及格线」拆成两样：学校要求（八类最低分 + 学校及格线，按学期存、新学期带入上学期）与我的目标（这学期目标总分）；头部刻度尺上蓝刻度是学校及格线、白刻度是我的目标，下面分开写两句；编辑入口改名「编辑要求与目标」，编辑态头部填这两个数、八类填学校最低分，并示意「已带入上学期」的提示。
- 2026-11-29 自动加入改成「先选中、开放前 10 分钟才进计划」（用户选定，写进决策 019 第 6、7 条）：`AutoJoin` 画板改成两行七块——③ 选中时的通知、④ 关开关时还有规则已选要确认、⑤ 列表里规则已选的卡片（蓝描边、「规则已选 · HH:MM 进计划」与「撤掉」）和与它撞时间的卡片（点了先问「报哪个？」——「报这场」撤掉规则那场、「报规则那场」不勾；先勾后撞的也问）、⑥ 计划栏草稿下面的「规则已选 N 场 · 到点自动报」、⑦ 开放前 10 分钟进计划后的「规则加入」场次与运行记录。
- 2026-12-05 自动加入的联动修订（用户选定，写进决策 019 第 6 条）：`AutoJoin` 画板加高到 1950，下面三张画板顺移，标题去掉「提案」。⑤ 撞时间的提问下加一行「不选的话，13:50 按规则报它」，并在下面画出到点还没选时的样子：规则那场进计划、你这张自动取消勾选、写「已按规则报「X」」；③ 写明撞时间时窗口里的横幅多一句（系统通知、飞书、手机页不加）；⑦ 登录失效也先放进计划并随即自动登录；新增第三行——⑧ 计划在跑、草稿还有勾选时「开始报名计划」换成「把勾选的 3 场加进计划」（按正在跑的计划的尝试时长报；草稿照 `Main` 计划栏的票据清单，按开放时刻分组）、⑨ 点了以后加进 2 场（计划栏照现有样式，不另加来源标签）、撞时间的 1 场留在草稿写明和谁撞、⑩ 没法自动登录时「登录已失效，开放前请手动登录」的通知，能自动登录时只写一行运行记录。`Main` 的 `runadd` 场景还没跟上 ⑧ ⑨，实现时以 `AutoJoin` 为准。
- 2026-11-29 计划在跑时能加场次（用户选定，写进决策 019 第 6 条）：`RunAppend` 画板（场景 `runadd`）——计划在跑时，能报、还没进计划、不与已报名或计划里没结束的场次重叠的活动，卡片右下给「加进计划」；与计划里场次重叠的写第四层黄字「与计划里的「X」时间重叠」、不给按钮；点了以后计划栏多一场，运行记录写「加进计划「X」：预报名，等开放」（已开放的写「已开放，马上提交」）。
- 2026-11-30 登录 Windows 后自动在后台启动（用户选定，见决策 021；用户嫌第一版零散，当天按故事板重画）：`Autostart` 静态画板——顶部一条深色点阵时间轴「昨晚到今早」：打开开关、电脑重启（还有 2 场没开放）、07:58 登录 Windows（点阵数字，工具在托盘待命）、有事才通知、叫回窗口；下面四块界面各自对齐到所在时刻：设置「程序」组的开关与首次确认框、只在托盘的任务栏角落与「显示窗口 / 退出」、两条系统通知（上次计划没跑完、登录失效；配了飞书同发）、叫回窗口后顶部「上次的报名计划没跑完」横幅与「重新勾上这 2 场」；底部一行收三种情况：单文件版挪了位置、条款更新后还没同意、已经开着一份。
- 2026-11-30 改名 Admit 并补齐 Windows 应用身份（用户选定，见决策 022）：`AppIdentity` 静态画板——顶部是新名字的横版标志与改名后的窗口标题栏、顶栏；中间四处 Windows 界面：任务管理器「启动应用」（Admit 二课，发布者 Env0i）、文件属性「详细信息」、开始菜单搜「二课」、系统通知来源与托盘提示；底部列出不改的内部标识。
- 2026-11-29 演示数据的活动类型换成学校现有的四类：思想成长、实践学习、就业创业、宿舍文化（用户提供）；缺类型的活动照旧显示“其他”。
- 2026-11-29 用户真窗口验收发现：开放时刻带秒（演示数据如 11:24:59）时，代码在时间后面用小字接秒数，换成 Inter 后被时间轴圆点挡住。时间轴左栏由 4.25rem 调宽到 5rem（80px），按「时:分 + 小号秒」留足。同日补：原型也照代码画秒数（开放时刻带秒时在时分后接小号「:秒」，演示数据里「心理健康工作坊」改成 17:59:59 开放）；时间轴竖线与「现在」分隔线原先按旧列宽定在 4.9375rem（79px），加宽后穿在时间字和圆点之间，一并挪到圆点中心 5.6875rem（91px），秒数离竖线约 12px。
- 2026-11-29 字体定为 E 套（用户选定）：正文微软雅黑 UI，英文与数字 Inter，品牌名与计划栏大标题得意黑；Main.dc.html 已换上，时间轴时间字收小一号、字距收紧，避免贴到圆点；手机页不换。
- 2026-11-29 字体方案对比（已选 E）：`Fonts` 画板把同一段界面用六套字体各排一遍。候选的 Inter 与得意黑从官方 GitHub 发布页下载（SIL OFL 许可，许可证文本在 `fonts/` 目录），字体文件体积大、按本目录 `.gitignore` 只留在本机；思源黑体用本机已装的那份。
- 2026-11-29 C2 审计后的原型修订：中档宽度不到 860 时顶栏不写“北京时间”字样（照代码现状，省出位置给状态胶囊）；生效胶囊里的条件名改用正蓝（原浅蓝对比度只有 3.61:1），已截止记号改用深一档的灰（原色对比度只有 1.87:1）。
- 2026-12-14 课表（用户选定整页，见[决策 023](../../decisions/023-course-schedule.md)；经 agy 两轮界面审稿）：`Schedule` 静态画板——课表画成「运行图」，一天一条轨道、08:00–21:00 从左往右，课是灰块（第二行写钟点和教室，跨午休、晚饭的课分两段），活动是缺口票签（已勾选实心蓝、计划里斜纹、已报名带对勾），撞课那段在课块上画红色斜纹、票签上方一道红线；头部深色点阵底、周次用琥珀点阵，点数字选周；窗口窄于 1100 横向滚动、星期列不动；时刻表卡片第四行写「和周四第 9–10 节「数据库实验」重叠 19 分钟」与「看课表」，那一周没存过时写灰色一行；点票签的小卡能「在列表里找到它」；不知道学号、正在查、连不上（显示上次存的）、这一周没存过也连不上、快开抢先不查、这一周没课、没带地址七种状态共用同一页，关闭和周次一直都在。
- 2026-11-28 提案原型（未进实现计划）：`AutoJoin` 画[design/proposals/auto-join-rules.md](../../proposals/auto-join-rules.md)的三块——设置里的“自动加入”组、第一次打开时的确认框、自动加入后的通知与计划栏“规则加入”小标和“撤掉这场”。提案转成决策前，这张画板不代表现有功能。
- 2026-11-03 按[架构方案](../../../docs/superpowers/specs/2026-11-03-architecture-revision-design.md)回填：登录只显示上次校验时刻、计划等开放时原地重新登录、每场写明直接提交还是页面点击、名额已满单列、条款草案升到 r4。标志换成入场券（见 [design/brand/](../../brand/README.md)）。

## 在本机打开

双击 `打开原型.bat`。它会：

1. 用本机 Python 起一个只监听本机的静态服务器（端口 8790）。
2. 用默认浏览器打开查看器。

关掉服务器那个窗口就停止。也可以在仓库根手动运行：

```bash
python -m http.server 8790 --bind 127.0.0.1 --directory design/prototype/workbench-2026-11
```

然后打开 <http://127.0.0.1:8790/>。

查看器的用法：

- 左边按画布的行分组列出全部画板，点一下右边按原尺寸缩放显示。
- ↑↓ 键切换画板。
- “在新标签页打开这张”可以全尺寸操作。

不能双击 `index.html` 用 `file://` 打开：画板要用请求读取 `Main.dc.html` 等文件，浏览器会拦。

### 运行时文件

画板页面靠同目录的 `support.js` 渲染。它是 claude.ai 设计画布的运行时：里面除了 React（MIT 许可），还有画布自己的代码，许可不明。所以它被本目录的 `.gitignore` 排除，只留在这台电脑上，不进仓库、不随公开源码发布。

换一台电脑，或者这个文件丢了，有两种办法：

- 让 Claude 从私有原型的画布类型里重新取一份，放回本目录，改名为 `support.js`。
- 直接看 claude.ai 上的私有原型（链接在设计文档开头）。

## 文件

| 文件 | 内容 |
|---|---|
| `index.html` | 本机查看器（自己写的，只做画板列表和缩放显示） |
| `打开原型.bat` | 双击启动本机服务器并打开查看器 |
| `canvas.json` | 画布布局：每张画板的位置、尺寸、标题 |
| `Main.dc.html` | 电脑端工作台。`init(scene)` 列出每个场景的初始状态，`renderVals()` 是全部界面规则和文案 |
| `Phone.dc.html` | 手机页，结构同上 |
| `DesignSpec.dc.html` | 字体、字号、色板、按钮层级、对比度表 |
| `ImplNotes.dc.html` | 实现备注：只为演示存在的控件、假数据、待定事项 |
| 其余 `*.dc.html` | 126 张画板，每张只是“引用 Main 或 Phone + 一个场景名 + 尺寸” |
| `support.js` | 画布运行时，不进仓库（见上一节） |

## 怎么读源码

- 场景名就是 `Component.init(scene)` 里的 `scene`。例如 `runexpired` 是“计划等开放时登录失效”。
- 状态字段集中在 `init()` 开头的对象里（如 `login`、`clock`、`phase`、`tasks`、`ph`、`cred`、`ocr`、`terms`）。
- 一个场景显示成什么，看 `renderVals()` 里对应字段的取值。
- 带“演示”“原型”“模拟”字样的控件和函数只为切换画板存在，实现时删掉（清单见 `ImplNotes.dc.html`）。

## 场景目录

尺寸后面括号里的是窗口档位：medium 为中等宽度，narrow 为窄窗口，“矮”为矮窗口。没写的都是宽窗口。

| 画板 | 标题 | 源码 | 场景 | 尺寸 |
|---|---|---|---|---|
| Main | 主工作台（可操作） | Main.dc.html | draft（默认） | 1280×800 |
| Running | 计划运行中 | Main.dc.html | running | 1280×800 |
| Result | 部分成功与待核对 | Main.dc.html | result | 1280×800 |
| Attention | 登录待确认 | Main.dc.html | unknown | 1280×800 |
| FirstUse | 首次使用（可操作：条款、登录、引导） | Main.dc.html | first | 1280×800 |
| Settings | 设置 | Main.dc.html | settings | 1280×800 |
| Short | 短窗口 | Main.dc.html | draft | 1280×620（矮） |
| Narrow | 窄窗口 | Main.dc.html | draft | 430×820（narrow） |
| Waiting | 等开放，可以修改 | Main.dc.html | waiting | 1280×800 |
| Editing | 修改中，计划已暂停 | Main.dc.html | editing | 1280×800 |
| TourTable | 引导第 1 步：时刻表 | Main.dc.html | tour | 1280×800 |
| TourPick | 引导第 2 步：动手勾选 | Main.dc.html | tour2 | 1280×800 |
| TourRun | 引导第 4 步：开始以后 | Main.dc.html | tour4 | 1280×800 |
| PhoneSetup | 电脑端手机访问（可操作：安装、选通道、配对） | Main.dc.html | phonesetup | 1280×800 |
| PhoneTs | 通道还差一步：Tailscale 未登录 | Main.dc.html | phonets | 1280×800 |
| PhoneWait | 已开启，等手机连接 | Main.dc.html | phonewait | 1280×800 |
| PhoneLinked | 手机已连接 | Main.dc.html | phonelinked | 1280×800 |
| PhoneApp | 手机页（可操作，配对码 482913） | Phone.dc.html | pair | 390×844 |
| PhonePick | 手机页：选活动 | Phone.dc.html | picked | 390×844 |
| PhoneReview | 手机页：核对计划 | Phone.dc.html | review | 390×844 |
| PhoneRun | 手机页：计划运行中 | Phone.dc.html | running | 390×844 |
| PhoneResult | 手机页：结果 | Phone.dc.html | result | 390×844 |
| PhoneLock | 手机页：配对码错太多被锁 | Phone.dc.html | pairlock | 390×844 |
| PhoneOffline | 手机页：连不上电脑 | Phone.dc.html | offline | 390×844 |
| PhoneCheck | 手机页：开始没回应 | Phone.dc.html | pending | 390×844 |
| PhoneExpired | 手机页：登录失效 | Phone.dc.html | expired | 390×844 |
| PhoneNever | 手机页：电脑上还没有登录 | Phone.dc.html | never | 390×844 |
| PhoneLoginUnknown | 手机页：登录待确认 | Phone.dc.html | loginunknown | 390×844 |
| PhoneCaptcha | 手机上重新登录：电脑有账号、没装识别 | Phone.dc.html | captcha | 390×844 |
| PhoneAuto | 手机上重新登录：电脑正在自动登录 | Phone.dc.html | auto | 390×844 |
| CloseLive | 关闭窗口（可操作：点标题栏的关闭） | Main.dc.html | closerun | 1280×800 |
| CloseAsk | 关窗：计划运行中 | Main.dc.html | closeask | 1280×800 |
| CloseConfirm | 关窗：退出要再确认 | Main.dc.html | closeexit | 1280×800 |
| CloseIdle | 关窗：没有计划，托盘也不可用 | Main.dc.html | closeidle | 1280×800 |
| CloseHidden | 关窗：隐藏到后台以后 | Main.dc.html | closehidden | 1280×800 |
| UpdateLive | 检查更新（可操作：检查、下载、安装） | Main.dc.html | update | 1280×800 |
| UpdateAvail | 更新：发现新版本 | Main.dc.html | upavail | 1280×800 |
| UpdateDown | 更新：下载中 | Main.dc.html | updown | 1280×800 |
| UpdateReady | 更新：校验通过，计划还在运行 | Main.dc.html | upready | 1280×800 |
| UpdateFail | 更新：校验失败 | Main.dc.html | upfail | 1280×800 |
| CompLive | 高级功能：一键下载安装（可操作） | Main.dc.html | comp | 1280×800 |
| CompWrong | 手动导入时选错了文件 | Main.dc.html | compwrong | 1280×800 |
| CompOk | 高级功能：下载中 | Main.dc.html | compok | 1280×800 |
| CredForm | 填写账号密码 | Main.dc.html | credform | 1280×800 |
| CredSaved | 已保存账号，自动登录已启用 | Main.dc.html | credsaved | 1280×800 |
| CompFail | 下载失败：重试或手动导入 | Main.dc.html | compfail | 1280×800 |
| Relogin | 重新登录（可操作：有账号、没装识别） | Main.dc.html | relogin | 1280×800 |
| RlCap | 电脑上输验证码 | Main.dc.html | rlcap | 1280×800 |
| RlConfirm | 电脑上自动登录一次 | Main.dc.html | rlconfirm | 1280×800 |
| RlBad | 保存的密码不对 | Main.dc.html | rlbad | 1280×800 |
| LoginShort | 登录撑不到开放的提醒 | Main.dc.html | loginshort | 1280×800 |
| PhoneRelAll | 手机上重新登录：电脑没账号、没装识别 | Phone.dc.html | relall | 390×844 |
| PhoneRelAcct | 手机上重新登录：电脑没账号、装了识别 | Phone.dc.html | relacct | 390×844 |
| PhoneRelConfirm | 手机上重新登录：自动登录一次 | Phone.dc.html | relconfirm | 390×844 |
| PhoneRelBad | 手机上重新登录：保存的密码不对 | Phone.dc.html | relbad | 390×844 |
| TermsUpdate | 条款更新后重新同意（可操作） | Main.dc.html | termsupdate | 1280×800 |
| TermsDoc | 完整条款：同意新版 | Main.dc.html | termsdoc | 1280×800 |
| TermsPrivacy | 完整条款：隐私政策（只读） | Main.dc.html | termsprivacy | 1280×800 |
| TermsOff | 没同意条款时（可操作） | Main.dc.html | termsoff | 1280×800 |
| TermsWithdraw | 撤回条款同意 | Main.dc.html | termswithdraw | 1280×800 |
| PhoneTerms | 手机页：电脑上没同意条款 | Phone.dc.html | phoneterms | 390×844 |
| PopClock | 北京时间详情卡（可操作：悬停预览、点击固定） | Main.dc.html | popclock | 1280×800 |
| PopLogin | 登录详情卡 | Main.dc.html | poplogin | 1280×800 |
| PopDown | 北京时间没校准 | Main.dc.html | popdown | 1280×800 |
| DesignSpec | 字体与配色规范 | DesignSpec.dc.html | — | 1280×1960 |
| PopPhone | 手机访问详情卡 | Main.dc.html | popphone | 1280×800 |
| PreWarn | 开始前提醒（只提醒不拦） | Main.dc.html | prewarn | 1280×800 |
| NetOff | 计划运行中断网 | Main.dc.html | netoff | 1280×800 |
| Slept | 电脑睡眠错过了开放 | Main.dc.html | slept | 1280×800 |
| Broken | 程序组件缺失 | Main.dc.html | broken | 1280×800 |
| HelpKeys | 帮助里的键盘快捷键 | Main.dc.html | helpkeys | 1280×800 |
| LongName | 超长活动名和地点 | Main.dc.html | longname | 1280×800 |
| NarrowPop | 窄窗口：详情卡铺满宽度 | Main.dc.html | poplogin | 430×820（narrow） |
| NarrowWarn | 窄窗口：有提醒时先看计划再开始 | Main.dc.html | prewarn | 430×820（narrow） |
| ZeroAct | 学校没返回活动 | Main.dc.html | zeroact | 1280×800 |
| ClockHold | 沿用上次校准 | Main.dc.html | clockhold | 1280×800 |
| RunExpired | 运行中登录失效 | Main.dc.html | runexpired | 1280×800 |
| ToastMin | 后台结束的通知 | Main.dc.html | toastmin | 1280×800 |
| RunPhone | 从手机开始的计划 | Main.dc.html | runphone | 1280×800 |
| RunAuto | 等开放时自动登录 | Main.dc.html | runauto | 1280×800 |
| RunClick | 本场改用页面点击 | Main.dc.html | runclick | 1280×800 |
| PhoneReviewWarn | 手机核对计划带提醒 | Phone.dc.html | reviewwarn | 390×844 |
| Medium | 中等宽度 900：草稿 | Main.dc.html | draft | 900×700（medium） |
| MediumRun | 中等宽度 900：运行中 | Main.dc.html | running | 900×700（medium） |
| ListErr | 活动列表加载失败 | Main.dc.html | listerr | 1280×800 |
| ClockDown | 北京时间没校准 | Main.dc.html | clock | 1280×800 |
| Expired | 登录已失效 | Main.dc.html | expired | 1280×800 |
| Normal | 常态：还没选活动 | Main.dc.html | normal | 1280×800 |
| StopAsk | 停止计划前确认 | Main.dc.html | stopask | 1280×800 |
| Stopped | 停止后的逐场结果 | Main.dc.html | stopped | 1280×800 |
| CompAfter | 组件已装：位置与验证码识别未启用 | Main.dc.html | compafter | 1280×800 |
| CompNoSize | 读不到发布页：大小以发布页为准 | Main.dc.html | compnosize | 1280×800 |
| CredOcrOff | 登录恢复：验证码识别已装未启用 | Main.dc.html | credocroff | 1280×800 |
| Filters | 筛选：点开“开放时间”菜单 | Main.dc.html | filters | 1280×800 |
| NoResult | 搜索没有结果 | Main.dc.html | noresult | 1280×800 |
| Conflict | 时间重叠，保留原选择 | Main.dc.html | conflict | 1280×800 |
| Policy | 修改尝试时长与次数 | Main.dc.html | policy | 1280×800 |
| LogOpen | 运行记录展开 | Main.dc.html | logopen | 1280×800 |
| PhStopAsk | 关闭手机访问前确认 | Main.dc.html | phstopask | 1280×800 |
| PhAddPair | 再配对一台手机 | Main.dc.html | phaddpair | 1280×800 |
| CredClear | 清除已保存账号前确认 | Main.dc.html | credclear | 1280×800 |
| PhFail | 手机控制组件下载失败 | Main.dc.html | phfail | 1280×800 |
| RlCapBad | 重新登录：验证码认错 | Main.dc.html | rlcapbad | 1280×800 |
| TermsUnknown | 条款状态没能确认 | Main.dc.html | termsunknown | 1280×800 |
| SecondRun | 又打开了一次（只运行一份） | Main.dc.html | secondrun | 1280×800 |
| Migrated | 旧版本数据已搬到新位置 | Main.dc.html | migrated | 1280×800 |
| MigrateFail | 旧登录信息没能搬过来 | Main.dc.html | migratefail | 1280×800 |
| NarrowResult | 窄窗口：计划结果 | Main.dc.html | result | 430×820（narrow） |
| NarrowSettings | 窄窗口：设置 | Main.dc.html | settings | 430×820（narrow） |
| PhoneSearch | 手机页：搜索 | Phone.dc.html | search | 390×844 |
| PhoneStop | 手机页：停止计划前确认 | Phone.dc.html | stopsheet | 390×844 |
| PhoneCancel | 手机页：取消这一场前确认 | Phone.dc.html | cancelsheet | 390×844 |
| PhonePairFail | 手机页：配对码输错 | Phone.dc.html | pairfail | 390×844 |
| PhonePcList | 手机页：电脑上的列表没加载 | Phone.dc.html | pclisterr | 390×844 |
| PhonePcClock | 手机页：电脑上的北京时间没校准 | Phone.dc.html | pcclock | 390×844 |
| Login | 登录：在这里输入账号密码 | Main.dc.html | login | 1280×800 |
| LoginBrowser | 登录：选用学校登录页 | Main.dc.html | loginbrowser | 1280×800 |
| LoginWait | 登录：等在学校登录页登完 | Main.dc.html | loginwait | 1280×800 |
| LoginCap | 登录：下一步输验证码 | Main.dc.html | logincap | 1280×800 |
| LoginBad | 登录：账号或密码不对 | Main.dc.html | loginbad | 1280×800 |
| NarrowLogin | 窄窗口：登录 | Main.dc.html | login | 430×820（narrow） |
| ConflictTip | 时间重叠：不可加入与原因气泡 | Main.dc.html | conflicttip | 1280×800 |
| ConflictNoCancel | 时间重叠：已报名那场不能取消 | Main.dc.html | conflictnocancel | 1280×800 |
| ConflictPast | 时间重叠：已报名那场取消时间已过 | Main.dc.html | conflictpast | 1280×800 |
| ConflictUnknown | 时间重叠：还不知道能不能取消 | Main.dc.html | conflictunknown | 1280×800 |
| CrossDay | 跨天时段与报后可退、不可退 | Main.dc.html | crossday | 1280×800 |
| CancelAsk | 取消报名前确认 | Main.dc.html | cancelask | 1280×800 |
| CancelBusy | 正在取消报名 | Main.dc.html | cancelbusy | 1280×800 |
| CancelDone | 取消报名：已取消 | Main.dc.html | canceldone | 1280×800 |
| CancelRefused | 取消报名：学校没有取消 | Main.dc.html | cancelrefused | 1280×800 |
| CancelUnknown | 取消报名：没能确认 | Main.dc.html | cancelunknown | 1280×800 |
| PhoneConflict | 手机页：时间重叠，点按看原因 | Phone.dc.html | conflict | 390×844 |
| PhoneActPending | 手机页：举办时间待公布 | Phone.dc.html | actpending | 390×844 |
| PhoneSignedActPending | 手机页：已报名活动缺举办时间 | Phone.dc.html | signedactpending | 390×844 |
| TimelineWide | 时间轴活动列表（宽档） | Main.dc.html | tlwide | 1280×800 |
| TimelineFilters | 筛选：活动类型多选菜单 | Main.dc.html | tlfilters | 1280×800 |
| TimelineCompact | 时间轴活动列表（1040 宽边界） | Main.dc.html | tlwide | 1040×800 |
| TimelineMed | 时间轴活动列表（中档） | Main.dc.html | tlwide | 900×800（medium） |
| TimelineNarrow | 时间轴活动列表（窄档） | Main.dc.html | tlwide | 430×900（narrow） |
| TimelineShort | 时间轴活动列表（矮档） | Main.dc.html | tlwide | 1280×600（short） |
| PhoneTimeline | 手机页：时间轴列表 | Phone.dc.html | picked | 390×844 |
| DescNormal | 活动简介浮层：正常 | Main.dc.html | descnorm | 1280×800 |
| DescLong | 活动简介浮层：长简介 | Main.dc.html | desclong | 1280×800 |
| DescEmpty | 活动简介浮层：未提供 | Main.dc.html | descempty | 1280×800 |
| DescFail | 活动简介浮层：同步失败 | Main.dc.html | descfail | 1280×800 |
| NarrowDesc | 窄窗口：活动简介浮层 | Main.dc.html | descnorm | 430×900（narrow） |
| DescScope | 活动简介浮层：面向范围未识别 | Main.dc.html | descscope | 1280×800 |
| LoginStepTwo | 自动登录步骤：还差 2 步 | Main.dc.html | lsteptwo | 1280×800 |
| LoginStepCred | 自动登录步骤：还差账号密码 | Main.dc.html | lstepcred | 1280×800 |
| LoginStepOcr | 自动登录步骤：还差安装验证码识别 | Main.dc.html | lstepocr | 1280×800 |
| LoginStepEnable | 自动登录步骤：已安装等启用 | Main.dc.html | lstepenable | 1280×800 |
| LoginStepReady | 自动登录步骤：已就绪 | Main.dc.html | lstepready | 1280×800 |
| LoginStepBadPwd | 自动登录步骤：密码已失效 | Main.dc.html | lstepbadpwd | 1280×800 |
| ProgCard | 程序组统一卡片 | Main.dc.html | progcard | 1280×800 |
| ListSkel | 列表加载：首次加载骨架屏 | Main.dc.html | listskel | 1280×800 |
| ListRefreshing | 列表加载：有数据时正在刷新 | Main.dc.html | listrefresh | 1280×800 |
| ListRefreshFail | 列表加载：刷新失败保留旧列表 | Main.dc.html | listreffail | 1280×800 |
| TopTransitions | 顶栏四类状态切换规则 | Main.dc.html | topmatrix | 1280×800 |
| BannerNotice | 横幅：一次性提示（知道了） | Main.dc.html | bnotice | 1280×800 |
| BannerCollapse | 横幅：持续告警收起留顶栏提示点 | Main.dc.html | bcollapse | 1280×800 |
| BannerInlineClose | 横幅：设置内联反馈带关闭按钮 | Main.dc.html | binline | 1280×800 |
| MediumFull | 中等宽度 720：状态拉满，品牌名只留标志 | Main.dc.html | medworst | 720×800（medium） |
| MediumPop | 中等宽度 768：登录详情卡 | Main.dc.html | poplogin | 768×820（medium） |
| MediumClock | 中等宽度 768：北京时间详情卡 | Main.dc.html | popclock | 768×820（medium） |
| MediumLogin | 中等宽度 768：登录框 | Main.dc.html | login | 768×820（medium） |
| FilterBar | 筛选：条件生效后的胶囊条 | Main.dc.html | fbar | 1280×800 |
| AutoJoin | 提案：按规则自动加入（设置、首次确认、通知与撤掉） | AutoJoin.dc.html（静态页） | — | 1280×820 |
| Autostart | 登录 Windows 后自动在后台启动（故事板：开关与确认、托盘、后台通知、没跑完的计划、三种情况） | Autostart.dc.html（静态页） | — | 1280×900 |
| AppIdentity | 改名 Admit 与 Windows 应用身份（顶栏、启动应用、文件属性、开始菜单、通知；不改的内部标识） | AppIdentity.dc.html（静态页） | — | 1280×600 |
| Fonts | 字体方案对比（待选） | Fonts.dc.html（静态页） | — | 1280×1560 |
| Polish | 组件细节规范（精细化） | Polish.dc.html（静态页） | — | 1280×1480 |
| ImplNotes | 实现备注 | ImplNotes.dc.html | — | 1280×2120 |
