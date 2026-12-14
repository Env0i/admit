# 开发与协作细则

本文承接 `AGENTS.md` 下沉的细节：计划协议、收工净化、测试细则、前端模块分层细则与发版命令。
规则以 `AGENTS.md` 为准，这里只写怎么做。

## 计划协议

多步骤任务先写计划：计划放 `.claude/plans/`，执行结果放 `.claude/results/`。`.claude/` 已被 gitignore，不入库。

执行器用的脚本在共享桥接目录的 `plan-protocol/scripts/`，说明见同目录的 `plan-protocol/README.md`。四个子命令：

- `plan_run.py start <plan.yaml>`：跑门禁、记基线、写守卫，一条命令。
- `plan_run.py task <任务 id>`：把守卫收窄到当前任务。
- `plan_run.py verify <任务 id>`：按计划里的 verify 执行检查并写报告。
- `plan_run.py finish --result <result.yaml>`：出审计、校验 result、通过后关闭守卫。

门禁需要 PyYAML。本机 Python 3.12（3.12.9）已带 6.0.3，不用另装。

## 收工净化

`.claude/` 下的计划、结果和交接记录对共享工作区可见，收工前提醒提交端净化。脚本是共享桥接目录里的 `scrub-share.ps1`，写法随 PowerShell 版本不同，两种环境不通用：

- PowerShell 7：`pwsh -NoProfile -File <bridge 目录>/scrub-share.ps1 -Repo <当前项目路径>`
- PowerShell 5.1：不能 `-File` 直跑。它按 ANSI 解码无 BOM 的脚本，中文串里的 `}` 会被吞掉，报「Try 语句缺少 Catch 或 Finally」，改用加载器：

  ```powershell
  $B = '<bridge 目录>'
  $T = [IO.File]::ReadAllText("$B\scrub-share.ps1", [Text.Encoding]::UTF8) -replace '(?m)(param\([^)]*\)\r?\n)', ('$1' + "`$PSScriptRoot = '$B'`r`n")
  & ([scriptblock]::Create($T)) -Repo '<当前项目路径>'
  ```

  不写 `-Repo` 就用当前目录；第二行补的是 `$PSScriptRoot`，它在 scriptblock 里是空串，缺了会在 `Split-Path` 上报空路径。

交接用 `git bundle create ../handover.bundle --all`。

## 端口表的类型

服务的端口表用 `TypedDict` 声明（自动加入是 `AutoJoinPorts`，计划准入是 `PlanAdmissionPorts`，条款授权是 `TermsPorts`，登录检查是 `LoginRecoveryPorts`，重登入口是 `ReloginEntryPorts`，取消报名是 `SignupCancellationPorts`，worker 监督是 `WorkerServicePorts`，活动列表是 `ActivityListPorts`，组件操作的三张子表是 `ComponentPhonePorts`、`ComponentLoginPorts`、`ComponentPackagePorts`，手机通道控制是 `PhoneControllerPorts`，自动启动是 `AutostartPorts`，诊断包是 `DiagnosticPorts`，关停收尾是 `DesktopLifecyclePorts`，业务时钟是 `ClockServicePorts`，窗口外壳是 `DesktopWindowPorts`，成绩查询是 `ScorePorts`），组合根把端口表字面量先赋给带类型的局部变量（或由带返回注解的辅助函数返回）再传给构造函数；`local/composition/` 下八个 `wiring_*.py` 因此都在 mypy 范围内，`wiring_plan.py` 按严格档，其余按默认档（只查带注解的函数）；`deps.py`、`api_facade.py` 与 `app.py` 也在范围内，接线函数的 `api` 都标了 `deps.py` 里的视图，所以 `api.<名字>` 与 `api._服务.方法()` 的名字和参数都由 mypy 查。`application/desktop` 也按 `check_untyped_defs` 纳管，服务一侧取错键或调用参数个数不对同样会报。服务按 `get` 取的可缺省端口写成「必填基类加 `total=False` 子类」两段（如 `ActivityListPorts` 的 `after_list`）。新增或改名端口要同时改 `TypedDict` 和接线，少一处、多一个键或 lambda 形状不对，mypy 都会报错。带关键字参数或默认参数的端口用带 `__call__` 的 `Protocol`，按位置传的参数用 `/` 限定；例外是接线里的 lambda 带 `**kwargs` 时，mypy 认不出它满足带 `/` 的签名，这种端口不加 `/`，参数名与 lambda 保持一致（如 `SpawnPort`）。

组合根经 `api` 引用 Api 时，`local/tests/architecture/test_layer_boundaries.py` 的 `CompositionWiringNameTests` 静态核对 `api.<名字>`、`setattr`/`getattr`/`hasattr`/`delattr` 的字符串名字都是 Api 的成员（成员来自 Api、门面基类 `ApiFacade` 与服务声明基类 `ApiServices` 的类体和 self 赋值），以及直接调用 Api 方法的参数个数与关键字名；它不查类型，类型与 `api._服务.方法` 这一层由 mypy 按 `deps.py` 的视图查，端口表的形状仍靠 `TypedDict`。端口表改成先赋给局部变量或由辅助函数返回时，锁图守卫（`test_concurrency_guards.py` 的 `_resolve_port_table`）会还原它；换成别的写法时要同时教会它，否则端口锁追踪会静默变成空集，`ScannerSelfTests` 里有一道用例逐组核对。

## 测试细则

### 事件出口

- 要收 `Api` 发出的事件，在构造时传 `Api(..., emit=收法)`：各服务的接线在构造时就拿走了事件出口，构造完再改 `api._emit` 不会生效。用例中途要换收法，就传 `fixtures/api_threads.py` 的 `PortSpy`，再改它的 `target`。
- 运行日志出口同理：要静音或收日志，在构造时传 `Api(..., log_event=收法)`；只想换落盘位置，照旧按 `app.LOG_FILE` 打补丁。
- 条款门禁也在构造时传：要放行或模拟没同意，传 `Api(..., terms_gate=替身)`，替身返回 None 即放行。接线目前仍经 lambda 晚绑定取门禁，构造后再改 `api._terms_gate` 暂时还会生效，但以后接线会改成直接拿，测试不要依赖。用例中途要换就传 `PortSpy`；要先走真实门禁，构造后把它的 `target` 设成 `api._terms.gate`。生产只有 `main()` 构造 Api，不传这个参数。
- 业务时钟也在构造时传：`Api(clock=...)`。用例要钉住当前时刻或切换可用与否，用 `fixtures/business_clock.py` 的 `OverridableClock` 包住原时钟再传进去，中途用 `clock.set(...)` 或 `with clock.override(...)` 改；不要再给 `api._clock_now`、`api._clock_ready` 打补丁。演示模式下业务时钟服务不读时钟，这时要钉时刻只能替换 `app.school_time_text`。
- 起一次性 worker 的出口同理：传 `Api(..., run_worker=替身)`，替身收 `(args, timeout)`、返回 worker 回包字典；不传就是真实的 `WorkerService.run`。不要再给 `api._run` 或 `app.Api._run` 打补丁。用例中途要换回包就传 `PortSpy`；要先走真实出口，构造后把它的 `target` 设成 `api._worker_service.run`。
- 窗口对象、托盘和 hidden、minimized、close_approved 三个标志只在 `api._desktop_window` 上，Api 不再代理 `_window` 等旧字段名，测试直接读写这个服务；托盘建不建得起来看 `app.make_tray_icon` 返回的托盘图标 `start()` 的结果，要模拟就替换这个工厂。
- 忙碌位（closing、cancelling、checking、listing、advanced_busy）、worker 进程与进程登记表只在协调对象 `api._coord` 上，测试直接读写它，不要再用 `api._closing`、`api._plan_procs` 这类旧名，Api 上已没有这些代理。
- 活动缓存、列表在途请求 ID 与最近一次结果、电脑侧拉列表失败与成功时刻只在 `api._activity_list` 上（`activities`、`request_id`、`last`、`pc_list_error`、`pc_list_ok_at`），Api 不再代理 `_activities` 等旧名。
- 当前计划、最近一份终态快照与开始请求登记只在 `api._plan_manager` 上（`plan`、`last_plan`、`start_requests`、`start_order` 等），测试、接线与 Api 自己的方法都直接读写它；锁图守卫把 `self._plan_manager.plan.<方法>()` 按 PlanCoordinator 解析，「持协调锁只许调 `published_status`」照旧冻结。
- 登录检查的结论、在途请求 ID 与最近一次结果、去重补查标记、登录失效推送标记、中继进程树等只在 `api._login_recovery` 上（`last_check`、`check_request_id`、`check_last`、`check_again` 等，去掉旧名的下划线），Api 不再代理 `_last_check` 等旧名；上一次登录由谁完成也在它上面（`last_login_origin`）。
- 手机通道、隧道退出提示与「正在启动」标记只在 `api._phone_controller` 上（`channel`、`exit_notice`、`starting`），Api 不再代理 `_phone_channel` 等旧名，也不再有 `_init_runtime_fields`。
- 业务时钟对象只在 `api._clock_service` 上（`clock`、`syncing`、`monitor_started`），Api 不再代理 `_clock` 等旧名；取当前时刻仍走 `api._clock_now()`。
- 手动登录与单场报名在 `api._school_actions`（`application/worker/school_actions.py`）里：先判演示与条款门禁再起 worker，登录在协调锁内经 `Coordinator.plan_active_locked` 读计划状态；Api 的 `login`、`grab` 只剩一行转发。
- 取消单场、停止计划、追加场次、启动快照与开始成功后结束自动加入编辑暂停在 `api._plan_control`（`application/plan/plan_control.py`）里；它持协调锁只读 `PlanAdmission.plan` 与协调对象的忙碌位，测试要换计划照旧设 `api._plan_manager.plan`。
- bootstrap 载荷由 `api._desktop_bootstrap`（`application/desktop/desktop_bootstrap.py`）拼装，字段来源都经端口取，测试对 `app.X` 打补丁照旧生效；「停止」按钮走 `WorkerService.stop_current`，有计划时经端口转 `PlanControl.stop_current`。
- 更新的检查、下载、启动安装走 `api._update_actions`（`application/desktop/update_actions.py`），测试要直接跑线程任务就调它的 `run_check`、`run_download`；打开数据目录与飞书设置归 `DesktopWindow`，前端握手留痕归 `DesktopBootstrap.front_ready`，关停时清「没跑完」记录是 `DesktopLifecycle` 的 `clear_unfinished` 端口。
- 接线要用 Api 上一个视图里还没有的服务或方法，先在 `composition/deps.py` 对应的视图里加一行；新服务的类型同时写进 `ApiServices`。视图没列的名字 mypy 会报错，这是有意的：每个接线文件依赖什么要能一眼看出来。
- 新服务在 `Api.__init__` 里写 `self._x = _wiring_m.build_x(self, _APP)`，锁图守卫按这一行找装配函数，不要再加 `_make_*` 工厂；接线端口和门面调服务直接写 `api._服务.方法()`，不再给 Api 加只转一行的私有方法。
- `composition/wiring_*.py` 只经 `ns` 取两类名字：测试会按 `app.X` 换掉的，和 `app.py` 自己定义的常量、函数；其余模块与函数直接导入。新测试要补丁 `app.X` 之前先确认接线经 `ns` 取它，否则补丁不生效；测试拿假 `ns` 直接调的函数（`startup_background` 整个文件、`notify_login_expired`、`build_terms_service`）整段仍经 `ns`。直接导入、但还没纳入类型检查的模块记在 `pyproject.toml` 的 `follow_imports = "silent"` 名单里，纳管一个删一个。

### 界面测试

- 契约测试：按 `index.html` 的加载顺序把脚本拼起来（`read_ui_scripts()`，不含 led.js），在拼接结果上做文本断言。过渡期模块与普通脚本并存（ESM 地基批）：清单是普通脚本在前、模块入口的引用图随后（被引用的在前），拼接时模块去掉 import 语句与 export 关键字后排在后面。
- 行为测试：用 node 沙箱按同一顺序回放（沙箱里是同一口径的另一份清单实现）。本机没有 node 时会跳过，跳过要如实报告。
- 界面契约测试按功能分在 `local/tests/screens/test_ui_contracts.py`，公共的读取函数和 node 沙箱在 `local/tests/fixtures/ui_harness.py`。
- 新测试文件先把测试目录放进 `sys.path` 再 import fixtures，文件尾带 `unittest.main()` 入口。

### 脚本式的 server 测试

`server/tests/` 里的 `test_dedup.py`、`test_endpoints.py`、`test_notify.py` 没有 `test_` 函数，pytest 收集不到。其中 `test_dedup.py` 会临时改写 `server/data/state.json`，不要跑。

### 临时目录

一律放在 `tempfile.gettempdir()` 下面；server 测试也可以用环境变量 `CAMPUS_TEST_ROOT` 指定。夹具里出现占位符字面量就是缺陷，改成 `tempfile.gettempdir()` 不算「改测试路径凑绿」（用户 2026-11-06 定）。

## 前端模块分层细则

迁成模块的文件放在 `local/ui/features/<功能>/` 下（十个功能目录：login、components、phone-access、plan、list、clock、terms、update、shell、score），公共件在 `local/ui/shared/`；模块按文件名认层——`state.js` 或 `state-` 开头是状态层，`view.js` 或 `view-` 开头是视图层，`actions.js` 或 `actions-` 开头是编排层，`shared/` 下是公共层。

模块的层规则：公共层只引公共层；状态层只引公共层和状态层；视图层可引公共层、状态层、视图层；编排层、入口 `main.js` 和过渡名单 `legacy-globals.js` 不限。跨功能引用允许，受同一条层规则约束。

存量例外记在 `tools/code_shape/ui_layer_allow.json`；模块的层规则由 `tools/code_shape/ui_modules.mjs` 守着（见 `tools/code_shape/README.md`）。

`S.autoJoin` 只由 `local/ui/features/plan/state-auto-join.js` 写：后端推来的状态经 `applyAutoJoinState` 合并；界面侧的在途、提问与跳过原因经 `setAutoJoinUi`（只认名单里的五个键）；规则顶掉勾选的记录与横幅已读各有一个函数；别的模块只读。`local/tests/architecture/test_ui_layers.py` 按源码扫描直接赋值、自增、数组与 Map 的改写方法、`delete` 与 `Object.assign` 守着这条；借局部变量别名再写管不到，评审时要看。新加界面侧字段要同时加进 `mergeAutoJoinState` 与 `setAutoJoinUi` 的键名单，否则一次后端推送就会冲掉。

## 发版与落地页命令

落地页：组装到 `dist/site/` 并本机预览。

```bash
py -3.12 tools/site/build_site.py
py -3.12 -m http.server 8792 --bind 127.0.0.1 --directory dist/site
```

发版：不带参数时只读检查；`--prepare` 只在本地构建，不打 tag、不上传；`--publish` 是对外发布，必须用户授权；拉取历史增量基线需联网，执行前须用户授权。

```bash
python tools/release/release.py --fetch-base <上一版本号>
python tools/release/release.py --prepare
# 构建环境须有 SCHOOL_ORIGIN；课表服务地址可选，用 TIMETABLE_URL 注入（缺了只提示，课表显示未配置）
```

发布前升级演练（publish 之前）：对「上一已发布版本客户端 + 本次增量包」与「当前代码 + 本次构建两次之间的增量」各跑一次（用户名长度 20）；前者允许按预算失败但要把判定与最长路径写进发版记录，后者必须通过。脚本量实际触碰到的最长路径，不依赖系统报错。用法与参数见 `tools/release/rehearse_upgrade.py --help`。

```bash
python tools/release/rehearse_upgrade.py --client-ref v<上一版本号> --base-dir dist/delta-bases/<上一版本号>/onedir --base-version <上一版本号> --delta <增量 zip> --target-dir <本次构建的版本目录> --target-version <本次版本号> --username-length 20
```
