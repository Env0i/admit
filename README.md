<p align="center">
<img src="docs/images/readme-hero.svg" width="100%" alt="Admit：点阵屏倒数到报名开放，计划里的三场依次报名成功">
</p>

<p align="center">
Admit（原名校园活动预报名工具）是给专升本学生用的 Windows 小工具，名字取自门票上的 ADMIT ONE——报上了就是拿到一张票。<br>
把想报的二课活动排进报名计划，到学校开放报名的那一秒替你提交；勾之前能看出撞不撞课，平时帮你看清这学期的二课分还差多少。
</p>

<p align="center">
<a href="https://github.com/Env0i/admit/releases/latest"><img src="https://img.shields.io/github/v/release/Env0i/admit?label=%E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC&color=ffb020&labelColor=121513&style=flat-square" alt="最新版本"></a>
<a href="https://github.com/Env0i/admit/releases"><img src="https://img.shields.io/github/downloads/Env0i/admit/total?label=%E4%B8%8B%E8%BD%BD&color=2c332e&labelColor=121513&style=flat-square" alt="下载次数"></a>
<img src="https://img.shields.io/badge/Windows-10%20%2F%2011-2c332e?labelColor=121513&style=flat-square&logo=windows&logoColor=white" alt="Windows 10/11">
<a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2c332e?labelColor=121513&style=flat-square" alt="License: MIT"></a>
</p>

<p align="center">
<a href="https://env0i.github.io/admit/"><b>主页</b></a>　｜　<a href="#下载"><b>下载</b></a>　｜　<a href="#怎么用">怎么用</a>　｜　<a href="#这一版新增">这一版新增</a>　｜　<a href="#可选功能">可选功能</a>　｜　<a href="#常见问题">常见问题</a>　｜　<a href="CHANGELOG.md">变更记录</a>
</p>

> [!IMPORTANT]
> 这是非官方的个人作品，只适用于一所目标学校的专升本学生端，与学校及其系统运营方没有隶属、合作或授权关系。
> 它只操作你本人的账号：不代他人报名，不做多账号批量占位。学校接口随时可能调整，工具不保证报名成功。

## 怎么用

学校的活动分散在一天里的不同时刻开放报名，热门场次往往几秒就满。工具替你守着这些时刻。

1. **打开工具，读完首次说明并同意。** 不同意也能看帮助和设置，只是不能登录和报名。
2. **登录学校账号。** 在工具里输入（直接发给学校，默认不保存），或者打开学校自己的登录页输入，选你放心的那种。
3. **勾选想报的场次。** 活动按开放时刻排在时间轴上，同一时刻开放好几场会标出「同时开放 N 场」；和已报名或已选场次的举办时间撞了，会当场标出来；和你的课撞了，卡片上写着和哪节课重叠多久。
4. **点「开始报名计划」。** 右边的点阵屏倒数到下一批开放，到点直接提交，每场结果单独显示。

> [!WARNING]
> 计划由这台电脑执行。运行期间不要关机、睡眠或退出工具，最小化或隐藏到托盘都没关系。
> 结果以学校为准：看到「待核对」时，到学校活动页确认一下实际报名状态。

## 这一版新增

<table>
<tr>
<td width="50%" valign="top">

**课表与撞课提示**

顶栏「我的二课」右边多了「课表」。这周的课和你勾选、计划里、已报名的活动画在同一张图上，重叠的时段打上斜纹；时刻表里的活动卡片也会写「和周三第 7–8 节「高等数学」重叠 65 分钟」。只是提醒，不拦你勾选；按规则自动加入不看课表。

</td>
<td width="50%" valign="top">

**计划栏只数真的倒计时**

已经开放的活动不再显示 00:00:00，改成倒数离报名截止还剩多久；没有截止时间的只写「已开放，可以立即报名」。「开放中」是绿色、「报后不可退」是红色，一种颜色只管一件事。

</td>
</tr>
<tr>
<td align="center" valign="top">
<img src="docs/images/schedule.png" alt="课表：第 16 周（11-09 至 11-15）的周课表，灰色课块是本周课程，深蓝色横条是已勾选的活动，周一「简历门诊：一对一改简历」和第 5–6 节「大学英语」重叠 40 分钟并打着红色斜纹">
</td>
<td align="center" valign="top">
<img src="docs/images/main-window.png" alt="主窗口：左边是按开放时刻排列的活动时间轴，右边深色计划栏用琥珀色点阵数字倒数到下一批开放">
</td>
</tr>
</table>

<p align="center"><sub>下面截图里的课、活动、地点与时间都是编造的演示数据。</sub></p>

另外几处改动：关掉按规则自动加入、或撤掉一场之后，到点不会再报上那一场；在设置里撤回同意马上生效，不用重启；窗口贴半屏时顶栏收得更紧；焦点落在空白处时按回车，不会再误开始报名计划。条款升到 r9，补写了课表查询，打开新版时会请你重新同意一次。完整清单见[变更记录](CHANGELOG.md)。

## 下载

到 [**Releases**](https://github.com/Env0i/admit/releases/latest) 下载最新版。三种文件装的是同一个程序，按习惯选一种：

| 文件 | 适合谁 |
|---|---|
| **安装版**<br>`campus-activity-watch-installer-vX.Y.Z-win-x64.exe` | **推荐**。中文安装向导，之后在程序里检查更新只下载变化的部分；卸载时会问要不要一并删除登录数据，默认保留 |
| **单文件**<br>`campus-activity-watch-vX.Y.Z-win-x64.exe` | 不想安装：放进任意文件夹，双击就能用 |
| **完整 ZIP**<br>`campus-activity-watch-vX.Y.Z-win-x64.zip` | 单文件 EXE 加使用说明、启动说明和许可，解压即用 |

需要 Windows 10 或 11（64 位）和 WebView2 运行时。Windows 11 自带 WebView2，Windows 10 一般已随 Edge 装好。

> [!TIP]
> 每个版本都附有 `manifest.json`，记录各文件的大小和 SHA-256，下载后可以用 PowerShell 的 `Get-FileHash` 核对。
> 1.2.1 及更早版本已停止维护，请到发布页手动下载最新版。

## 它还替你留意这些

- **北京时间单独校准。** 业务时间用公共网络授时，不读也不改电脑上的时间。没校准好时，登录和看活动照常，只是暂时不能开始报名。
- **撞时间先拦住。** 和已报名、已选场次的举办时间重叠的活动会提前标出；可以取消的已报名场次，确认两次才会取消。
- **到点提交，失败会重试。** 默认直接提交，不行就退回到在学校页面上点击；每场的结果单独显示，学校回答不明确的标成「待核对」。
- **能看清每场活动。** 点活动名旁边的 ⓘ 看时间、地点、报名窗口、面向范围和简介，不会误点勾选。
- **二课分还差多少。** 点顶栏的「我的二课」，看本人这学期的实践学分、八类得分和每场活动得分；照学校通知填上各类最低分，就能看出哪一类还差几分。成绩只在你点开时查询，不保存。
- **数据都在你的电脑上。** 没有账号体系，不经过开发者的服务器，不带遥测。

## 可选功能

<details>
<summary><b>手机遥控</b>：人不在电脑前，也能看进度、启停计划、输验证码</summary>

<br>

<img src="docs/images/phone.png" width="240" align="right" alt="手机页：顶部点阵屏，下面是时间轴与活动卡片">

1. 在「设置 → 高级功能」里装上「手机访问」组件。
2. 在「手机访问」里选一种通道并开启，面板上会出现二维码和 6 位配对码。
3. 手机扫码打开页面，输入配对码。配对码 5 分钟内有效，只能用一次。

| 通道 | 特点 |
|---|---|
| **Tailscale** | 地址固定，重启后不用重新扫码；电脑和手机要登录同一个 Tailscale 网络 |
| **Cloudflare 临时地址** | 不用另装软件；每次开启都换地址，要重新扫码配对 |

走 Cloudflare 通道时，手机和电脑之间的全部往来都经 Cloudflare 的服务器转发，包括你在手机上输入的验证码和账号密码。详见[隐私政策](docs/PRIVACY_POLICY.md)第 3 节和 [docs/PHONE_ACCESS.md](docs/PHONE_ACCESS.md)。

<br clear="right">

</details>

<details>
<summary><b>按规则自动加入</b>：新活动符合条件就先选中，开放前 10 分钟才进计划</summary>

<br>

<img src="docs/images/auto-join.png" width="360" alt="设置里的按规则自动加入：选中就业创业与实践学习两类，每天最多 3 场，实践分至少 1 分">

默认关闭。在设置里选好活动类型、每天最多几场、实践分至少几分，新出现的符合条件的活动会被选中并通知你；开放前 10 分钟才放进报名计划，在那之前随时能撤。和你自己勾的撞了时间，由你选报哪场。要先做好下面「失效后自动登录」的两步。

<br clear="right">

</details>

<details>
<summary><b>失效后自动登录</b>：登录过期时自己登回来</summary>

<br>

学校没有公开登录能保持多久，实测大约 10 到 17 小时。在「设置 → 登录」里按清单做两步就能开启：

1. **保存本机账号密码**：用 Windows 当前用户加密保存在这台电脑上，随时可以清除；
2. **装上验证码识别组件**：登录失效时自动识别验证码、重新登录。

没装验证码识别组件时，登录失效会提醒你回到电脑或手机上手动输入验证码。按规则自动加入也要求先做好这两步。

</details>

<details>
<summary><b>飞书提醒</b>：报名结果和登录失效推到你的飞书群</summary>

<br>

在「设置 → 程序 → 飞书提醒」里填入飞书群自定义机器人的地址，可以先发一条测试消息确认收得到。不填就不会向飞书发任何请求。开了按规则自动加入时，建议配上它：每选中一场都会通知你，人不在电脑前也来得及撤。

</details>

## 数据与隐私

- **存在哪：** 登录凭据、活动缓存、设置和运行记录都在 `%LOCALAPPDATA%\TianSoftActivityPreRegistration\data`，升级或重装不会丢，删掉这个目录就全部清除。「我的二课」的成绩不存进去，只有你自己填的学校要求和目标会按学期记下；查到的课表存在这里，换学期自动清掉。
- **连哪里：** 实际会发生的对外通信只有五类：学校系统（含你打开「课表」后查本人周课表的课表服务，带学号和周次、不带登录凭据，打开过一次后程序开着时每 6 小时在后台更新本周和下周）；公共网络授时；你点检查更新或下载组件时访问 GitHub；你开启手机访问时经你选的通道；你配置了飞书提醒时发往你填的飞书群机器人地址。
- **更新：** 只在你点「检查更新」时联网。下载后先核对大小和 SHA-256，装不装由你决定，不会悄悄自己升级。

完整条款见[用户协议](docs/USER_AGREEMENT.md)和[隐私政策](docs/PRIVACY_POLICY.md)，条款修订后会请你重新确认。

## 常见问题

<details>
<summary><b>会不会被学校封号？</b></summary>

<br>

工具只操作你自己的账号，只在开放时刻短时间内提交你选好的场次。但学校登录页的协议里没有关于脚本或自动化的条款，工具不声称合规，用不用、怎么用由你自己判断。

</details>

<details>
<summary><b>电脑时间不准能用吗？</b></summary>

<br>

能。工具用的是单独校准的北京时间，不读也不改电脑的时间。顶栏会显示北京时间是否已校准；校准不了时，登录和看活动照常，只是暂时不能开始报名。

</details>

<details>
<summary><b>「我的二课」里的最低分和及格线是哪来的？</b></summary>

<br>

是你自己照学校通知填的。学校接口只给分数和合格与否，不给各类最低分和及格线，所以工具不猜。每学期分开记，新学期还没填时会先带入最近填过的那个学期，改了只影响这学期。合格与否永远以学校的结论为准，奖学金资格以学校通知为准。

</details>

<details>
<summary><b>课表是从哪查到的？撞课了还能报吗？</b></summary>

<br>

你打开「课表」时，工具用你的学号向学校的课表服务查本人这一周的课表；之后程序开着时每 6 小时在后台更新本周和下周，快开抢和窗口隐藏时不查。查到的只存在你电脑上。撞课只是提醒，照样能勾、能进计划；学校连不上时报名不受影响。

</details>

<details>
<summary><b>自动加入会不会替我乱报？</b></summary>

<br>

默认关闭，打开前要你确认一次。它只选符合你设的类型和条件、又不撞时间的活动；每选中一场都会通知你，开放前 10 分钟才放进报名计划，在那之前随时能撤。离开放不到 10 分钟才发现的、已经开放的，只提醒，不自动报。

</details>

<details>
<summary><b>在手机上登了学校页面，电脑这边会掉线吗？</b></summary>

<br>

可能会，也可能不会，以实际登录状态为准。反过来，用本工具登录也可能让同一账号在别处的登录失效。掉线了点「重新登录」即可；计划运行中登录失效，工具会提醒你。

</details>

<details>
<summary><b>可以开两份，或者帮室友报名吗？</b></summary>

<br>

都不行。同一台电脑只运行一份，再次打开会切回已经开着的窗口，免得同一场提交两遍。多账号代报属于占位，会挤掉其他同学的名额，请让室友在自己的电脑上用自己的账号。

</details>

<details>
<summary><b>换电脑或重装系统，要注意什么？</b></summary>

<br>

保存的账号密码用 Windows 当前用户加密，换电脑或换用户后解不开，在新电脑上重新登录一次即可。各学期填过的学校要求和目标也存在旧电脑的数据目录里，需要的话照着重新填一遍。

</details>

## 服务器版（自行部署）

<details>
<summary>用飞书机器人定时推送活动、群里 @ 查询、私聊预报名</summary>

<br>

仓库里的 `server/` 是另一个独立版本，跑在常驻的 Linux 上：每天定时把「今天要参加的」和「即将开放报名的」活动整理成卡片推到飞书群，群里可以 `@` 机器人只读查询；部署者本人还能在私聊里预报名（自动检查举办时间冲突）、查已报名的场次、两步确认取消，并收到活动临近开始、签退和关注场次变动的提醒。

| 需要 | 说明 |
|---|---|
| 一台 7×24 的 Linux | Ubuntu 22.04，Python 3、Node 20、cron、systemd |
| 飞书应用 | 只推送用群机器人就够；要 `@` 查询和私聊自助时用企业自建应用 |

按顺序阅读：[飞书机器人](docs/FEISHU_BOT.md)、[配置](docs/CONFIG.md)、[部署与运维](docs/OPERATIONS.md)。

</details>

## 从源码运行

<details>
<summary>开发者看这里</summary>

<br>

需要 Windows 10/11 和 Python 3.10 或更高版本（开发与测试统一用 3.12）。

```bash
git clone https://github.com/Env0i/admit.git
cd admit
python -m pip install -r local/requirements.txt
python -m playwright install chromium

# 不登录，用编造的演示数据启动界面
python local/app.py --demo

# 本机版全量测试（不联网）
python -m unittest discover -s local/tests -p "test_*.py"
```

真实站点地址只从环境变量 `SCHOOL_ORIGIN` 读，不写进仓库。打包与发版用 `tools/release/release.py`：不带参数只做只读检查，`--prepare` 在本地构建全部产物，`--publish` 要在干净的主分支上、经人工确认后才对外发布。首页的头图和截图由 `design/brand/tools/readme_images.py` 生成。

参与开发前先读 [AGENTS.md](AGENTS.md)（授权边界、提交规范、测试注意事项），整体架构见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

```
├── local/       本机版：桌面界面、报名 worker、打包脚本
├── server/      服务器版：定时推送、飞书机器人、systemd/cron 部署文件
├── contracts/   学校接口的脱敏样例
├── docs/        工程文档：架构、登录、报名、配置、运维与条款
├── design/      产品决策、规格、界面原型与验收记录
└── tools/       发版脚本、代码结构门禁与 QA 检查
```

| 文档 | 内容 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 数据流、分层职责、接口清单 |
| [docs/LOGIN.md](docs/LOGIN.md) | 登录态、校验与自动重新登录 |
| [docs/GRAB.md](docs/GRAB.md) | 报名链路与结果判定 |
| [docs/PHONE_ACCESS.md](docs/PHONE_ACCESS.md) | 手机访问通道、配对与安全边界 |
| [docs/UI_SPEC.md](docs/UI_SPEC.md) | 界面与前后端契约 |
| [design/decisions/](design/decisions/) | 已拍板的产品决策记录 |

</details>

## 许可

[MIT](LICENSE)。界面附带的 Inter 与得意黑字体按各自的 SIL Open Font License 分发，许可文本在 `local/ui/fonts/`。
