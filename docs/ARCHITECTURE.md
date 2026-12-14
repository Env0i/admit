# 架构与数据流

服务器上一共四个 systemd 服务（含一个飞书机器人进程，单应用 combined 双入口）、一个 timer、十一条 cron。所有脚本都跑在 `/root/campus-activity-watch`，
只有登录态文件放在 `/root/campus-login`，机器人跑在 `/root/campus-bot`。

三个业务入口对应三条权限边界：**自动推送只发消息、群查询只回答问题、owner 私聊才动手**。
其中群 @ 查询与 owner 私聊由**同一个飞书自建应用**承载，`BOT_ROLE=combined` 的单个长连接进程按
`chat_type` 分流；三个入口共用同一份「学校公开活动」数据，但不共享任何个人执行状态。

## 认证边界（谁登录、谁能做什么）

全项目只有**一个学校账号会话**：部署者本人的。谁都没有第二条登录路径。

| 入口 | 登录来源 | 可见数据 | 允许的动作 | 明确禁止 |
|---|---|---|---|---|
| 本机版 GUI/CLI | 使用者本人手动登录（浏览器输入，密码不落盘） | 本人账号的活动与报名状态 | 本人账号的报名计划 | 代他人报名、批量提交 |
| 群 webhook 推送 | 服务器上的部署者会话 | 公开活动字段 | 只发消息 | 任何报名动作 |
| 自建应用机器人（combined） | 服务器上的部署者会话 | 群事件：公开活动字段；owner p2p：本人清单 | 群 @ 只读回答；p2p 本人报名与取消 | 群内任何报名动作、替群成员报名 |

要点：**群成员不登录学校系统、也不向机器人提供任何学校凭证**；服务器仍需部署者会话才能
查询公开活动。群查询不是"匿名访问学校接口"，而是部署者会话的只读代答。私聊动作只认
`PRIVATE_OWNER_OPEN_ID` 对应的部署者本人。数据边界与告知义务见
[USER_AGREEMENT.md](USER_AGREEMENT.md) 与 [PRIVACY_POLICY.md](PRIVACY_POLICY.md)。

## 数据流

```
                 ┌──────────────────────────── cron ────────────────────────────┐
                 │ 07:00/10:30/16:30/21:30 run.py   */5 scan.py  */15 token_probe │
                 │ */1 activity_watch.py（自己按 next_poll_at 控频）              │
                 └───────────────┬──────────────────────────┬───────────────────┘
                                 │                          │
        ┌────────────────────────▼───────────┐   ┌──────────▼──────────┐
        │ data/session.json (token, 600)     │◄──┤ campus-login daemon  │  每 2h 校验
        └────────────────────────┬───────────┘   │ server_refresh.js   │  storage_state.json
                                 │               └──────────┬──────────┘
                     fetch.py ───┤                          │ 失效时
                                 ▼                          ▼
             POST /dr/api/rjyHd/listActivity        auto_login.py（验证码 OCR，≤3 次）
                                 │                          │
                 ┌───────────────┴────────────────┐         │
                 │ 公开活动 + 去重（state.json）  │         │
                 │ 发现时刻/状态（activity_watch）│         │
                 └───────┬───────────────┬────────┘         │
                         ▼               ▼                  │
    run.py ──► notify.py ──► 飞书群卡片 │                    │
    activity_watch.py ──► run.send_watch_events ──► 群卡片   │
    scan.py（临近提醒）─────────────────┘                    │
                         │                                   │
    bot.js（combined，单进程）── 群 @ 只读查询 ──► query.py ─────┘
                              └── owner p2p 按钮 ──► watchlist.py ──► watchlist_runner.py
                                                                        │
                                                          到点 systemd-run grab_signup.py
                                                                        │
                                                                  结果私聊回报
```

## 模块职责

| 文件 | 职责 | 谁调用 |
|------|------|--------|
| `server/scripts/lib/common.py` | 学校地址唯一来源、会话读写、原子写、跨进程锁、业务北京时间、动态监测配置 | 所有脚本 |
| `server/scripts/lib/fetch.py` | 取 token → 分页拉活动 → 归一化（含公开字段白名单）→ 公开状态分类 | run/scan/query/activity_watch |
| `server/scripts/push/activity_watch.py` | 公共活动动态发现：指纹、首次发现、状态转移、改期事件、固定节奏轮询、单飞锁、退避；首轮只建静默基线 | cron（每分钟唤醒） |
| `server/scripts/push/run.py` | 一轮推送：抓取 → 卡片 → 群推送 → 私聊预报名卡；动态事件聚合通知入口 | cron / activity_watch |
| `server/scripts/push/scan.py` | 每 5 分钟：开放前 10 分钟的临近提醒（只报时间） | cron |
| `server/scripts/push/remind.py` | 07:05 当天活动私聊提醒 | cron |
| `server/scripts/lib/card.py` | 飞书卡片 JSON 构造：公共只读卡片 + 私聊预报名卡片，状态词唯一来源 | run/scan/remind/query/bot |
| `server/scripts/lib/render.py` | 文案排版（纯文本与卡片共用） | card/run/scan |
| `server/scripts/lib/notify.py` | 推送通道：webhook / 飞书应用、卡片、私聊、更新卡片 | 全部发送方 |
| `server/scripts/login/token_probe.py` | token 有效性探针 + 连续失败告警 | cron |
| `server/scripts/login/token_report.py` | token 寿命汇总 | cron |
| `server/scripts/ops/net_probe.py` | 出网自检（静态页，不带 token） | cron |
| `server/scripts/signup/grab_card.py` | 预报名卡片的发送快照与整卡刷新 | run / bot / watchlist |
| `server/scripts/signup/watchlist.py` | 预报名清单状态机（queued/running/done/failed/missed） | bot / runner |
| `server/scripts/signup/watchlist_runner.py` | 每分钟对齐清单，到点 `systemd-run` 拉起抓取 | cron |
| `server/scripts/ops/trigger_server.py` | HTTP 一键触发（`/run/<token>`） | 手机浏览器 |
| `server/deploy/login/server_refresh.js` | 常驻守护：每 2h 校验并回写会话 | systemd |
| `server/deploy/login/auto_login.py` | 失效时无人值守重登：验证码 OCR + 页面提交 + 原子写会话 | timer（5 分钟） |
| `server/deploy/signup/grab_signup.py` | 到点进详情页点「立即报名」，结果私聊回报 | watchlist_runner |
| `server/deploy/install/set_credentials.py` | 交互写入 `credentials.json`（唯一放账号密码的地方） | 人工一次 |
| `server/bot/bot.js` | 飞书长连接：`BOT_ROLE=combined` 单进程按 `chat_type` 分流——群 @ 只读查询 / owner p2p 个人动作 | systemd（一个实例） |

## 接口清单

| 接口 | 方法 | 用途 |
|------|------|------|
| `/dr/api/rjyHd/listActivity` | POST | 活动列表（分页，`pageSize` 最大 500） |
| `/dr/api/rjyHd/getInfo/<id>` | GET | 活动详情（`qxbm` 映射为 `cancel_allowed`，`sfkybm` 映射为 `can_sign`，决策 016） |
| `/dr/api/rjyHdCyr/getJoinInfo/<id>` | POST | 我是否报名（`data` 非 null 即已报；取消报名后的复查也用它） |
| `/dr/api/rjyHdCyr/cancel/<id>` | GET | 取消报名（明文活动 id，无 hash、无请求体；**结果以 `getJoinInfo` 复查为准**，回包只作参考，决策 016） |
| `/dr/api/rjyHdCyr/signUp/<hash>` | GET | 报名（hash 用运行时密钥现算；直发为主，点击兜底，见下节） |
| `/dr/api/upms/security/runtime/profile` | POST | 取 16 位运行时密钥（开抢前每场一次，只放内存，不落盘、不写日志） |
| `/dr/api/auth/captcha` | POST | 登录验证码（`{client,userType}` → `{key,image}`） |
| `/dr/api/auth/login` | POST | 登录（带签名头，只能用真实页面提交） |

失效响应统一是 `{"code":4001,"message":"身份验证失败！"}`，`fetch.py` 见到即抛 `PermissionError`、退出码 2。

## 去重机制与状态文件

### `data/state.json`（推送进度）

| 键 | 语义 | 写入时机 |
|----|------|----------|
| `announced` | 已推送过的活动（id → 首次推送时间） | **推送成功后**才写 |
| `last_push_ts` | 上一次成功推送的时间戳 | 同上 |
| `reminded_signup` | 已提醒过「报名开始」的活动 | 临近提醒成功后 |

`run.py` 用 `data/.state.lock` 在锁内先占位、推送成功再落盘；
进程崩溃或推送失败会回滚占位，所以「失败」不会被误记成「已推送」。
`GUARD_MINUTES=60` 防同一时点重复跑。

### `data/activity_watch.json`（动态发现）

| 键 | 语义 |
|----|------|
| `initialized_at` | 首次成功抓取建立基线的时间；空串 = 还没建过基线 |
| `baseline_initialized` | 基线是否已建立。为 `true` 后即使活动库被清空也不再重建基线，避免把之后的第一条新活动静默吞掉 |
| `activities[id].discovered_at` | **本次发现时刻**（第一次在活动库里看到这条的时间） |
| `activities[id].sign_start` | **原定开放时间**（学校字段，两者必须分开保存） |
| `activities[id].first_status` | 首次发现时的状态（`open` 说明是一发现就已经开放） |
| `activities[id].status` | 上次判定的状态（pending/open/closed/unknown） |
| `activities[id].missing_rounds` | 连续几轮没抓到（满 3 轮才移除，不推断「已结束」） |
| `pending_events` | 已生成、还没推送成功的事件；推成功才清空。**首轮建基线时恒为空**，所以升级上线不会补发历史活动 |

三份状态互不覆盖：清空 `announced` 不会让动态监测重发历史事件，反之亦然。
`activity_watch.py` 不读也不写 `watchlist.json`。首次成功抓取只建立基线、
不发送通知的完整理由见 [TIMING_AND_DEDUP_ANALYSIS.md](TIMING_AND_DEDUP_ANALYSIS.md) §7.7。

## 推送节奏

| 时间 | 内容 | 通道 |
|------|------|------|
| 07:00 | 今日/待开放活动日报 + 私聊预报名卡 | 群 + owner 私聊 |
| 07:05 | 「今天要参加的活动」 | 仅 owner 私聊 |
| 10:30 / 16:30 | 增量日报 | 群 |
| 21:30 | 晚归签到提醒 + 已开放清单 | 群 |
| 每 5 分钟 | 临近提醒（≤10 分钟开放的活动，只报时间） | 群 |
| 每分钟唤醒 | 动态监测：白天每 3 分钟、夜间每 10 分钟真正访问学校（固定节奏，不做临近加密） | 群（有事件才发） |
| 每 15 分钟 | token 探针（不推送，仅告警） | 私聊 |

请求量账本见 [TIMING_AND_DEDUP_ANALYSIS.md](TIMING_AND_DEDUP_ANALYSIS.md) §3.1。

## 告警链路

| 探针 | 频率 | 判定 | 文案 |
|------|------|------|------|
| `token_probe.py` | 15 分钟 | 连续 2 次 `fail`（`ok` 清零） | 登录态失效，需要重新登录 |
| `token_probe.py` | 15 分钟 | 连续 2 次 `http-error`/`bad-json` | 学校接口探测不通，多半是出网/带宽问题 |
| `net_probe.py` | 5 分钟 | 连续 2 次取不到学校静态页 | 区分「整机断网」与「仅学校站点不通」 |
| `auto_login.py` | 5 分钟（timer） | 3 次登录失败 | 自动登录失败，需人工介入 |
| `activity_watch.py` | 每次成功抓取后 | 连续失败按 120/300/900 秒退避 | 只写 `data/activity_watch.log`，不往群里发技术错误 |

告警一律优先私聊 owner，失败回落群通道；同一失效周期只发一次，恢复后自动清零。

## 本机工具（local/）分层

本机版按 Clean/Hexagonal 方向分层，依赖只准向下；各层按功能分子目录，三层用同一套功能名：

```
ui/（WebView 界面）→ app.py（Api 外观/组合根入口）→ application/（用例）→ domain/（纯规则）
                                                   └→ infrastructure/（副作用适配器，由外观注入端口）
组合根接线：local/composition/（按功能分文件，工厂经 app 模块对象取名字注入；21 个服务的装配体都在这里）
```

| 层 | 模块 | 做什么 | 谁调用 | 依赖什么 |
|----|------|--------|--------|----------|
| domain | `login/login_rules` | 登录三态快照分类、check 四态结论、来源行归因、重登入口的四类判断（自动重登资格、迟到窗口、手工分流、静默恢复态） | app 外观、application | 无（纯函数） |
| domain | `login/terms_rules` | 条款同意快照（只看 terms_version / terms_accepted_at 两个偏好键）与未同意时的统一拒绝载荷；当前版本由调用方传入 | application.login.terms_service、app.terms_state | 无（纯函数） |
| domain | `signup/retry_rules` | `[retry]` 行解析、次数归并、telemetry 载荷、策略归一 | application | 无 |
| domain | `plan/plan_rules` / `plan/plan_validation` | 计划项归一化/截止门禁、列表合并、任务终态分类、计划纯校验（条目与时段冲突） | app 外观、application、signup_plan | 无（classify_mode/validate_fn/epoch_of 由 app.py 注入） |
| domain | `signup/cancel_rules` | 取消报名回包的清洗（去控制字符、截 80 字）与 worker 输出归一化；grab 与 app 共用一份 | grab、app 外观 | 无（纯函数） |
| domain | `desktop/lifecycle_rules` | 跨关闭时长/质量记账（v1 文本 / v2 epoch） | infrastructure | 无 |
| domain | `common/time_text` / `worker/worker_lines` / `common/demo_data` / `common/errors` | 时间文本换算、worker 行解析/格式化、演示样例、语义类型 | 各层 | 无（换算/格式化函数由 app.py 注入；不读墙钟，此刻值由调用方传入） |
| domain | `score/score_rules` | 二课成绩单、加减分明细与活动得分的规范化：分数字符串与空值口径、`*Jg` 为空按不合格、类别补齐、明细排序、待认定按 id 集合判定、学期选择；学期列表、映射后的字段都已丢掉姓名、班级等身份列 | worker 的 score 子命令、界面服务 | 无（纯函数） |
| application | `coordination` | 持有协调锁、关闭屏障、忙碌槽位和进程登记表 | app 与各用例 | 无锁的已发布计划状态端口 |
| application | `plan/plan_service` / `plan/plan_task_monitor` / `plan/plan_admission` | 单场 worker 启动与监督（`plan_task_monitor` 承接看门狗与行解析）；计划接纳、请求对账、代次与终态发布 | app.Api 计划方法 | domain + 注入端口 |
| application | `signup/signup_cancellation` | 单场取消的占位、worker 调用与活动缓存回写 | app.Api.cancel_signup | 协调状态、活动缓存 + 注入端口 |
| application | `worker/worker_service` / `worker/worker_clock` / `worker/worker_auth` / `worker/worker_runtime` / `desktop/clock_service` / `desktop/desktop_lifecycle` | worker 受管创建及回收、worker 时钟/鉴权探测/运行期封装、业务时钟校准、关停屏障与资源收尾 | app.Api、grab 入口 | 协调状态/grab 端口 + 注入端口 |
| application | `desktop/update_service` / `desktop/update_version_download` | 更新的状态与用例（UpdateService）及版本目录下载辅助，端口由 Api 在调用时注入 | app.Api 更新方法 | 注入端口 |
| application | `components/advanced_component_service` / `components/split_asset_flow` | 高级组件下载/校验/安装状态机及分片资产组无锁编排 | app.Api 组件方法 | 注入端口 |
| application | `login/login_service` | check 事件载荷与 done 结论整理 | 登录恢复与 worker 用例 | domain |
| application | `login/login_recovery` | check 的单飞与补查、最近一次校验结论、登录失效推送（同一次失效只推一次） | app.Api.check、重登入口 | 协调锁 + 注入端口 |
| application | `login/login_relay_service` / `login/login_relay_protocol` | 手机重登中继会话管理与协议行事件解析状态投影 | app.Api、手机访问 | domain + 注入端口 |
| application | `login/relogin_entry` | 重登入口与自动重登门：四道前置门、自动发起与中继收敛、凭据的暂存与落盘时机；判断全在 `domain.login.login_rules` | app.Api 的重登方法（同名转发） | 协调锁、LoginRecovery 状态 + 注入端口 |
| application | `login/terms_service` | 条款门禁（学校联网动作的最终防线）与同意、撤回两次偏好写入；版本判定先于取时间与写入，计划在跑时拒绝撤回 | app.Api 的 _terms_gate、accept_terms、withdraw_terms（同名转发） | domain + 注入端口（TermsPorts） |
| application | `desktop/desktop_window` | 窗口外壳：关窗三选与偏好、隐藏与唤回、托盘、二次打开、计划结束通知；窗口状态只在本服务上（`api._desktop_window`），Api 不再代理旧字段名 | app.Api 的窗口方法（同名转发）、`main()` 的 closing/minimized/restored 接线 | 协调锁 + 注入端口 |
| application | `score/score_service` / `worker/worker_score` | 只读查询的用例（条款门、演示、单飞、忙碌与取消与关闭与快开抢拒绝、起一次性 worker 并透传）与 score 子命令的解析、一行 JSON 输出；学校查询端口由 grab 注入 | app.Api.second_classroom、grab | domain + 注入端口 |
| infrastructure | `stores/prefs_store` | ui.json 跨进程锁 + 原子读-合并-写 | app 外观、lifecycle_store | 无 |
| infrastructure | `desktop/process_tree` | Windows Job Object 进程树所有权、taskkill 整树终止 | app 外观（spawn 端口） | 无 |
| infrastructure | `stores/lifecycle_store` | 启动冻结/心跳/正常关闭的 ui.json 记账 | app.get_lifecycle | prefs_store + domain |
| infrastructure | `clock/business_clock` / `clock/sntp_packet` / `clock/clock_client` | 独立业务时钟（BusinessClock）、SNTP 报文编解码、只读快照客户端（ClockClient） | app 外观、grab、signup_plan | 标准库 |
| infrastructure | `components/component_packages`（及 `component_manifest`/`component_storage`/`component_transactions`/`component_artifacts`/`component_cloudflared`） | 高级组件清单校验、事务锁与回收、旧单体换位、schema2 资产缓存与组提交、`cloudflared` 自检与存储；`component_packages` 为对外门面 | app、advanced_features、tunnel_manager、发版脚本 | domain + infrastructure |
| infrastructure | `desktop/webview_mime` | 把 .js 显式登记为 text/javascript（标准库 mimetypes），压过 Windows 注册表可能记下的 text/plain——模块脚本严格要求 JavaScript 类型，类型不对整张模块图都不加载 | infrastructure 包导入时调用一次（拆 Api、起窗代码搬出 app.py 后改为起窗前显式调用） | 无 |
| infrastructure | `school/score_queries` | 四个只读接口（学期、成绩单、加减分明细、我的活动）的路径与回包映射，只留分数有关字段 | worker 的 score 子命令 | domain 的分数口径 |
| infrastructure | `update/component_release` | 按版本标签取发布清单、解析组件资产，把限速、没发布、超时、网络、清单不可用分开报 | app.Api._resolve_component_asset（同名转发） | update_check 与组件中文名由调用方传入 |
| interface | `app.py` | Api 的类声明与少数固定方法（构造、帮助、许可证、偏好保存、单场计划任务）、条款版本号与启动入口、main；composition root 入口：装配体经 `local/composition/` 向 domain/application 注入 signup_plan 纯函数、time_contract 换算、business_clock 异常类型 | pywebview / 测试 | 全部下层（裸名注入缝保持 app.X 可替换） |
| interface | `ui/state/**` | 状态仓库 S 与纯投影（clock/plan/login/filters/labels/time/task-display/terms） | controllers/views | 仍引用上层名字的存量例外记在 `tools/code_shape/ui_layer_allow.json`，只减不增（如 state/clock.js 调 views/list.js 的 `render`）；过渡期起，迁成模块的状态文件在 `ui/features/<功能>/state*.js`（首个是 features/terms/state.js），模块的层规则与检查见 `tools/code_shape/README.md` 的 ui_modules.mjs |
| interface | `ui/controllers/**` | 用例编排与桥接（bridge/refresh/terms/prefs/tick） | app.js 事件绑定 | state + api()；terms controller 与 `ui/features/update/actions.js` 零 DOM（结构契约测试守护）；时钟手动校准与本机快照轮询位于 `ui/features/clock/actions.js`；计划栏与浏览器登录的编排已迁成模块，见 `ui/features/plan/actions*.js` 与 `ui/features/login/actions-browser.js`，入口 `main.js` 与过渡名单 `legacy-globals.js` 不限层；模块的层规则与检查见 `tools/code_shape/README.md` |
| interface | `ui/views/**` | DOM 呈现（list/board/login/clock/clock-pop/log/selection/terms/help/update） | render/tick 与 controller 调用 | state 投影；terms/update 的 DOM 查询与呈现全部在此；原则上只依赖 state、不发桥接请求、不调控制器，存量例外同样记在 `tools/code_shape/ui_layer_allow.json`；迁成模块的视图文件将是 `ui/features/<功能>/view*.js`（共用结果条呈现在 `ui/features/shell/view-result.js`，引导呈现在 `ui/features/shell/view-tour.js`，引导编排在 `ui/features/shell/actions-tour.js`）；过渡期普通脚本先跑、模块后跑，两边经 window 上挂的名字互调；模块的层规则与检查见 `tools/code_shape/README.md` |

组合根分两层：`app.py` 只放 Api 的类声明与少数被发版/界面测试按源码钉住的方法（构造、
帮助、许可证、偏好保存、单场计划任务），以及条款版本号与启动入口（条款门禁与同意、撤回在 application.login.terms_service）；Api 的其余桥接方法都在
`local/composition/api_facade.py` 的门面基类 `ApiFacade` 里，按计划、登录、手机、组件、
桌面分段。全部服务的组装体
与端口接线也在 `local/composition/`（按功能分文件，测试会按 `app.X` 换掉的名字和
`app.py` 自己定义的常量、函数经 app 模块对象取，补丁照常生效，其余直接导入）。

门面方法只转发到服务；服务由 `Api.__init__` 直接写
`self._x = _wiring_m.build_x(self, _APP)` 构造（锁图守卫按这一行穿透进 wiring
文件）；新增桥接方法放进门面对应的段，新功能的接线写进 composition。

接线函数拿到的 `api` 按文件标成 `composition/deps.py` 里的类型视图（`QueryDeps`、`LoginDeps`、
`PlanDeps` 等）：每个视图只列这个文件用到的服务与门面方法，mypy 据此检查接线里每处
`api.<名字>`，并在 `Api.__init__` 调装配函数的地方核对 Api 满足视图。`ApiServices` 只有注解，
标出 Api 上各服务的类型，是门面的基类，运行期不起作用；服务仍在调用时经 `api` 现取，
测试中途替换 `api._relay` 这类服务照常生效。

组合根的**装配期副作用恰两处**：`composition/wiring_plan.py` 的 `build_auto_join`
（开关打开时恢复自动加入，起守护线程）与 `composition/wiring_login.py` 的
`build_auto_relogin`（起自动重登监视器线程）。另有装配前启动流
`composition/startup_background.py`（后台启动的藏窗、分离进程转交与启动项修正），
它不在 wiring 函数内——排查启动行为时别把这份清单当成全部启动路径。

前端脚本按 index.html 的加载序执行（保持原 app.js 的顶层初始化依赖；views/terms.js、
views/update.js 排在各自的消费者之前（更新用例已迁入 `features/update/actions.js`）），app.js 只保留 boot 初始化、
`window.onBackend` 事件分发和 DOM 事件绑定。状态唯一持有者是 `state/store.js` 的 `S`；
界面测试两种手法并存：文本断言核对「前端脚本联合源码」（`read_ui_scripts()`，
led.js 除外），行为测试经 `run_js()` 交给 node 沙箱按同一加载序回放并断言返回值。
同一批 `test_ui_contract_*.py` 里混用，多数分片已以行为测试为主。

兼容入口边界（重构未删旧名）：`app.py` 保留旧模块级名字的兼容包装/再导出（测试按
`app.X` 注入与 patch 的语义不变）；`views/update.js` 的 `paintUpdate` 同时是
`features/shell/actions-help.js` 消费的更新呈现入口。DOM 分离是**局部完成**而非全局：条款/更新两个
用例已零 DOM（结构契约测试 `LayerBoundaryContractTests` 守护），但
`controllers/tick.js` 仍做每秒增量 DOM 更新、`app.js` 事件绑定直接触 DOM——全局
controller/view DOM 分离不在本轮范围。

### 锁的先后（2026-11-17）

本机版的锁按固定等级获取，嵌套越深，等级只许变大。静态守卫：`local/tests/architecture/test_concurrency_guards.py`
（ast 只读源码，不 import 产品代码）；等级表与存量例外以该测试里的冻结表为唯一真源。

| 等级 | 锁 |
|---|---|
| 1 | `Api._credential_lock`（凭据锁，Lock） |
| 2 | `Api._phone_access_lock`（手机访问锁，Lock） |
| 3 | `PlanCoordinator._emit_lock`（发布锁，不可重入） |
| 4 | `Coordinator._lock`（协调锁，不可重入；`Api._lock` 和计划、取消、worker、时钟、关停用例引用同一把锁） |
| 5 | 各服务自己的 `_lock`：LoginRelayService、AutoReloginMonitor、PhoneAccessService、AdvancedComponentService、UpdateService、`signup_plan.PlanCoordinator` |
| 6 | 叶子锁：`PhoneAccessService._event_lock`、模块级 `_PHONE_LOG_LOCK` 与 `_LIFECYCLE_LOCK` |

发布锁排在协调锁之外：`PlanCoordinator._publish` 持它调 emit 端口，端口接到
`plan_admission.PlanEvents.emit`，它会取协调锁并经事件出口（`EventPublisher.emit`）碰服务锁与事件锁——
等级必须低于它们才不成环；协调器的发布（start、cancel_task、stop）与 `_set_state` 也因此
都在状态锁外发布，守卫另有一道「发布不许进协调器锁」的断言钉住这条边界。

三条规则：**①** 持等级 N 的锁只许再拿等级更高的锁——Api 与各服务类内部都适用（服务类里
经同类方法调用的取锁同样追进去）；**②** 持协调锁（等级 4）期间不调用可能回调协调器或等待
其他用例的服务。忙碌判定读取 `self._plan_manager.plan.published_status()`：它只读 `PlanCoordinator` 在锁外
发布的不可变状态缓存（`_status_cache`），不取任何锁。计划接纳还会经 `ClockService.ready` 读取
`BusinessClock.state()` 与 `bounds()`；这两个内存状态查询各自短暂持有业务时钟内部状态锁，
不执行网络校时，也不回调协调锁。网络采样、等待及快照发布不在该协调锁临界区进行；
**③** 服务持自己的锁时不调构造注入的端口，例外只有逐条核对过「不取跨层锁」的叶子端口白名单
与已核对取锁顺序的发布端口 emit（逐条理由见守卫测试注释）。组件装/删路径原有的
`_phone_access_lock` 重入已消除；存量有 2 处服务类内部 RLock 重入（`PlanCoordinator` 停止/取消路径持 `_lock` 调
`_set_state_locked`）。新锁必须先上等级表再用。

关停先在协调锁内置关闭屏障并快照计划和进程登记，再在锁外等待、停止计划和终止进程树；
后到的关停调用在锁外等待完成事件。计划的状态和代次由计划服务持有，活动缓存由列表服务持有；
这些状态在协调锁保护下读取或写入，协调器的忙碌判定只读计划已发布的无锁状态。

### 启动与单实例（GL01）

图形界面启动（`local/app.py` 的 `main`）先过单实例守卫（`infrastructure/desktop/single_instance.py`）。`--demo` 与 worker 子命令不经过它。
- 判定：Windows 用具名互斥量（名字只含产品标识）。拿到的是第一份；发现已存在的是第二份。
- 第一份在 `127.0.0.1` 的随机端口开一个只收「唤回」的监听，端口、进程号与随机口令写进数据目录下的 `instance.json`，口令不进日志。口令错、格式不对的请求一律不回应。
- 第二份读 `instance.json`、发出唤回后退出，不建时钟、不建 Api、不起窗口。唤回失败（文件缺失、连不上、超时、被拒）时弹出原生消息框「工具已经开着」再退出。
- 第一份收到唤回：还原并显示本窗口，再推 `second_open` 事件（见 UI_SPEC §5.2）。
- 守卫出错一律放行第一份（fail-open）；非 Windows 直接放行。窗口关闭后先停监听，收尾完成后再删 `instance.json`、放互斥量；进程崩溃时系统回收互斥量。
- worker 子进程（`grab.py`、`grab-worker.exe`）不经过守卫，不受影响。

### 进程、时钟、数据目录与站点地址（要点）

- **两种 worker 形态**：源码态是 `python local/grab.py <子命令>`，冻结态是打进资源根的 `grab-worker.exe`（onefile 打包，每次启动先解包）。两者都由 `worker_command()` 用同一份参数表拉起；要联网的事（check、list、grab、login、score、cancel、schedule）都不在界面进程里做。
- **worker 输出就是协议**：`list --json` 的 stdout 由 app 解析成 JSON；计划运行时的 `[retry]` 行由 `domain/worker/worker_lines` 与 `domain/signup/retry_rules` 解析；`score --json`、`schedule --json` 与 `cancel --json` 同样只有一行 JSON。往 `grab.py` 加打印之前，先查清这一路输出是谁在解析。
- **业务时钟**：业务时刻一律走 `business_clock`（公共 NTP 锚点加单调时钟，不读也不改系统时间），换算走 `time_contract`；界面进程经 `CAMPUS_CLOCK_SNAPSHOT` 与 `CAMPUS_CLOCK_OWNER` 把时钟快照交给 worker；时钟不可用时不能开始报名，登录与活动列表照常可用（决策 012）。
- **数据目录**：由 `runtime_paths` 决定——源码态在 `local/data/`，冻结态在 `%LOCALAPPDATA%\TianSoftActivityPreRegistration\data`，环境变量 `CAMPUS_DATA_DIR` 可以覆盖。登录态只经 `grab.save_session` 写入，它用进程内锁加跨进程文件锁。
- **站点地址**：由 `site_target`（本机版在 `local/infrastructure/school/site_target.py`，服务器版在 `server/scripts/lib/site_target.py`）按 `SCHOOL_ORIGIN` → `config.json` 的 `site.base` → 构建时生成的 `_site_build.py` → 占位地址 的顺序取，取到即止；落到占位地址时 `CONFIGURED=False`，所有学校动作直接拒绝。
- **前端入口**：过渡期最后两个脚本是 `boot-guard.js`（普通脚本，管后端事件排队重放与「界面没有加载完整」的兜底提示）与 `main.js`（模块入口，挂回过渡名单、执行原先 app.js 末尾的启动调用、置 `__modulesReady`、放出排队事件）；`legacy-globals.js` 负责把模块里的名字挂回 window，名单里每个名字没有普通脚本再用时必须删，全部迁完后连同该文件一起删。
- **手机页**：`local/ui/m/` 由 `infrastructure/phone/phone_http` 在 8765 端口提供。

### 网络与发布物下载（G1）

- **学校请求直连**：`local/grab.py` 的学校请求故意绕开系统代理（实测代理会把校内域名当外网转发，出现「浏览器能进、脚本 401」）；这一条写死，不开放配置。直连 opener、网关签名与 HTTP Date 粗校时实现在 `local/infrastructure/school/school_http.py`，`grab.py` 只在调用时注入端口作薄转发。
- **更新与组件下载只走 Release 资产直链**：`local/infrastructure/update/update_check.py` 读
  `releases/latest/download/manifest.json`（检查更新）与
  `releases/download/v<版本>/manifest.json`（已知版本下载组件），不再请求 `api.github.com`。
  未登录接口按出口 IP 限 60 次/小时，共享代理出口很容易打满并返回 403。已知版本的组件资产解析与错误分类在 `local/infrastructure/update/component_release.py`。
- **校验不减少**：两份清单都要求版本/标签与请求一致，资产地址必须是本仓库
  `releases/download/<tag>/<name>`；大小与 SHA-256 仍逐项核对。
- 代理设置项暂不提供：这些请求跟随系统代理与环境变量；遇到 PAC 或只在浏览器里开代理的环境，先按运行记录里的失败原因排查。

### 高级组件的资产、缓存、指针与锁（2026-11-12）

适用于冻结态的 `phone_control`（手机控制）与 `relogin_ocr`（验证码识别）。对外入口在
`local/infrastructure/components/component_packages.py`（内部按清单校验、存储锁与回收、旧版换位、分片资产与组提交、`cloudflared` 存储拆为同目录子模块），界面状态由 `infrastructure.components.advanced_features.feature_state` 整理。
下面的 `<数据目录>` 是运行时数据目录（见 `infrastructure/stores/runtime_paths.py`），不写具体路径。

**资产与组**

- 一个功能由几份 schema 2 **资产**拼成一个**组**：`phone_control` 是 runtime 加 cloudflared 工具，
  `relogin_ocr` 是 runtime 加 model。每份资产有 `artifact_id`、`asset_version`、`compatibility_id` 和
  `content_sha256`（绑定类型、协议、兼容标识和文件内容，不含主程序版本）。内容一致的资产可跨版本复用。
- 组内所有资产的 `compatibility_id` 必须相同，并且必须在客户端的 `SUPPORTED_COMPATIBILITY_IDS`
  里（现在只有发布侧写入的 `campus-activity-1`）。不在集合里时 `_split_group` 报 `artifact_incompatible`，
  `commit_artifact_group` 也拒绝切换，当前能用的那一组保持不动。发布侧换口径时，客户端要先发版认得新值。
- 完整单体 ZIP（旧格式）继续可用，作为拆分组不完整时的回退。选择顺序：组指针 → 固定目录里的资产 → 单体包。

**升级后的旧单体包**

- 旧格式单体包的 `manifest.json` 把 `version` 与 `app_version` 都写成配套的主程序版本，`validate_directory`
  因此要求它们等于当前版本。主程序一升级，装好的单体包就不再通过校验。
- 这种情况报 `component_outdated` 并附上已装版本，与文件损坏、哈希不符的 `component_invalid` 分开：
  前者换一份就恢复，后者要重新下载或查环境。拆分资产不绑主程序版本，升级后照常可用。
- 冻结态在窗口加载后，对**用户启用过且状态为 outdated** 的组件各自动更新一次（先验证码识别，
  再手机控制），一项落定后才开始下一项。源码态、演示模式、没启用过的组件都不动。
- 下载忙、失败或超时只写运行记录，不重试，界面停在「需要更新」等用户一键更新。
  自动更新不恢复手机访问，也不碰登录恢复里的账号密码。
- 导入旧版本单体 ZIP 仍直接拒绝（`incompatible_manifest`），不走自动更新这条路。

**目录布局**（都在 `<数据目录>/advanced/` 下）

| 位置 | 内容 |
|------|------|
| `<功能>/` | 单体包安装目录（legacy） |
| `assets/<资产>/` | 固定目录里的资产（`install_artifact` 直接装入） |
| `assets/.cache/<资产>/<摘要>` | 内容寻址缓存；摘要目录已被占用且校验不过时用 `<摘要>-<随机串>` |
| `assets/.groups/<功能>.json` | 组指针：列出本功能当前引用的缓存目录；`selection: legacy` 表示选了单体包 |
| `cloudflared/` | 用户自选并校验过的 cloudflared（版本、哈希写在 manifest） |
| `.stage-*`、`.backup-*`、`.transaction-<功能>.json` | 安装与换位的中间产物，崩溃后由持锁的读写入口回收或恢复 |
| `.diagnostics.log` | 回收、清理失败的诊断，只记名字和异常类型 |

**两个锁文件**（在 `<数据目录>/`，与 `advanced/` 同级，所以查询未安装的组件不会凭空建出 `advanced/`）

- `.advanced.lock`：事务锁，跨进程排他。状态查询、安装、缓存、组提交、移除都先拿它（最长等 30 秒），
  同线程内可重入。凡是会改动或回收目录的动作，只在持有它时进行。拿不到时抛 `PrefsLockTimeout`。
- `.advanced-phone-control.use.lock`：使用租约。Cloudflare 隧道从启动前核验到进程退出一直持有；
  安装、替换、移除手机控制组件先非阻塞地试它，被占用就返回 `component_in_use`，不等待。

**切换与回收**

- `commit_artifact_group` 在事务锁内：核验每份资产与依赖、跑 helper 探针（cloudflared 还要核版本）、
  原子替换指针，然后回收缓存。探针或写指针失败时旧指针与旧缓存都不动。
- 回收规则：同一功能下，缓存目录既不属于新组、也不属于切换前那一组，并且修改时间已超过
  `CACHE_RECLAIM_GRACE_S`（1 小时）的，删除。宽限期是为了不误删刚备好、还没提交的下一组。
  删不掉只写 `.diagnostics.log`，不影响已完成的切换；别的功能的缓存、`.stage-*` 不在这一步处理。
- 读者的完整性来自事务锁：另一个进程读到的要么是切换前的整组，要么是切换后的整组。
  `test_cross_process_reader_never_sees_a_half_switched_group` 用子进程反复读、本进程反复切换来守这一点。

**界面状态与探测缓存**

- `feature_state` 遇到事务锁超时不抛异常：有上一次成功的结果就返回它的副本并带 `busy=true`；一次都没成功过就返回
  `status=checking`、`error=""`、`busy=true`。缓存只存组件状态，启用开关按本次偏好重算，进程退出即丢。
- 组件状态行还带三个「这一次查询的事实」字段，只在发生时出现，前端按缺字段判断：等组件事务锁时给
  `lock_wait_s`（这一轮连续等锁的秒数，用单调时钟累计、读成功或读错即清零，改系统时间不能让它跳）与
  `check_timed_out`（连续等满 30 秒为真，阈值在 `domain/components/component_rules.py` 的 `COMPONENT_CHECK_TIMEOUT_S`）；
  读状态出错（PackageError、OSError、ValueError）时不冒异常，退回上一次成功的结果（一次都没成功过就按检查中，
  不误画成「没装」），并带 `read_error=true`。
- `stored_cloudflared` 的版本探测要起子进程，结果按（路径、大小、mtime_ns）缓存在进程内存；
  哈希仍每次核对。调用方自带的 `probe` 不进缓存。

### 报名链路（决策 015）

- **模块分工与调用时端口装配**：`grab.py` 作为 CLI/worker 入口与端口装配薄壳，报名主流程分在 `local/application/signup/` 的六个模块——`signup_run.py`（入口 `run_signup`、准备阶段与外层异常映射）、`signup_outcome.py`（唯一 `kind=done` 终态、各停止原因结论与通知、退出码与收口辅助）、`signup_ledger.py`（同一调度账本、回包分类下结论、页面与直发事件结算、在途同步与扩窗重建预算）、`signup_direct.py`（直发路径选择、单向退回点击、重取密钥、现算签名发一笔与开放前预检）、`signup_browser.py`（开页、dry-run、已报名前置核对、等待开放、监听注册与解除、主调度循环与点击兜底、关浏览器）、`signup_finalize.py`（发射闸门、短事件泵、1 秒尾窗与成功粘性的统一有界收尾、单次最终核对与异常退路），以及配套的 `signup_policy.py`（提交节奏状态机 `BurstPolicy`、13 个节奏常量与 `wait_before_next_submit`）、`signup_target.py`（活动候选筛选、按序号或名称选取与已开放场次时刻替换），其余子命令（时钟/检查/取消/运行时）编排在 `application/worker/` 的 `worker_clock.py`、`worker_auth.py`、`worker_cancel.py`、`worker_runtime.py`；端口在每次调用时从 `grab` 模块当前全局取出，因此测试替换 `grab.X` 仍生效。
- **直发为主、点击兜底**：开抢前调 `runtime/profile` 取运行时密钥（`fetch_runtime_key`），
  经 `parse_runtime_key` 校验形状后交给 `build_signup_hash` 现算签名；只有三种情况退回点击
  ——取不到密钥、重取后仍「版本不兼容」、同一条未识别回包连续 3 次。每场写
  「报名路径：直发 / 点击（原因）」并发出 `kind=path` 事件。
- **回包分类**：`local/domain/signup/signup_reply.py` 的 `classify_signup_reply` 把 `code` 与 `message`
  关键短语归一成一种 kind；日志记学校完整原文，界面只看 `stop_reason_label` 给出的短结论。
- **终态核对**：每场结束都用 `getJoinInfo` 查一次，单独 3 秒预算（`FINAL_CHECK_S`）；
  原预算用完、报名截止之后也查，核对失败不重发。
- **登录失效先复查**：只读检查收到一次 4001 时，隔 `LOGIN_RECHECK_S`（1.5 秒）复查，
  两次都是 4001 才算失效；提交中确认失效后停发、等在途落定，再复查决定继续或收口。
- **登录失效后交接**：worker 用 `--relogin-wait`（45 秒）等界面换上新登录态；
  期间发 `kind=login_wait`，换到新 token 且复查有效后发 `kind=login_resumed`，
  重取运行时密钥继续；等待不计提交次数。
- **登录态单一写入口**：`grab.py` 的 `save_session` 用进程内锁 + `session.json.lock`
  跨进程锁；命令行登录、手机重登中继、`storage_state.json` 双文件事务都走它（命令行登录与中继登录的编排在 `application/worker/` 的 `worker_login.py`）。
- **日志**：`log_event` 每行带北京时间、级别、来源、活动 ID、事件名；`grab.log`
  超过 5 MB 轮转成 `grab.log.1…5`；界面进程的自动登录事件也追加到同一份日志（`worker_log.append_event_line`：只拿同一把 grab.log.lock、不轮转）。文件锁、轮转、降级输出与追加写入实现在 `local/infrastructure/worker/worker_log.py`，`grab.py` 经调用时转发注入路径、上限与业务时钟。

### 计划运行中追加场次与防睡眠（第一批，决策 019）

- **追加场次**：`PlanCoordinator.add_tasks(specs)` 在计划还在跑的时候整批接纳（已停止、已收尾、编号重复一律拒绝）。调度循环每轮重取还没启动的场次，按准备时刻取最早的一批启动，所以运行中追加的更早场次能插到前面；只有「没有未启动场次」且「已启动线程都已结束」才收尾，收尾判断与追加检查在同一把锁里，收尾之后追加一律拒绝。追加的立即报名场次以追加时刻为准备时刻，其余场次照原准备时刻规则；计划快照、`next_prepare_epoch`、汇总与 `plan_done` 都自然包含追加场次。
- **追加校验与策略**：`domain.plan.plan_rules.append_check` 只报告与要追加的活动有关的重复、时间冲突与错误（计划里原有场次自身的问题不算追加失败）；`application.plan.plan_append.append_to_running_plan` 依次过条款门、运行中计划、关闭、北京时间、登录、归一化与截止，再用计划快照第一场冻结的 `retry_for_s` / `max_attempts` / `headed` 造 `TaskSpec`，编号接着现有场次数。追加用例 `plan_append` 只经 `PlanAdmission` 的公开方法取端口、活动与运行中计划，持锁只读引用，状态与端口在锁外调用；冲突时的占位注释在 `domain.plan.plan_rules`。本能力供决策 019 的自动加入规则在后端调用；界面上暂时没有手动追加入口（第二批）。
- **防睡眠**：`infrastructure.desktop.keep_awake.KeepAwake` 按 reason 声明「系统需要保持运行」，只阻止空闲自动睡眠、不要求屏幕常亮；声明与撤销都由同一个守护线程执行（`SetThreadExecutionState` 跟调用线程走），非 Windows 或调用失败只记 `last_error`。计划开始成功后申请 `plan`，本计划第一次收尾时撤销；演示模式与开始失败不申请。自动加入的 `auto_join` reason 在第二批接上。

### 登录失效与静默自动登录（2026-11-11）

- **一处判据**：`app.Api._silent_relogin_ready()` 回答「电脑能不能自己把登录补回来」——条款已同意、
  `relogin_ocr` 已装、有保存的账号或这次手输的账号、密码没被学校拒绝过。能否**此刻**发起由
  `_auto_relogin_eligible()` 在它之上再排除检查/拉列表/取消/关窗这类瞬时忙碌；`_relogin_wait_s()`
  （worker 拿 `--relogin-wait` 等多久）也取同一个能力判据。
- **确认失效就发起**：`_do_check` 判出 `expired` 且判据为真时，check 载荷带 `recovering=true`、
  `recover_block=""`，并调 `AutoReloginMonitor.request_recover()` 把等待清零，不再等调度线程下一拍。
- **失败一次就把提醒还回来**：`_silent_relogin_state()` 在「已经失败过」或「这一场已转人工」时给
  `recovering=false`（`recover_block` 为 `retry_pending` / `handoff`），界面恢复「登录已失效」；
  后台仍按 60/120/300/900 秒退避重试。
- **自动登录统一状态**：后端用 `auto_state` 表达 `idle`、`running`、`handoff`、`backoff`、`blocked`、`manual` 六态，判定顺序先看用户自己正在进行的中继，再看电脑发起的转人工或进行中，随后区分有效、不可自动登录、退避与可继续发起；`auto_block` 只在 `blocked` 时给出原因，`auto_retry_in_s` 只在 `backoff` 时给出剩余秒数。`check` 与 `bootstrap.login` 都带这三个字段，`login_auto` 事件只在三字段状态变化时推送。前端只认 `auto_state`，`S.autoLogin` 只是 `auto_state=running` 的镜像。调度器锁内只复制自身字段，中继快照和能力判据在锁外读取，避免外部回调重入造成死锁。转人工只在电脑发起的那一场还在进行时成立，那一场结束后按退避或进行中判定。
- **瞬时忙碌不算失败**：调度线程在资格判据处就跳过；若资格判过之后才撞上忙碌（并发窗口），
  `_begin_auto_relogin` 回 `error=busy`，监视器记 `deferred`，不累加失败次数、不进 60 秒退避，下一拍重试。
- **转人工**：中继在 `_MANUAL_RELOGIN_AFTER`（3 次）或识别结果不合规时把 `mode` 切成 `manual` 并置
  `handoff`；`public_state` 带出 `handoff`，界面据此收掉「自动登录中」，点「重新登录」接上同一场输验证码。
- **界面分流**：所有登录入口走 `loginEntry()`——`expired` 或 `handoff` 进重新登录对话框（保存过账号
  直接到验证码步，不再走确认步），从没登录过才进登录表单。
- **日志**：`login_expired_detected{silent,reason}`、`auto_relogin_deferred{cause}`、
  `auto_relogin_started`、`auto_relogin_ocr_attempt{attempt,result}`、`auto_relogin_handoff{attempts}`、
  `auto_relogin_failed{reason,failures}`、`auto_relogin_backoff{retry_in_s}`、`auto_relogin_ok{elapsed_s}`、
  `relogin_manual_started{case,origin}`、`relogin_manual_result{state,safe_error}`；只记次数与安全错误码，
  不记账号、密码、验证码。

### 取消报名与列表筛选（决策 016）

- **列表筛选（R1）**：`local/grab.py` 的 `keep_in_list(act, now)`。原有的 `still_relevant` 为真，或者活动已报名、`act_end` 能解析且不早于业务北京时间，这两种情况都留在列表里。已报名但 `act_end` 缺失或解析不了的，仍按原规则筛掉。补回后，界面的冲突判断和计划冲突基线都能看到这些已报名活动。
- **列表筛选的时间来源（2026-11-09，决策 012 修订）**：业务时钟可用时仍用北京时间筛选与排序。时钟不可用时，`cmd_list` 用本次列表回包的 HTTP `Date` 头（只取最近一页、每轮列表前清空，解析要求带时区）作为筛选与排序时刻，**状态仍显示「待确认」**；`Date` 只服务列表筛选，不进报名开放判定、计划启动或倒计时。没有 `Date` 或解析失败时退回旧行为：保留全部、详情全补。判定的筛选时间来源写进 `[timing] list` 行的 `filter_time_source`（`clock` / `school_date` / `none`）。`--all` 不受影响。
- **界面等时钟（L1，2026-11-09）**：`app.Api` 拉列表前最多等约 8 秒北京时间（`LIST_CLOCK_WAIT_S`，0.25 秒轮询，关闭中立即退出），期间向界面发一次「北京时间校准中，稍后加载活动」。等不到也照常拉列表，由上面的 `Date` 兜底；列表用时行同时给等待秒数与筛选时间来源。
- **详情映射（R2）**：`parse_attendance_detail` 追加 `cancel_allowed`（`qxbm`：1 为真、0 为假、缺失为 null）和 `can_sign`（`sfkybm`，同样三态，只映射不展示）。`list --json` 每行输出这两个键。
- **取消子命令（X2）**：`python local/grab.py cancel --id <id> --json`，由 `cmd_cancel` 调 `run_cancel`（编排在 `application/worker/` 的 `worker_cancel.py`）。stdout 恰好一行 JSON，日志走 stderr；退出码为 0 仅表示 `cancelled`，其余为 2。
  - 流程：登录（只有学校明确说失效才报 `login_expired`）→ 北京时间可用 → 是否已报名（三态，只有真才往下走）→ 详情 `qxbm` 为 1 且业务北京时间在 `[报名开始, 报名截止]` 内 → 调 `GET /dr/api/rjyHdCyr/cancel/<id>` 一次，不重试 → 用 `getJoinInfo` 复查。
  - 前置不满足或查不到时不调取消接口，结果为 `precheck_failed` 并带原因。
- **界面进程（X1、X3、X4）**：`app.Api.cancel_signup(activity_id)`。先过条款门，id 必须在当前列表缓存里且为已报名；与计划、刷新、登录、另一场取消互斥（`_cancelling` 并入忙碌判定）。成功后发一次 `activities` 事件刷新列表。
- **手机端不做取消**：`phone_rules.ACTION_PARAMS` 不含 `cancel_signup`，手机页不得调用。
- 结果句与清洗规则在 `local/domain/signup/cancel_rules.py`，worker 与界面进程共用一份，学校原话只回给界面、不写运行记录。

### 按规则自动加入（决策 019，2026-11-29）

- **规则纯函数**：`local/domain/plan/auto_join_rules.py` 负责设置归一化、前提缺项、逐场判断（选中 / 只提醒 / 留到下一轮）、重新核对已选与进计划时机；不做 IO、不读时钟。
- **记录文件**：`local/infrastructure/stores/auto_join_store.py` 在数据目录写 `auto_join.json`，只存见过的活动编号、规则已选（含开放时刻）、撤掉过的编号与每天选中场数；原子写，读坏回落空记录。
- **服务**：`local/application/plan/auto_join.py` 的 `AutoJoinService` 用注入的端口与等待，按需起一条守护线程：处理活动列表、在开放前 10 分钟把规则已选放进计划（有计划在跑就追加，没有就新开规则计划；开关关着时已选不进计划，提交前复核开关与仍在已选里的场次），并做后端计时刷新（仍以 10 分钟为界，不为自动加入加快）。开关打开时占用防睡眠的 `auto_join` reason，关闭或退出时释放。拆成外观 `auto_join.py` 与五个协作模块：`auto_join_context`（共享内存、锁与端口、学校时间文本）、`auto_join_select`（列表核对与筛选）、`auto_join_enter`（到点进计划与补登录）、`auto_join_notify`（通知投递）、`auto_join_schedule`（后台线程与刷新）；全部共用一把状态锁，落盘另有一把保存锁，顺序固定先保存锁后状态锁，持有状态锁期间不调端口、不做 IO、不发事件。
- **占位与冲突**：规则已选在开始计划与手动追加时同样占住举办时段；规则自己进计划时排除自身。撞时间时电脑端由用户选报哪场，手机开始与手动追加由后端拒绝并说明。
- **通知去向**：每条通知发一次 `auto_join` 事件、写一行运行记录、窗口隐藏时发托盘；配了飞书提醒地址才发到飞书（后台线程，不在调用线程）。通知文字只在内存保留最近 20 条。
- **修改计划暂停**：进入「修改计划」时调 `auto_join_editing(true)`，结束后解除；暂停期间不选新活动，最晚等到开放前 3 分钟进计划。
- **界面接线**：`local/app.py` 暴露 `auto_join_state`、`set_auto_join`、`auto_join_editing`、`auto_join_unpick`、`append_to_plan`；手机快照多一个 `auto_join` 键，动作白名单含 `auto_join_unpick`。

### 我的二课（决策 020，2026-11-29）

- **只读四个接口**：`/dr/api/upms/term/select/list`（学期）、`/dr/api/rjySjcj/detail`（本学期成绩单）、`/dr/api/rjySjcj/listScoreSituation`（加减分明细）、`/dr/api/rjyHdCyr/listMyActivity`（我的活动，按 `rdzt=0` 取待认定、再取全部两趟）。四个都只读，不写学校任何状态。
- **worker 子命令**：`python local/grab.py score --json [--term 学期]`，stdout 恒为一行 JSON（成功 `{ok:true, terms, term, report, items, activities}`，失败 `{ok:false, error, text}`），日志与耗时走 stderr，退出码 0 / 2；编排在 `local/application/worker/worker_score.py`，接口映射在 `local/infrastructure/school/score_queries.py`。
- **学号只作请求参数**：学号从本机登录态读出后直接放进成绩单请求体，不写日志、不进 stdout/stderr、不进桥接返回值与事件；姓名、班级、学院等字段在映射时丢掉。
- **结果不落盘**：规范化在 `local/domain/score/score_rules.py`，成绩、明细与活动得分只留在界面进程内存和这一屏上，不写文件、不进手机快照、不进飞书。
- **同步桥接**：`app.Api.second_classroom(term="")` 经 `ScoreService` 起一次性 worker 并阻塞到结果返回（与 `cancel_signup` 同类）；界面打开抽屉即查询，登录失效、连不上学校、学期列表为空分别给人话，分数不回显到运行记录。
- **学校要求与我的目标**：学校及格线、八类最低分和我的目标都由用户按学期自己填，存 `ui.json` 的 `score_goals`（`by_term` 按学期键分开；当前学期没填过学校要求时带入最近一个填过的学期，只用于显示与计算，保存只写当前学期）；只在界面里算「还差几分」与画刻度，不参与任何学校判断。

### 登录后自动启动与后台启动（决策 021，2026-11-30）

- **启动项**：`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 下的值 `CampusActivityWatch`，内容固定是「带引号的完整程序路径 + 空格 + `--background`」。开关默认关，打开时写、关掉时删；`local/build/build_installer.py` 的 `usPostUninstall` 只删这一个值，静默卸载同样删（不动整个 Run 键）。
- **三种形态**：源码态（非冻结）开关禁用，状态 `unsupported`；冻结且程序在 `versions/<版本>/` 里跑是安装版，启动项指向 `current.json` 里的当前版本，指错就静默改成当前这份（`rewrite`）、指向的版本已经不是当前那份就显示「启动项指向的程序不在了」（`moved`）并给「改成现在这个」；冻结但不在版本目录里是独立 EXE，启动项指向它自己，被挪走后只提示、不自动改写。判定在 `local/domain/desktop/autostart_rules.py`，注册表读写在 `local/infrastructure/desktop/autostart_entry.py`（winreg 只在 Windows 上延迟导入）。
- **启动顺序**（`local/composition/startup_background.py`）：`main()` 建完窗口、挂好第二次启动监听后调 `bootstrap`。它是后台启动且条款已同意时先藏窗（`window.hide()` 同时把桌面窗口状态置隐藏）；安装版发现启动项指向的不是当前版本，就用分离进程转交 `versions/<当前版本>/<程序名> --background` 后自己退出；然后核对并修正启动项；最后记一条「本次启动要清掉的记录」并在 `atexit` 里清掉没跑完的计划记录。第二份实例若带 `--background`，在 `main()` 的单实例分支里安静退出，不再唤回第一份（`second_instance`）。
- **`--background` 与 `--demo` 同时给以演示为准**（演示模式不藏窗、不做学校动作）；条款没同意时不藏窗、也一律显示窗口。
- **没跑完的计划记录**：计划运行中每次 `plan` 事件把「还没到开放时间、也不是终态」的场次（`id`、名称、开放时刻，最多 20 场）原子写进数据目录的 `plan_unfinished.json`；计划结束（`plan_done`）或工具正常退出时清掉。进程崩溃或断电时文件留着，下次后台启动在窗口藏起来之后再提醒：托盘通知一条，配了飞书再发一条（同一轮只提醒一次，`notified` 记在文件里）。记录里的场次到点后不再提醒，正常关闭（`close_quality` 为 `clean`）不提醒。编排在 `local/application/desktop/autostart_service.py`，规则在 `local/domain/plan/unfinished_plan.py`。
- **客户端桥接**：`autostart_state`、`set_autostart`、`fix_autostart_entry`、`unfinished_plan_notice`、`dismiss_unfinished_plan` 都经 `ApiFacade` 薄转发到 `AutostartService`（见 UI_SPEC §5.1、§5.26）；偏好键 `autostart` 存 `ui.json`（`{enabled, confirmed_at}`）。

## 发版与更新

- 版本号的真源是根目录的 `VERSION`。
- `tools/release/release.py --prepare` 构建冻结 EXE 与版本目录：独立 EXE 与四成员 ZIP 来自同一份 EXE，安装版装版本目录，默认产增量与拆分组件。
- `--publish` 要求三件事：在干净的 main 上、逐项核验资产、人工确认。
- `--prepare` 与 `--publish` 动手前先跑发版守卫 `tools/release/release_guards.py`，任何一步不过就不构建、不发布；命令行上没有跳过守卫的开关。
- 升级演练用 `tools/release/rehearse_upgrade.py`，用法见 `docs/DEVELOPMENT.md` 的「发版与落地页命令」。
