# 产品决策记录（decisions/）

> 这里只记录**已经敲定的产品规则**：为什么这样定、用户能看到什么。
> 字段定义、接口载荷和验收标准在 `docs/`（工程真源），本目录不复制第二套契约，
> 只在每份记录末尾链接对应的技术文档。

## 目录

| 编号 | 决策 | 状态 |
|---|---|---|
| [001](001-product-naming.md) | 产品命名：校园活动预报名工具 | 被决策 022 取代 |
| [002](002-signup-modes.md) | 双报名模式与已截止（预报名 / 立即报名·抢名额 / 已截止） | implemented |
| [003](003-retry-policy.md) | 可配置重试策略与报名截止硬上限 | implemented |
| [004](004-multi-activity-and-conflict.md) | 多活动计划与举办时段冲突检查 | implemented |
| [005](005-attendance-filters.md) | 签到 / 签退三态筛选 | implemented |
| [006](006-session-persistence.md) | 登录态持久化与启动校验 | implemented |
| [007](007-runtime-timeline.md) | 运行时间线：真实事件 + 原定参考 + 统一截止 | implemented（真机验收待用户） |
| [008](008-lifecycle-version-release.md) | 应用生命周期、版本单一来源与 EXE/ZIP 发布资产 | implemented（隔离技术已通过，用户与正式发行待确认） |
| [009](009-replayable-product-tour.md) | 五步可重播功能引导（帮助内重播，内容版本 3；2026-11-02 由六步修订） | implemented（五步引导与行为回归已落地；真机视觉定位由用户复核） |
| [010](010-standalone-exe-and-settings.md) | 独立可用单EXE与组件诊断 | implemented（离线实包已通过；辅助入口 2026-11-02 改由 011/014 承担） |
| [011](011-unified-help-and-manual-update.md) | 设置 + 帮助分工与手动检查更新（2026-11-02 由单帮助入口修订） | implemented（设置抽屉与帮助分工已随新工作台上线 1.4.1） |
| [012](012-independent-beijing-clock.md) | 独立北京时间贯穿界面/计划/worker/登录估算（006/007/008 受影响条款就地修订） | confirmed + implemented（隔离验收见 20261026-independent-beijing-clock result；真实学校验收 pending） |
| [013](013-distribution-and-privacy.md) | 分发形态、隐私边界与条款同意策略 | implemented（三资产已发布；真实学校窗口属用户验收） |
| [014](014-workbench-ui.md) | 新工作台：时刻表与计划栏、窗口分档、计划阶段与提醒 | implemented（新工作台已落地；2026-11-24 界面翻新由[决策 017](017-workbench-refresh.md) 承接；2026-11-28 C2 精细化修订；2026-12-13 定界面精修方向「检票口」，分五批落地） |
| [015](015-signup-path-and-replies.md) | 报名链路：密钥来源、回包分类、终态核对、登录失效 | implemented（本机回归测试通过；服务器直发签名与主动换新避让 2026-11-26 经用户确认已有真实报名成功） |
| [016](016-conflict-visibility-and-cancel.md) | 冲突看得见、跨天如实写、报后能不能退、电脑端取消报名 | confirmed（代码与离线单元测试已落地；真机取消与学校回包未验证） |
| [017](017-workbench-refresh.md) | 界面翻新：时间轴卡片、活动类型、活动简介与口语文案 | implemented（1.3.0 已发布；2026-11-26 用户真窗口复核与目标用户反馈收尾；部分边界列已知限制） |
| [018](018-owner-chat-self-service.md) | 私聊自助：我的报名、预报名查冲突、私聊取消、开始与签退提醒、变动通知 | implemented（A–F 项已上线并真机验收正常；直发见[决策 015](015-signup-path-and-replies.md)） |
| [019](019-auto-join-rules.md) | 按规则自动加入报名计划（选中后开放前 10 分钟进计划；改硬边界、条款升 r7） | confirmed（已实现，待用户真窗口验收；r7 措辞已定稿） |
| [020](020-second-classroom-score.md) | 我的二课：成绩单与活动得分（只读、只在电脑上、不落盘；条款并进 r7） | confirmed（已实现，待用户真窗口验收） |
| [021](021-autostart-background.md) | 登录 Windows 后自动在后台启动（默认关；没跑完的手动计划只提醒；条款升 r8） | confirmed（已实现，待用户真窗口验收） |
| [023](023-course-schedule.md) | 课表：本人周课表与撞课提示（只在电脑上；课表存本机、教师只存姓；主动、打开即更新、每 6 小时更新；条款升 r9） | confirmed（待实现） |
| [022](022-name-and-windows-identity.md) | 改名 Admit：窗口与顶栏写 Admit，系统列表写 Admit 二课；发布者 Env0i、应用标识 Env0i.Admit；内部标识不动 | confirmed（已实现，待用户真窗口验收） |

> 008/010 机制已有隔离运行证据；有效登录真机验收和正式发行仍各自待确认。
> 不应把用户验收未完成混写成代码尚未实现，规则确认与实现验收分列，
> 不把「accepted 的提案」或「代码已写」当成「用户验收通过」。
> 010 部分取代 008 的旧资产口径（外置 worker 定位与五成员 ZIP 已标历史）。
> 2026-10-25 返修轮只取代 010 的**辅助入口名称与视觉**（设置 → 更多），资产形态与组件闭环不变。
> 2026-11-02 新工作台（014）把 009 改为五步、把 011 改为「设置 + 帮助」分工，并再次取代 010 的辅助入口摆放；
> 010 的独立 EXE、四成员 ZIP、组件资产形态与组件闭环不变。

## 每份记录必须包含

1. **状态**：confirmed / implemented / pending / proposed（口径见下）
2. **日期**：规则敲定的时间
3. **问题**：这个决策回答什么问题
4. **用户确认的规则**：定下来的规则本身
5. **用户可见行为**：界面上实际表现成什么样
6. **工程契约链接**：`docs/UI_SPEC.md`、`docs/RETRY_POLICY_GUIDE.md` 或 `local/README.md` 的对应章节
7. **已知限制**：当前没做到或故意不做的
8. **变更方式**：以后要改这条规则，需要动哪些地方

## 状态口径

- **confirmed**：产品规则已敲定。**只表示规则定了，不等于代码已经验收通过。**
- **implemented**：confirmed，且当前代码已落地并有回归测试或验收证据。
- **pending**：规则已确认但代码尚未闭合（或只闭合了一部分），记录里必须写清缺什么。
- **proposed**：还没敲定的新想法，不放本目录，放 [../proposals/](../proposals/)。

规则与实现可能短暂脱节：文档先行标 confirmed、代码随后追上是正常节奏；
反过来（代码已实现、规则未记录）不允许——发现时先补记录。
